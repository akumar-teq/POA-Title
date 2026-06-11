from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.tenant import get_current_tenant, TenantContext
from app.models.job import Job, JobStatus
from app.models.audit_log import AuditLog
from app.schemas.webhook import WebhookPayload
from app.repositories.job import JobRepository
from app.services.queue import enqueue_search_job
from app.utils.reference_id import generate_reference_id
from loguru import logger

router = APIRouter()


@router.post("/search", status_code=status.HTTP_202_ACCEPTED)
async def receive_webhook(
    request: Request,
    payload: WebhookPayload,
    tenant: TenantContext = Depends(get_current_tenant),
    db: AsyncSession = Depends(get_db),
):
    received_at = datetime.now(timezone.utc)
    ip_address = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")

    # ── Persist job (tenant_id auto-set via repository) ───────────────────────
    job_repo = JobRepository(db, tenant.id)
    job = await job_repo.create(
        reference_id=generate_reference_id(),
        homeowner_name=payload.homeowner_name,
        property_address=payload.property_address,
        county=payload.county,
        file_number=payload.file_number,
        applega_firm_id=payload.firm_id,
        matter_id=payload.matter_id,
        account_id=payload.account_id,
        status=JobStatus.QUEUED,
        queued_at=received_at,
    )

    # ── Audit log ─────────────────────────────────────────────────────────────
    db.add(AuditLog(
        tenant_id=tenant.id,
        job_id=job.id,
        event="WEBHOOK_RECEIVED",
        level="info",
        message=f"Search job queued for {payload.county} county",
        meta={"reference_id": job.reference_id, "file_number": payload.file_number, "county": payload.county},
        ip_address=ip_address,
        user_agent=user_agent,
    ))
    await db.commit()

    # ── Enqueue background job (after DB commit) ──────────────────────────────
    try:
        enqueue_search_job(
            reference_id=job.reference_id,
            job_id=job.id,
            payload=payload.model_dump(),
            tenant_id=tenant.id,
        )
    except Exception as e:
        logger.error(f"Queue error | reference_id={job.reference_id} | error={e}")
        await job_repo.update_by_id(job.id, status=JobStatus.FAILED, last_error=f"Queue error: {e}")
        await db.commit()

    logger.info(f"Webhook processed | ref={job.reference_id} | tenant={tenant.firm_id} | county={payload.county}")

    return {
        "success": True,
        "message": "Search request received and queued for processing.",
        "data": {
            "reference_id": job.reference_id,
            "job_id": job.id,
            "status": "QUEUED",
            "county": payload.county,
            "file_number": payload.file_number,
            "queued_at": received_at.isoformat(),
            "status_url": f"/api/v1/webhook/status/{job.reference_id}",
        },
        "timestamp": received_at.isoformat(),
    }


@router.get("/status/{reference_id}")
async def get_job_status(
    reference_id: str,
    tenant: TenantContext = Depends(get_current_tenant),
    db: AsyncSession = Depends(get_db),
):
    job_repo = JobRepository(db, tenant.id)
    job = await job_repo.get_by_reference_id(reference_id)

    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Job {reference_id} not found")

    return {
        "success": True,
        "data": {
            "reference_id": job.reference_id,
            "status": job.status,
            "county": job.county,
            "file_number": job.file_number,
            "lien_type": job.lien_type,
            "is_qualifying_lien": job.is_qualifying_lien,
            "nfc_s3_path": job.nfc_s3_path,
            "attempts": job.attempts,
            "queued_at": job.queued_at.isoformat() if job.queued_at else None,
            "started_at": job.started_at.isoformat() if job.started_at else None,
            "completed_at": job.completed_at.isoformat() if job.completed_at else None,
            "last_error": job.last_error,
        },
    }
