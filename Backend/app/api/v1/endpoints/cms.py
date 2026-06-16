"""
Week 8 — CMS (Case Management System) endpoints.
Billing history, audit logs, pipeline health, and tenant info.
All routes are tenant-scoped via x-api-key.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_

from app.core.database import get_db
from app.core.tenant import TenantContext
from app.api.v1.endpoints.auth import get_current_admin
from app.models.billing import BillingRecord
from app.models.audit_log import AuditLog
from app.models.job import Job, JobStatus
from app.models.tenant import Tenant, TenantConfig

router = APIRouter()


@router.get("/tenant")
async def get_tenant_info(
    tenant: TenantContext = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """Current tenant profile + config (billing rate, allowed counties)."""
    t = await db.get(Tenant, tenant.id)
    cfg_res = await db.execute(
        select(TenantConfig).where(TenantConfig.tenant_id == tenant.id)
    )
    cfg = cfg_res.scalar_one_or_none()

    return {
        "success": True,
        "data": {
            "tenant": {
                "id":        t.id if t else tenant.id,
                "firm_id":   tenant.firm_id,
                "name":      tenant.name,
                "plan":      tenant.plan,
                "is_active": tenant.is_active,
            },
            "config": {
                "price_per_search_cents": cfg.price_per_search_cents if cfg else 500,
                "currency":               cfg.currency              if cfg else "USD",
                "max_concurrent_jobs":    cfg.max_concurrent_jobs   if cfg else 5,
                "allowed_counties":       cfg.allowed_counties       if cfg else None,
            } if cfg else None,
        },
    }


@router.get("/billing")
async def get_billing(
    year: int | None       = Query(None),
    month: int | None      = Query(None),
    page: int              = Query(1, ge=1),
    per_page: int          = Query(25, ge=1, le=100),
    tenant: TenantContext  = Depends(get_current_admin),
    db: AsyncSession       = Depends(get_db),
):
    """Billing records with monthly totals."""
    from sqlalchemy import extract

    filters = [BillingRecord.tenant_id == tenant.id]
    if year:
        filters.append(BillingRecord.year == year)
    if month:
        filters.append(extract("month", BillingRecord.billed_at) == month)

    # Total amount
    total_res = await db.execute(
        select(func.sum(BillingRecord.amount_cents))
        .where(and_(*filters))
    )
    total_cents = total_res.scalar_one() or 0

    # Row count
    count_res = await db.execute(
        select(func.count(BillingRecord.id)).where(and_(*filters))
    )
    total_rows = count_res.scalar_one()

    # Paginated records
    offset = (page - 1) * per_page
    rows_res = await db.execute(
        select(BillingRecord)
        .where(and_(*filters))
        .order_by(BillingRecord.billed_at.desc())
        .offset(offset)
        .limit(per_page)
    )
    records = rows_res.scalars().all()

    # Monthly breakdown
    monthly_res = await db.execute(
        select(
            BillingRecord.year,
            extract("month", BillingRecord.billed_at).label("month"),
            func.count(BillingRecord.id).label("count"),
            func.sum(BillingRecord.amount_cents).label("total_cents"),
        )
        .where(BillingRecord.tenant_id == tenant.id)
        .group_by(BillingRecord.year, "month")
        .order_by(BillingRecord.year.desc(), "month")
        .limit(12)
    )
    monthly = [
        {
            "year":  int(r.year),
            "month": int(r.month),
            "count": r.count,
            "total_usd": round(r.total_cents / 100, 2),
        }
        for r in monthly_res
    ]

    return {
        "success": True,
        "data": {
            "records": [_billing_row(r) for r in records],
            "summary": {
                "total_searches": total_rows,
                "total_usd":      round(total_cents / 100, 2),
            },
            "monthly_breakdown": monthly,
            "pagination": {
                "page":     page,
                "per_page": per_page,
                "total":    total_rows,
                "pages":    max(1, -(-total_rows // per_page)),
            },
        },
    }


@router.get("/audit-logs")
async def get_audit_logs(
    event: str | None     = Query(None, description="Filter by event type"),
    level: str | None     = Query(None, description="info | warning | error"),
    job_id: str | None    = Query(None),
    page: int             = Query(1, ge=1),
    per_page: int         = Query(50, ge=1, le=200),
    tenant: TenantContext = Depends(get_current_admin),
    db: AsyncSession      = Depends(get_db),
):
    """Paginated audit log viewer with event/level/job filters."""
    filters = [AuditLog.tenant_id == tenant.id]
    if event:
        filters.append(AuditLog.event == event.upper())
    if level:
        filters.append(AuditLog.level == level.lower())
    if job_id:
        filters.append(AuditLog.job_id == job_id)

    count_res = await db.execute(
        select(func.count(AuditLog.id)).where(and_(*filters))
    )
    total = count_res.scalar_one()

    offset = (page - 1) * per_page
    rows_res = await db.execute(
        select(AuditLog)
        .where(and_(*filters))
        .order_by(AuditLog.created_at.desc())
        .offset(offset)
        .limit(per_page)
    )
    logs = rows_res.scalars().all()

    return {
        "success": True,
        "data": {
            "logs": [_audit_row(lg) for lg in logs],
            "pagination": {
                "page":     page,
                "per_page": per_page,
                "total":    total,
                "pages":    max(1, -(-total // per_page)),
            },
        },
    }


@router.get("/pipeline-health")
async def get_pipeline_health(
    tenant: TenantContext = Depends(get_current_admin),
    db: AsyncSession      = Depends(get_db),
):
    """Pipeline health: job counts by status, error rate, avg completion time."""
    from datetime import datetime, timezone, timedelta
    from sqlalchemy import case

    # All-time counts by status
    status_res = await db.execute(
        select(Job.status, func.count(Job.id).label("count"))
        .where(Job.tenant_id == tenant.id)
        .group_by(Job.status)
    )
    by_status = {r.status.value: r.count for r in status_res}
    total = sum(by_status.values())

    # Last 7 days
    since = datetime.now(timezone.utc) - timedelta(days=7)
    recent_res = await db.execute(
        select(func.count(Job.id))
        .where(Job.tenant_id == tenant.id, Job.created_at >= since)
    )
    recent_count = recent_res.scalar_one()

    # Error rate
    failed = by_status.get("FAILED", 0)
    error_rate = round((failed / total * 100), 1) if total else 0

    # Avg completion time (completed jobs only)
    avg_res = await db.execute(
        select(
            func.avg(
                func.extract("epoch", Job.completed_at) -
                func.extract("epoch", Job.started_at)
            )
        )
        .where(
            Job.tenant_id == tenant.id,
            Job.status == JobStatus.COMPLETED,
            Job.completed_at.isnot(None),
            Job.started_at.isnot(None),
        )
    )
    avg_seconds = avg_res.scalar_one()
    avg_minutes = round(avg_seconds / 60, 1) if avg_seconds else None

    return {
        "success": True,
        "data": {
            "total_jobs":         total,
            "jobs_last_7_days":   recent_count,
            "error_rate_pct":     error_rate,
            "avg_completion_min": avg_minutes,
            "by_status":          by_status,
        },
    }


# ── Helpers ───────────────────────────────────────────────────────────────────

def _billing_row(r: BillingRecord) -> dict:
    return {
        "id":           r.id,
        "job_id":       r.job_id,
        "reference_id": r.reference_id,
        "county":       r.county,
        "lien_type":    r.lien_type.value if r.lien_type else None,
        "amount_usd":   round(r.amount_cents / 100, 2),
        "billed_at":    r.billed_at.isoformat(),
        "week_number":  r.week_number,
        "year":         r.year,
    }


def _audit_row(lg: AuditLog) -> dict:
    return {
        "id":         lg.id,
        "job_id":     lg.job_id,
        "event":      lg.event,
        "level":      lg.level,
        "message":    lg.message,
        "meta":       lg.meta,
        "ip_address": lg.ip_address,
        "created_at": lg.created_at.isoformat(),
    }
