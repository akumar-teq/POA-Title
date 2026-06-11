"""
LienResultRepository — sync repository for saving Claude AI extraction results.
Used by Celery workers (sync context) to persist LienResult and LienHolder rows.
"""
from __future__ import annotations

import json
from loguru import logger
from sqlalchemy.orm import Session

from app.models.lien_result import LienResult
from app.models.lienholder import LienHolder, get_flags


class LienResultRepository:
    def __init__(self, session: Session):
        self.session = session

    def save_extraction(
        self,
        job_id: str,
        tenant_id: str,
        extraction: dict,
        pdf_path: str = "",
        document_type: str = "Deed of Trust",
    ) -> LienResult:
        """Persist one Claude extraction result as a LienResult row."""
        usage = extraction.get("_usage", {})

        row = LienResult(
            tenant_id=tenant_id,
            job_id=job_id,
            document_type=document_type,
            pdf_path=pdf_path,
            grantor=extraction.get("grantor", ""),
            grantee=extraction.get("grantee", ""),
            lender=extraction.get("lender", ""),
            trustee=extraction.get("trustee", ""),
            loan_amount=float(extraction.get("loan_amount") or 0),
            recording_date=extraction.get("recording_date", ""),
            legal_description=extraction.get("legal_description", ""),
            lien_type=extraction.get("lien_type", "Unknown"),
            instrument_number=extraction.get("instrument_number"),
            confidence=float(extraction.get("confidence") or 0),
            input_tokens=usage.get("input_tokens", 0),
            output_tokens=usage.get("output_tokens", 0),
            model_used=usage.get("model", ""),
            raw_response=json.dumps(extraction),
        )
        self.session.add(row)
        self.session.flush()
        return row

    def save_lienholder(
        self,
        job_id: str,
        tenant_id: str,
        extraction: dict,
    ) -> LienHolder | None:
        """
        Create a LienHolder row from extraction data.
        Skips 'Unknown' lien types with low confidence — not actionable.
        """
        lien_type = extraction.get("lien_type", "Unknown")
        confidence = float(extraction.get("confidence") or 0)

        if lien_type == "Unknown" and confidence < 0.5:
            logger.warning(
                f"[Repo] Skipping lienholder — Unknown type with low confidence "
                f"({confidence}) | job={job_id}"
            )
            return None

        flags = get_flags(lien_type)

        row = LienHolder(
            tenant_id=tenant_id,
            job_id=job_id,
            lienholder_name=extraction.get("grantee", ""),
            lienholder_address="",
            lender=extraction.get("lender", ""),
            trustee=extraction.get("trustee", ""),
            loan_amount=float(extraction.get("loan_amount") or 0),
            recording_date=extraction.get("recording_date", ""),
            legal_description=extraction.get("legal_description", ""),
            instrument_number=extraction.get("instrument_number"),
            lien_type=lien_type,
            send_letter=flags["send_letter"],
            primary=flags["primary"],
            vestee=flags["vestee"],
            applega_synced=False,
        )
        self.session.add(row)
        self.session.flush()
        return row

    def save_batch(
        self,
        job_id: str,
        tenant_id: str,
        extractions: list[dict],
        pdf_paths: list[str] | None = None,
        document_types: list[str] | None = None,
    ) -> tuple[list[LienResult], list[LienHolder]]:
        """
        Persist all extraction results for a job in one transaction.
        Returns (lien_results, lienholders) lists.
        """
        paths = pdf_paths or [""] * len(extractions)
        types = document_types or ["Deed of Trust"] * len(extractions)

        lien_results: list[LienResult] = []
        lienholders: list[LienHolder] = []

        for extraction, pdf_path, doc_type in zip(extractions, paths, types):
            if "_error" in extraction:
                logger.warning(
                    f"[Repo] Skipping errored extraction | job={job_id} "
                    f"| error={extraction['_error']}"
                )
                continue

            lr = self.save_extraction(job_id, tenant_id, extraction, pdf_path, doc_type)
            lien_results.append(lr)

            lh = self.save_lienholder(job_id, tenant_id, extraction)
            if lh:
                lienholders.append(lh)

        self.session.commit()

        logger.info(
            f"[Repo] Saved | job={job_id} "
            f"| lien_results={len(lien_results)} | lienholders={len(lienholders)}"
        )
        return lien_results, lienholders
