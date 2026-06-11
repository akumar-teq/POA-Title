from sqlalchemy import String, ForeignKey, Integer, DateTime, func, Enum as SAEnum, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship
from datetime import datetime
from app.models.base import Base, new_uuid
from app.models.job import LienType


class BillingRecord(Base):
    __tablename__ = "billing_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)

    # ── Multi-tenancy ─────────────────────────────────────────────────────────
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    job_id: Mapped[str] = mapped_column(String(36), ForeignKey("jobs.id"), unique=True, nullable=False)

    reference_id: Mapped[str] = mapped_column(String(30), nullable=False)
    county: Mapped[str] = mapped_column(String(100), nullable=False)
    lien_type: Mapped[LienType | None] = mapped_column(SAEnum(LienType), nullable=True)
    amount_cents: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="USD", nullable=False)
    billed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    week_number: Mapped[int] = mapped_column(Integer, nullable=False)
    year: Mapped[int] = mapped_column(Integer, nullable=False)

    job: Mapped["Job"] = relationship("Job", back_populates="billing", lazy="noload")

    __table_args__ = (
        Index("ix_billing_tenant_billed", "tenant_id", "billed_at"),
        Index("ix_billing_tenant_year_week", "tenant_id", "year", "week_number"),
    )
