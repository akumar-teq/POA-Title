"""
Inbound email endpoint — receives parsed emails from Gmail/SendGrid/Mailgun
when an Applega user clicks "Request NFC" and sends the search request email
to the POA Title customer service address.

Flow:
  Applega user clicks "Request NFC"
      → Applega opens email template
      → User sends to search@poatitle.com (Annie to confirm address)
      → Email service (SendGrid/Mailgun inbound parse) POSTs here
      → We extract the 7 fields and create a Job
"""
from __future__ import annotations

import re
from fastapi import APIRouter, Request, status, HTTPException
from fastapi.responses import JSONResponse
from loguru import logger

from app.core.database import AsyncSessionLocal
from app.core.tenant import get_current_tenant
from app.models.job import Job, JobStatus
from app.repositories.job import JobRepository
from app.repositories.tenant import TenantRepository
from app.services.queue import enqueue_search_job
from app.services.email_service import send_duplicate_alert_email

router = APIRouter()


# ── Field extractors ──────────────────────────────────────────────────────────

def _extract(text: str, label: str) -> str:
    """Pull value from email body line like 'Matter ID: ABC123'"""
    pattern = rf"{re.escape(label)}\s*[:\-]\s*(.+)"
    match = re.search(pattern, text, re.IGNORECASE)
    return match.group(1).strip() if match else ""


def _parse_email_body(body: str) -> dict:
    """
    Parses the structured email body that Applega generates.
    Expected format (one field per line):
        Matter ID: 12345
        Account ID: 67890
        File Number: FN-2024-001
        Owner Name: John Smith
        Property Address: 123 Main St, Austin TX
        County: Travis
        Firm ID: FIRM001
        Responsible User Email: attorney@lawfirm.com
    """
    return {
        "matter_id":              _extract(body, "Matter ID"),
        "account_id":             _extract(body, "Account ID"),
        "file_number":            _extract(body, "File Number"),
        "homeowner_name":         _extract(body, "Owner Name"),
        "property_address":       _extract(body, "Property Address"),
        "county":                 _extract(body, "County"),
        "firm_id":                _extract(body, "Firm ID"),
        "responsible_user_email": _extract(body, "Responsible User Email"),
    }


# ── Endpoint ──────────────────────────────────────────────────────────────────

@router.post(
    "/inbound-email",
    status_code=status.HTTP_200_OK,
    summary="Receive inbound NFC search request via email",
    description="Called by email inbound parser (SendGrid/Mailgun) when POA Title inbox receives a search request.",
)
async def receive_inbound_email(request: Request):
    """
    Accepts multipart/form-data from SendGrid Inbound Parse or Mailgun.
    Both services POST: 'from', 'subject', 'text' (plain body), 'html'.
    """
    form = await request.form()

    sender  = str(form.get("from", ""))
    subject = str(form.get("subject", ""))
    body    = str(form.get("text", form.get("body-plain", "")))

    logger.info(f"[InboundEmail] Received | from={sender} | subject={subject}")

    if not body:
        logger.warning("[InboundEmail] Empty body — ignoring")
        return JSONResponse({"received": True})

    # ── Parse fields from email body ──────────────────────────────────────
    fields = _parse_email_body(body)

    matter_id = fields.get("matter_id", "")
    county    = fields.get("county", "")

    if not matter_id or not county:
        logger.warning(f"[InboundEmail] Missing matter_id or county | body={body[:200]}")
        return JSONResponse({"received": True, "warning": "could not parse required fields"})

    # ── Resolve tenant from firm_id ───────────────────────────────────────
    # For now, use the default tenant. Week 7: map firm_id → tenant.
    async with AsyncSessionLocal() as session:
        tenant_repo = TenantRepository(session)
        tenant = await tenant_repo.get_by_api_key("default")  # placeholder

        if not tenant:
            logger.error("[InboundEmail] No matching tenant found")
            return JSONResponse({"received": True})

        job_repo = JobRepository(session, tenant.id)

        # ── Duplicate check ───────────────────────────────────────────────
        existing = await job_repo.get_active_by_matter_id(matter_id)
        if existing:
            logger.warning(
                f"[InboundEmail] Duplicate matter_id={matter_id} | existing status={existing.status}"
            )
            responsible_email = fields.get("responsible_user_email", "")
            if responsible_email:
                send_duplicate_alert_email(
                    to=responsible_email,
                    matter_id=matter_id,
                    file_number=fields.get("file_number", ""),
                    owner_name=fields.get("homeowner_name", ""),
                    property_address=fields.get("property_address", ""),
                    county=county,
                    existing_status=existing.status.value,
                )
            return JSONResponse({
                "received": True,
                "duplicate": True,
                "existing_status": existing.status.value,
            })

        # ── Create job ────────────────────────────────────────────────────
        import random
        from datetime import datetime, timezone

        reference_id = f"POA-{datetime.now().year}-{random.randint(10000, 99999)}"

        job = Job(
            reference_id=reference_id,
            tenant_id=tenant.id,
            homeowner_name=fields["homeowner_name"],
            property_address=fields["property_address"],
            county=county,
            file_number=fields["file_number"],
            applega_firm_id=fields["firm_id"],
            matter_id=matter_id,
            account_id=fields["account_id"],
            status=JobStatus.QUEUED,
            queued_at=datetime.now(timezone.utc),
        )
        session.add(job)
        await session.flush()

        enqueue_search_job(
            reference_id=reference_id,
            job_id=str(job.id),
            payload=fields,
            tenant_id=tenant.id,
        )
        await session.commit()

    logger.info(f"[InboundEmail] Job created | ref={reference_id} | matter={matter_id}")
    return JSONResponse({"received": True, "reference_id": reference_id})
