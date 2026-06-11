from sqlalchemy import String, ForeignKey, DateTime, func, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship
from datetime import datetime
from app.models.base import Base, new_uuid


class ScraperResult(Base):
    __tablename__ = "scraper_results"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)

    # ── Multi-tenancy ─────────────────────────────────────────────────────────
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    job_id: Mapped[str] = mapped_column(String(36), ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)

    county: Mapped[str] = mapped_column(String(100), nullable=False)
    source_type: Mapped[str] = mapped_column(String(50), nullable=False)   # CAD | OPR | CaseSearch
    source_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    document_type: Mapped[str] = mapped_column(String(50), nullable=False)  # Deed | DeedOfTrust
    s3_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    reference_id: Mapped[str] = mapped_column(String(30), nullable=False)
    downloaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    job: Mapped["Job"] = relationship("Job", back_populates="scraper_results", lazy="noload")

    __table_args__ = (
        Index("ix_scraper_tenant_job", "tenant_id", "job_id"),
    )
