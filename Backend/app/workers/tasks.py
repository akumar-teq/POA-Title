from __future__ import annotations

import os

from app.workers.celery_app import celery_app
from loguru import logger

MAX_ATTEMPTS  = 3
RETRY_DELAY_S = 10800  # 3 hours between retries (per Annie)


@celery_app.task(
    bind=True,
    name="app.workers.tasks.process_search_job",
    max_retries=MAX_ATTEMPTS - 1,
    default_retry_delay=RETRY_DELAY_S,
    acks_late=True,
)
def process_search_job(self, reference_id: str, job_id: str, payload: dict, tenant_id: str):
    """
    Full pipeline: scrape → OCR → AI → NFC PDF → Applega writeback → email.
    Stages added Weeks 2–7. Retries 3x (3 hrs apart) before marking FAILED.
    """
    from app.services.email_service import send_failure_email

    responsible_user_email = payload.get("responsible_user_email", "")
    matter_id   = payload.get("matter_id", "")
    file_number = payload.get("file_number", "")
    owner_name  = payload.get("owner_name", payload.get("homeowner_name", ""))
    address     = payload.get("property_address", "")
    county      = payload.get("county", "")
    account_id  = payload.get("account_id", "")

    logger.info(
        f"[Worker] Processing | ref={reference_id} | tenant={tenant_id} "
        f"| county={county} | attempt={self.request.retries + 1}/{MAX_ATTEMPTS}"
    )

    try:
        import asyncio
        from app.scrapers.registry import get_scraper

        # ── Mark PROCESSING ────────────────────────────────────────────────
        _update_job_status(job_id, "PROCESSING")

        # ── Week 2: Scrape county portal ───────────────────────────────────
        _update_job_status(job_id, "SCRAPING")
        result = None
        try:
            scraper = get_scraper(county)
            result = asyncio.run(
                scraper.scrape(
                    owner_name=owner_name,
                    property_address=address,
                    reference_id=reference_id,
                )
            )
            if not result.success and not result.no_records_found:
                raise RuntimeError(f"Scraper failed: {result.error}")

            docs_found = len(result.documents)
            logger.info(f"[Worker] Scrape done | ref={reference_id} | docs={docs_found}")

            if result.documents:
                _save_scraper_results(job_id, tenant_id, result)

        except ValueError as e:
            # County not yet supported — skip scrape, continue pipeline
            logger.warning(f"[Worker] {e} — skipping scrape for ref={reference_id}")

        # ── Week 4: OCR extraction ────────────────────────────────────────
        _update_job_status(job_id, "OCR_PROCESSING")
        ocr_texts: list[str] = []

        if result and result.documents:
            from app.ocr.pipeline import process_batch
            pdf_paths = [
                doc.local_path or doc.s3_path
                for doc in result.documents
                if doc.local_path or doc.s3_path
            ]
            ocr_results = process_batch(pdf_paths)
            ocr_texts = [r.text for r in ocr_results if r.success and r.text]
            logger.info(
                f"[Worker] OCR done | ref={reference_id} "
                f"| docs={len(pdf_paths)} | extracted={len(ocr_texts)}"
            )

        # ── Week 5: Claude AI analysis ────────────────────────────────────
        lienholders_found = 0
        if ocr_texts:
            _update_job_status(job_id, "AI_ANALYSIS")
            from app.services.claude_analyzer import analyze_batch, pick_primary_lien
            from app.repositories.lien_result import LienResultRepository
            from app.core.database import SyncSessionLocal

            pdf_paths_for_ai = [
                doc.local_path or doc.s3_path or ""
                for doc in result.documents
                if doc.local_path or doc.s3_path
            ] if result and result.documents else []

            extractions = analyze_batch(ocr_texts, county)
            logger.info(
                f"[Worker] AI analysis done | ref={reference_id} "
                f"| docs_analyzed={len(extractions)}"
            )

            with SyncSessionLocal() as session:
                repo = LienResultRepository(session)
                _, saved_lienholders = repo.save_batch(
                    job_id=job_id,
                    tenant_id=tenant_id,
                    extractions=extractions,
                    pdf_paths=pdf_paths_for_ai,
                )
            lienholders_found = len(saved_lienholders)

            primary = pick_primary_lien(extractions)
            if primary:
                logger.info(
                    f"[Worker] Primary lien | type={primary.get('lien_type')} "
                    f"| confidence={primary.get('confidence')} | ref={reference_id}"
                )
        else:
            logger.info(f"[Worker] No OCR text — skipping AI analysis | ref={reference_id}")

        # ── Week 6: Lien detection + NFC PDF generation ───────────────────
        _update_job_status(job_id, "GENERATING_NFC")
        nfc_pdf_path: str | None = None
        lien_summary = None
        try:
            from app.services.lien_detector import detect, load_lienholders_for_job
            from app.services.nfc_generator import generate_nfc

            lh_rows = load_lienholders_for_job(job_id, tenant_id)
            lien_summary = detect(lh_rows)

            _update_job_lien_fields(
                job_id=job_id,
                primary_lien_type=lien_summary.primary_lien_type,
                is_qualifying=lien_summary.has_qualifying_lien,
            )

            nfc_pdf_path = generate_nfc(
                reference_id=reference_id,
                matter_id=matter_id,
                file_number=file_number,
                owner_name=owner_name,
                property_address=address,
                county=county,
                lien_summary=lien_summary,
            )
            _update_job_nfc_path(job_id, nfc_pdf_path)

            logger.info(
                f"[Worker] NFC generated | ref={reference_id} "
                f"| qualifying={lien_summary.has_qualifying_lien}"
            )
        except Exception as nfc_err:
            logger.error(f"[Worker] NFC generation failed | ref={reference_id} | {nfc_err}")

        # ── Week 7: Applega CRM writeback ─────────────────────────────────
        _update_job_status(job_id, "WRITING_BACK")
        try:
            _write_back_to_applega(
                job_id=job_id,
                tenant_id=tenant_id,
                matter_id=matter_id,
                account_id=account_id,
                lien_summary=lien_summary,
                nfc_pdf_path=nfc_pdf_path,
                reference_id=reference_id,
                scraped_documents=result.documents if result else None,
                file_number=file_number,
            )
        except Exception as wb_err:
            # Writeback is non-fatal — job still completes, email still sends
            logger.error(f"[Worker] Applega writeback failed | ref={reference_id} | {wb_err}")

        # ── Week 8: Billing record + audit log ───────────────────────────────
        _create_billing_record(
            job_id=job_id,
            tenant_id=tenant_id,
            reference_id=reference_id,
            county=county,
            lien_summary=lien_summary,
        )
        _write_audit_log(
            tenant_id=tenant_id,
            job_id=job_id,
            event="JOB_COMPLETED",
            level="info",
            message=f"Search completed | lienholders={lienholders_found} | county={county}",
            meta={"lienholders_found": lienholders_found, "has_nfc": bool(nfc_pdf_path)},
        )

        # ── Mark COMPLETED + send completion email ─────────────────────────
        _update_job_status(job_id, "COMPLETED")
        logger.info(
            f"[Worker] Completed | ref={reference_id} | lienholders={lienholders_found}"
        )

        if responsible_user_email:
            from app.services.email_service import send_completion_email
            send_completion_email(
                to=responsible_user_email,
                matter_id=matter_id,
                file_number=file_number,
                owner_name=owner_name,
                property_address=address,
                county=county,
                lienholders_found=lienholders_found,
                nfc_pdf_path=nfc_pdf_path,
            )

        return {
            "status": "completed",
            "reference_id": reference_id,
            "lienholders_found": lienholders_found,
            "nfc_pdf_path": nfc_pdf_path,
        }

    except Exception as exc:
        logger.error(
            f"[Worker] Attempt {self.request.retries + 1}/{MAX_ATTEMPTS} failed "
            f"| ref={reference_id} | error={exc}"
        )

        if self.request.retries < MAX_ATTEMPTS - 1:
            _update_job_status(job_id, "RETRYING", error=str(exc))
            logger.info(f"[Worker] Retrying in {RETRY_DELAY_S // 3600}h | ref={reference_id}")
            raise self.retry(exc=exc, countdown=RETRY_DELAY_S)
        else:
            # All retries exhausted — FAILED, do not charge client, email user
            _update_job_status(job_id, "FAILED", error=str(exc))
            logger.error(f"[Worker] All attempts exhausted — FAILED | ref={reference_id}")

            if responsible_user_email:
                send_failure_email(
                    to=responsible_user_email,
                    matter_id=matter_id,
                    file_number=file_number,
                    owner_name=owner_name,
                    property_address=address,
                    county=county,
                    error_reason=str(exc),
                    attempt_number=MAX_ATTEMPTS,
                    max_attempts=MAX_ATTEMPTS,
                )

            return {"status": "failed", "reference_id": reference_id, "error": str(exc)}


# ── Pipeline stage helpers ────────────────────────────────────────────────────

DOCUMENTS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "documents_pdfs")


def _merge_scraped_pdfs(doc_paths: list[str], reference_id: str) -> str | None:
    """Merge all scraped document PDFs into one combined PDF using PyMuPDF.
    Saves to a permanent directory (not /tmp) so the file survives reboots."""
    try:
        import fitz  # PyMuPDF

        combined = fitz.open()
        for path in doc_paths:
            try:
                src = fitz.open(path)
                combined.insert_pdf(src)
                src.close()
            except Exception as e:
                logger.warning(f"[Worker] Skipping {path} in merge: {e}")

        if combined.page_count == 0:
            combined.close()
            return None

        os.makedirs(DOCUMENTS_DIR, exist_ok=True)
        out_path = os.path.join(DOCUMENTS_DIR, f"DOCUMENTS_{reference_id}.pdf")
        combined.save(out_path)
        combined.close()
        logger.info(f"[Worker] Merged {len(doc_paths)} docs → {out_path}")
        return out_path
    except Exception as e:
        logger.error(f"[Worker] PDF merge failed | ref={reference_id} | {e}")
        return None


def _write_back_to_applega(
    job_id: str,
    tenant_id: str,
    matter_id: str,
    account_id: str,
    lien_summary,
    nfc_pdf_path: str | None,
    reference_id: str,
    scraped_documents: list | None = None,
    file_number: str = "",
) -> None:
    """
    Week 7: Push lienholders to Applega CRM and send document email.
    Gracefully skips if APPLEGA_BASE_URL is not configured (pending Chris API).
    """
    from app.services import applega_client
    from app.services.email_service import send_applega_document_email
    from app.core.database import SyncSessionLocal
    from app.models.lienholder import LienHolder
    from sqlalchemy import update as sa_update

    # ── 1. Create each lienholder in Applega ──────────────────────────────
    if lien_summary and lien_summary.all_lienholders:
        with SyncSessionLocal() as session:
            for lh in lien_summary.all_lienholders:
                applega_id = applega_client.create_lienholder(
                    account_id=account_id,
                    matter_id=matter_id,
                    lienholder_name=lh.lienholder_name,
                    lienholder_address=lh.lienholder_address,
                    lender=lh.lender,
                    trustee=lh.trustee,
                    loan_amount=lh.loan_amount,
                    recording_date=lh.recording_date,
                    lien_type=lh.lien_type,
                    send_letter=lh.send_letter,
                    primary=lh.primary,
                    vestee=lh.vestee,
                )
                # Mark synced regardless of whether Applega is configured —
                # if no base URL, we skip silently and don't mark synced.
                if applega_id:
                    session.execute(
                        sa_update(LienHolder)
                        .where(LienHolder.id == lh.id)
                        .values(applega_synced=True, applega_lienholder_id=applega_id)
                    )
            session.commit()

    # ── 2. Update legal description on Applega account ────────────────────
    if lien_summary and lien_summary.all_lienholders:
        primary_lh = next(
            (lh for lh in lien_summary.all_lienholders if lh.legal_description),
            None,
        )
        if primary_lh and primary_lh.legal_description and account_id:
            applega_client.update_legal_description(account_id, primary_lh.legal_description)

    # ── 3. Send NFC + combined scraped documents to Applega via email ────
    if nfc_pdf_path:
        attachments = [{"path": nfc_pdf_path, "filename": f"NFC_{reference_id}.pdf"}]

        doc_paths = [
            doc.local_path or doc.s3_path
            for doc in (scraped_documents or [])
            if doc.local_path or doc.s3_path
        ]
        if doc_paths:
            combined_path = _merge_scraped_pdfs(doc_paths, reference_id)
            if combined_path:
                attachments.append({
                    "path": combined_path,
                    "filename": f"DOCUMENTS_{reference_id}.pdf",
                })
                _update_job_documents_path(job_id, combined_path)

        send_applega_document_email(
            matter_id=matter_id,
            pdf_paths=attachments,
            file_number=file_number,
        )
        logger.info(
            f"[Worker] Applega document email sent | ref={reference_id} "
            f"| attachments={len(attachments)}"
        )


def _save_scraper_results(job_id: str, tenant_id: str, result) -> None:
    try:
        from app.core.database import SyncSessionLocal
        from app.models.scraper_result import ScraperResult as ScraperResultModel

        with SyncSessionLocal() as session:
            for doc in result.documents:
                row = ScraperResultModel(
                    job_id=job_id,
                    tenant_id=tenant_id,
                    county=result.county,
                    document_type=doc.doc_type,
                    source_type="PublicSearch",
                    source_url=doc.local_path or "",
                    s3_path=doc.s3_path,
                    reference_id=result.reference_id,
                )
                session.add(row)
            session.commit()
    except Exception as e:
        logger.error(f"[Worker] Save scraper results failed | job_id={job_id} | {e}")


def _update_job_status(job_id: str, status: str, error: str | None = None) -> None:
    try:
        from app.core.database import SyncSessionLocal
        from app.models.job import Job, JobStatus
        from sqlalchemy import update as sa_update
        from datetime import datetime, timezone

        values: dict = {"status": JobStatus(status)}
        if error:
            values["last_error"] = error[:1000]
        if status == "PROCESSING":
            values["started_at"] = datetime.now(timezone.utc)
        if status == "COMPLETED":
            values["completed_at"] = datetime.now(timezone.utc)

        with SyncSessionLocal() as session:
            session.execute(sa_update(Job).where(Job.id == job_id).values(**values))
            session.commit()
    except Exception as e:
        logger.error(f"[Worker] DB status update failed | job_id={job_id} | {e}")


def _update_job_lien_fields(job_id: str, primary_lien_type: str, is_qualifying: bool) -> None:
    try:
        from app.core.database import SyncSessionLocal
        from app.models.job import Job, LienType
        from sqlalchemy import update as sa_update

        type_map = {
            "Purchase Money":        LienType.PURCHASE_MONEY,
            "Owelty of Partition":   LienType.OWELTY_OF_PARTITION,
            "Renewal and Extension": LienType.RENEWAL_AND_EXTENSION,
            "Cash Advanced/HELOC":   LienType.CASH_ADVANCED_HELOC,
        }
        lien_type_enum = type_map.get(primary_lien_type, LienType.NO_LIEN_FOUND)

        with SyncSessionLocal() as session:
            session.execute(
                sa_update(Job).where(Job.id == job_id).values(
                    lien_type=lien_type_enum,
                    is_qualifying_lien=is_qualifying,
                )
            )
            session.commit()
    except Exception as e:
        logger.error(f"[Worker] Lien field update failed | job_id={job_id} | {e}")


def _update_job_nfc_path(job_id: str, nfc_path: str) -> None:
    try:
        from app.core.database import SyncSessionLocal
        from app.models.job import Job
        from sqlalchemy import update as sa_update

        with SyncSessionLocal() as session:
            session.execute(
                sa_update(Job).where(Job.id == job_id).values(nfc_s3_path=nfc_path)
            )
            session.commit()
    except Exception as e:
        logger.error(f"[Worker] NFC path update failed | job_id={job_id} | {e}")


def _update_job_documents_path(job_id: str, documents_path: str) -> None:
    try:
        from app.core.database import SyncSessionLocal
        from app.models.job import Job
        from sqlalchemy import update as sa_update

        with SyncSessionLocal() as session:
            session.execute(
                sa_update(Job).where(Job.id == job_id).values(documents_pdf_path=documents_path)
            )
            session.commit()
    except Exception as e:
        logger.error(f"[Worker] Documents path update failed | job_id={job_id} | {e}")


def _create_billing_record(
    job_id: str,
    tenant_id: str,
    reference_id: str,
    county: str,
    lien_summary,
) -> None:
    """Create a BillingRecord when a job completes. Uses price from TenantConfig."""
    try:
        from app.core.database import SyncSessionLocal
        from app.models.billing import BillingRecord
        from app.models.tenant import TenantConfig
        from app.models.job import LienType
        from datetime import datetime, timezone

        with SyncSessionLocal() as session:
            # Get billing rate from tenant config (default $5.00 = 500 cents)
            cfg = session.query(TenantConfig).filter_by(tenant_id=tenant_id).first()
            price_cents = cfg.price_per_search_cents if cfg else 500

            type_map = {
                "Purchase Money":        LienType.PURCHASE_MONEY,
                "Owelty of Partition":   LienType.OWELTY_OF_PARTITION,
                "Renewal and Extension": LienType.RENEWAL_AND_EXTENSION,
                "Cash Advanced/HELOC":   LienType.CASH_ADVANCED_HELOC,
            }
            lien_type_enum = None
            if lien_summary:
                lien_type_enum = type_map.get(lien_summary.primary_lien_type)

            now = datetime.now(timezone.utc)
            record = BillingRecord(
                tenant_id=tenant_id,
                job_id=job_id,
                reference_id=reference_id,
                county=county,
                lien_type=lien_type_enum,
                amount_cents=price_cents,
                billed_at=now,
                week_number=now.isocalendar()[1],
                year=now.year,
            )
            session.add(record)
            session.commit()
            logger.info(f"[Worker] Billing record created | ref={reference_id} | ${price_cents/100:.2f}")
    except Exception as e:
        logger.error(f"[Worker] Billing record failed | job_id={job_id} | {e}")


def _write_audit_log(
    tenant_id: str,
    job_id: str,
    event: str,
    level: str,
    message: str,
    meta: dict | None = None,
) -> None:
    """Write an audit log entry from within the Celery worker."""
    try:
        from app.core.database import SyncSessionLocal
        from app.models.audit_log import AuditLog

        with SyncSessionLocal() as session:
            session.add(AuditLog(
                tenant_id=tenant_id,
                job_id=job_id,
                event=event,
                level=level,
                message=message,
                meta=meta,
            ))
            session.commit()
    except Exception as e:
        logger.error(f"[Worker] Audit log failed | event={event} | {e}")
