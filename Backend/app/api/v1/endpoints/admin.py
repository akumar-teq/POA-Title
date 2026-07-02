"""
Week 7 — Admin API endpoints.
Powers the Next.js admin dashboard. All routes are tenant-scoped via x-api-key.
"""
from __future__ import annotations

import os
import time
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_
import httpx

from app.core.database import get_db
from app.core.tenant import TenantContext
from app.api.v1.endpoints.auth import get_current_admin
from app.models.job import Job, JobStatus
from app.models.lienholder import LienHolder
from app.models.lien_result import LienResult

router = APIRouter()


@router.get("/stats")
async def get_stats(
    tenant: TenantContext = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """Dashboard summary counts — total jobs broken down by status."""
    rows = await db.execute(
        select(Job.status, func.count(Job.id).label("count"))
        .where(Job.tenant_id == tenant.id)
        .group_by(Job.status)
    )
    counts = {row.status.value: row.count for row in rows}

    total = sum(counts.values())
    completed = counts.get("COMPLETED", 0)
    failed    = counts.get("FAILED", 0)
    active    = total - completed - failed

    return {
        "success": True,
        "data": {
            "total": total,
            "completed": completed,
            "failed": failed,
            "active": active,
            "by_status": counts,
        },
    }


@router.get("/jobs")
async def list_jobs(
    page: int         = Query(1,    ge=1),
    per_page: int     = Query(25,   ge=1, le=100),
    status: str | None = Query(None),
    county: str | None = Query(None),
    search: str | None = Query(None, description="Search by owner name, matter ID, or file number"),
    tenant: TenantContext = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """Paginated job list with optional filters for the dashboard table."""
    filters = [Job.tenant_id == tenant.id]

    if status:
        try:
            filters.append(Job.status == JobStatus(status.upper()))
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid status: {status}")

    if county:
        filters.append(Job.county.ilike(f"%{county}%"))

    if search:
        term = f"%{search}%"
        filters.append(
            Job.homeowner_name.ilike(term)
            | Job.matter_id.ilike(term)
            | Job.file_number.ilike(term)
        )

    total_result = await db.execute(
        select(func.count(Job.id)).where(and_(*filters))
    )
    total = total_result.scalar_one()

    offset = (page - 1) * per_page
    jobs_result = await db.execute(
        select(Job)
        .where(and_(*filters))
        .order_by(Job.created_at.desc())
        .offset(offset)
        .limit(per_page)
    )
    jobs = jobs_result.scalars().all()

    return {
        "success": True,
        "data": {
            "jobs": [_job_row(j) for j in jobs],
            "pagination": {
                "page": page,
                "per_page": per_page,
                "total": total,
                "pages": max(1, -(-total // per_page)),  # ceiling division
            },
        },
    }


@router.get("/jobs/{job_id}")
async def get_job_detail(
    job_id: str,
    tenant: TenantContext = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """Full job detail — includes lienholders and lien_results."""
    job = await _get_job_or_404(db, job_id, tenant.id)

    lh_result = await db.execute(
        select(LienHolder)
        .where(LienHolder.job_id == job_id, LienHolder.tenant_id == tenant.id)
        .order_by(LienHolder.created_at)
    )
    lienholders = lh_result.scalars().all()

    lr_result = await db.execute(
        select(LienResult)
        .where(LienResult.job_id == job_id, LienResult.tenant_id == tenant.id)
        .order_by(LienResult.created_at)
    )
    lien_results = lr_result.scalars().all()

    return {
        "success": True,
        "data": {
            "job": _job_detail(job),
            "lienholders": [_lienholder_row(lh) for lh in lienholders],
            "lien_results": [_lien_result_row(lr) for lr in lien_results],
        },
    }


@router.get("/jobs/{job_id}/nfc")
async def download_nfc(
    job_id: str,
    tenant: TenantContext = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """Stream the NFC PDF for download."""
    job = await _get_job_or_404(db, job_id, tenant.id)

    if not job.nfc_s3_path:
        raise HTTPException(status_code=404, detail="NFC PDF not yet generated for this job")

    if not os.path.exists(job.nfc_s3_path):
        raise HTTPException(status_code=404, detail="NFC PDF file not found on disk")

    filename = f"NFC_{job.reference_id}.pdf"
    return FileResponse(
        path=job.nfc_s3_path,
        media_type="application/pdf",
        filename=filename,
    )


@router.get("/jobs/{job_id}/documents")
async def download_documents(
    job_id: str,
    tenant: TenantContext = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """Stream the combined documents PDF for download."""
    job = await _get_job_or_404(db, job_id, tenant.id)

    if not job.documents_pdf_path:
        raise HTTPException(status_code=404, detail="Documents PDF not yet generated for this job")

    if not os.path.exists(job.documents_pdf_path):
        raise HTTPException(status_code=404, detail="Documents PDF file not found on disk")

    filename = f"DOCUMENTS_{job.reference_id}.pdf"
    return FileResponse(
        path=job.documents_pdf_path,
        media_type="application/pdf",
        filename=filename,
    )


# ── Admin-triggered scrape ───────────────────────────────────────────────────

from pydantic import BaseModel as _BaseModel, Field as _Field


class AdminScrapeRequest(_BaseModel):
    homeowner_name: str = _Field(..., min_length=2, max_length=200)
    property_address: str = _Field(..., min_length=5, max_length=500)
    county: str = _Field(..., min_length=2, max_length=100)
    file_number: str = _Field(..., min_length=1, max_length=100)
    matter_id: str = _Field(..., min_length=1, max_length=100)
    account_id: str = _Field(..., min_length=1, max_length=100)
    responsible_user_email: str = _Field(default="", max_length=200)


@router.post("/scrape", status_code=202)
async def admin_scrape(
    body: AdminScrapeRequest,
    tenant: TenantContext = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """Admin-triggered search job — same pipeline as webhook but uses admin auth."""
    from datetime import datetime, timezone
    from app.models.audit_log import AuditLog
    from app.repositories.job import JobRepository
    from app.services.queue import enqueue_search_job
    from app.utils.reference_id import generate_reference_id

    now = datetime.now(timezone.utc)
    job_repo = JobRepository(db, tenant.id)
    job = await job_repo.create(
        reference_id=generate_reference_id(),
        homeowner_name=body.homeowner_name,
        property_address=body.property_address,
        county=body.county,
        file_number=body.file_number,
        applega_firm_id=tenant.firm_id,
        matter_id=body.matter_id,
        account_id=body.account_id,
        status=JobStatus.QUEUED,
        queued_at=now,
    )

    db.add(AuditLog(
        tenant_id=tenant.id,
        job_id=job.id,
        event="ADMIN_SCRAPE_TRIGGERED",
        level="info",
        message=f"Admin-triggered search for {body.county} county",
        meta={"reference_id": job.reference_id, "file_number": body.file_number, "county": body.county},
    ))
    await db.commit()

    payload = body.model_dump()
    payload["firm_id"] = tenant.firm_id
    try:
        enqueue_search_job(
            reference_id=job.reference_id,
            job_id=job.id,
            payload=payload,
            tenant_id=tenant.id,
        )
    except Exception as e:
        await job_repo.update_by_id(job.id, status=JobStatus.FAILED, last_error=f"Queue error: {e}")
        await db.commit()
        raise HTTPException(status_code=500, detail=f"Failed to queue job: {e}")

    return {
        "success": True,
        "data": {
            "job_id": job.id,
            "reference_id": job.reference_id,
            "status": "QUEUED",
        },
    }


# ── Scraper endpoints ─────────────────────────────────────────────────────────

_BATCH_MAP = {
    "atascosa": "Week 2", "bexar": "Week 2", "brewster": "Week 2",
    "collin":   "Week 2", "comal": "Week 2", "dallas":   "Week 2",
    "ellis":     "Week 3", "guadalupe": "Week 3", "harris":  "Week 3",
    "kendall":   "Week 3", "medina":    "Week 3", "nueces":  "Week 3",
    "san patricio": "Week 4", "tarrant":    "Week 4", "travis":     "Week 4",
    "webb":         "Week 4", "williamson": "Week 4", "hays":       "Week 4",
}


@router.get("/scrapers")
async def list_scrapers(
    tenant: TenantContext = Depends(get_current_admin),
    db: AsyncSession      = Depends(get_db),
):
    """List all 18 registered county scrapers with per-county job statistics."""
    from app.scrapers.registry import REGISTRY

    # Per-county job counts from DB
    rows = await db.execute(
        select(Job.county, Job.status, func.count(Job.id).label("cnt"),
               func.max(Job.created_at).label("last_run"))
        .where(Job.tenant_id == tenant.id)
        .group_by(Job.county, Job.status)
    )
    county_stats: dict[str, dict] = {}
    for r in rows:
        key = r.county.lower()
        if key not in county_stats:
            county_stats[key] = {"total": 0, "completed": 0, "failed": 0, "last_run_at": None}
        county_stats[key]["total"] += r.cnt
        if r.status.value == "COMPLETED":
            county_stats[key]["completed"] = r.cnt
        if r.status.value == "FAILED":
            county_stats[key]["failed"] = r.cnt
        if r.last_run and (county_stats[key]["last_run_at"] is None or r.last_run > county_stats[key]["last_run_at"]):
            county_stats[key]["last_run_at"] = r.last_run

    scrapers = []
    for key, cls in sorted(REGISTRY.items()):
        s = county_stats.get(key, {"total": 0, "completed": 0, "failed": 0, "last_run_at": None})
        scrapers.append({
            "county_key":     key,
            "county":         cls.county_name,
            "base_url":       cls.base_url,
            "batch":          _BATCH_MAP.get(key, "Week 2"),
            "total_jobs":     s["total"],
            "completed_jobs": s["completed"],
            "failed_jobs":    s["failed"],
            "last_run_at":    s["last_run_at"].isoformat() if s["last_run_at"] else None,
        })

    return {"success": True, "data": {"scrapers": scrapers, "total": len(scrapers)}}


@router.get("/scrapers/{county_key}/test")
async def test_scraper_portal(
    county_key: str,
    tenant: TenantContext = Depends(get_current_admin),
):
    """Ping the county public records portal to verify it is reachable."""
    from app.scrapers.registry import REGISTRY

    cls = REGISTRY.get(county_key.lower())
    if not cls:
        raise HTTPException(status_code=404, detail=f"No scraper registered for '{county_key}'")

    t0 = time.time()
    try:
        async with httpx.AsyncClient(timeout=10, follow_redirects=True) as client:
            resp = await client.head(cls.base_url)
        ms = int((time.time() - t0) * 1000)
        return {
            "success": True,
            "data": {
                "county":      cls.county_name,
                "base_url":    cls.base_url,
                "reachable":   resp.status_code < 500,
                "status_code": resp.status_code,
                "response_ms": ms,
                "error":       None,
            },
        }
    except Exception as exc:
        ms = int((time.time() - t0) * 1000)
        return {
            "success": True,
            "data": {
                "county":      cls.county_name,
                "base_url":    cls.base_url,
                "reachable":   False,
                "status_code": None,
                "response_ms": ms,
                "error":       str(exc),
            },
        }


# ── Private helpers ───────────────────────────────────────────────────────────

async def _get_job_or_404(db: AsyncSession, job_id: str, tenant_id: str) -> Job:
    result = await db.execute(
        select(Job).where(Job.id == job_id, Job.tenant_id == tenant_id)
    )
    job = result.scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
    return job


def _job_row(j: Job) -> dict:
    return {
        "id":                j.id,
        "reference_id":      j.reference_id,
        "status":            j.status.value,
        "county":            j.county,
        "matter_id":         j.matter_id,
        "file_number":       j.file_number,
        "homeowner_name":    j.homeowner_name,
        "property_address":  j.property_address,
        "lien_type":         j.lien_type.value if j.lien_type else None,
        "is_qualifying_lien": j.is_qualifying_lien,
        "has_nfc":           bool(j.nfc_s3_path),
        "queued_at":         j.queued_at.isoformat() if j.queued_at else None,
        "completed_at":      j.completed_at.isoformat() if j.completed_at else None,
    }


def _job_detail(j: Job) -> dict:
    d = _job_row(j)
    d.update({
        "applega_firm_id":  j.applega_firm_id,
        "account_id":       j.account_id,
        "attempts":         j.attempts,
        "last_error":       j.last_error,
        "nfc_path":         j.nfc_s3_path,
        "has_documents":    bool(j.documents_pdf_path),
        "started_at":       j.started_at.isoformat() if j.started_at else None,
        "created_at":       j.created_at.isoformat() if j.created_at else None,
    })
    return d


def _lienholder_row(lh: LienHolder) -> dict:
    return {
        "id":                    lh.id,
        "lienholder_name":       lh.lienholder_name,
        "lender":                lh.lender,
        "trustee":               lh.trustee,
        "lien_type":             lh.lien_type,
        "loan_amount":           lh.loan_amount,
        "recording_date":        lh.recording_date,
        "instrument_number":     lh.instrument_number,
        "send_letter":           lh.send_letter,
        "primary":               lh.primary,
        "vestee":                lh.vestee,
        "applega_synced":        lh.applega_synced,
        "applega_lienholder_id": lh.applega_lienholder_id,
    }


def _lien_result_row(lr: LienResult) -> dict:
    return {
        "id":               lr.id,
        "document_type":    lr.document_type,
        "lien_type":        lr.lien_type,
        "grantor":          lr.grantor,
        "grantee":          lr.grantee,
        "lender":           lr.lender,
        "loan_amount":      lr.loan_amount,
        "recording_date":   lr.recording_date,
        "instrument_number": lr.instrument_number,
        "confidence":       lr.confidence,
        "model_used":       lr.model_used,
        "input_tokens":     lr.input_tokens,
        "output_tokens":    lr.output_tokens,
    }
