from __future__ import annotations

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
    Full pipeline: scrape → OCR → AI → NFC PDF → email + Applega note.
    Stages added Weeks 2–7. Retries 3x (3 hrs apart) before marking FAILED.
    """
    from app.services.email_service import send_failure_email

    responsible_user_email = payload.get("responsible_user_email", "")
    matter_id   = payload.get("matter_id", "")
    file_number = payload.get("file_number", "")
    owner_name  = payload.get("owner_name", payload.get("homeowner_name", ""))
    address     = payload.get("property_address", "")
    county      = payload.get("county", "")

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

            # Save scraped doc paths to DB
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

        # ── Week 6: Generate NFC PDF    → status GENERATING_NFC  (coming soon)
        # ── Week 7: Applega writeback   → status WRITING_BACK    (coming soon)

        # ── Mark COMPLETED ─────────────────────────────────────────────────
        _update_job_status(job_id, "COMPLETED")
        logger.info(
            f"[Worker] Completed | ref={reference_id} | lienholders={lienholders_found}"
        )
        return {
            "status": "completed",
            "reference_id": reference_id,
            "lienholders_found": lienholders_found,
        }

    except Exception as exc:
        logger.error(
            f"[Worker] Attempt {self.request.retries + 1}/{MAX_ATTEMPTS} failed "
            f"| ref={reference_id} | error={exc}"
        )

        if self.request.retries < MAX_ATTEMPTS - 1:
            # More retries left — schedule next in 3 hours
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


def _save_scraper_results(job_id: str, tenant_id: str, result) -> None:
    """Persist scraped document paths to scraper_results table."""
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
    """Sync DB update inside Celery worker."""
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
