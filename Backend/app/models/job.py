import enum
from datetime import datetime
from sqlalchemy import String, Boolean, Integer, DateTime, ForeignKey, Enum as SAEnum, Text, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, TimestampMixin, new_uuid


class JobStatus(str, enum.Enum):
    QUEUED = "QUEUED"
    PROCESSING = "PROCESSING"
    SCRAPING = "SCRAPING"
    OCR_PROCESSING = "OCR_PROCESSING"
    AI_ANALYSIS = "AI_ANALYSIS"
    GENERATING_NFC = "GENERATING_NFC"
    WRITING_BACK = "WRITING_BACK"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    RETRYING = "RETRYING"


class LienType(str, enum.Enum):
    PURCHASE_MONEY = "PURCHASE_MONEY"
    OWELTY_OF_PARTITION = "OWELTY_OF_PARTITION"
    RENEWAL_AND_EXTENSION = "RENEWAL_AND_EXTENSION"
    CASH_ADVANCED_HELOC = "CASH_ADVANCED_HELOC"
    NO_LIEN_FOUND = "NO_LIEN_FOUND"


class Job(Base, TimestampMixin):
    __tablename__ = "jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    reference_id: Mapped[str] = mapped_column(String(30), unique=True, nullable=False, index=True)

    # ── Multi-tenancy ─────────────────────────────────────────────────────────
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)

    # Applega payload
    homeowner_name: Mapped[str] = mapped_column(String(200), nullable=False)
    property_address: Mapped[str] = mapped_column(String(500), nullable=False)
    county: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    file_number: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    applega_firm_id: Mapped[str] = mapped_column(String(100), nullable=False)
    matter_id: Mapped[str] = mapped_column(String(100), nullable=False)
    account_id: Mapped[str] = mapped_column(String(100), nullable=False)

    # Processing
    status: Mapped[JobStatus] = mapped_column(SAEnum(JobStatus), default=JobStatus.QUEUED, nullable=False, index=True)
    priority: Mapped[int] = mapped_column(Integer, default=0)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Timing
    queued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Results
    lien_type: Mapped[LienType | None] = mapped_column(SAEnum(LienType), nullable=True)
    is_qualifying_lien: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    nfc_s3_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    documents_pdf_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    deed_s3_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    deed_of_trust_s3_path: Mapped[str | None] = mapped_column(String(500), nullable=True)

    # Relationships
    tenant: Mapped["Tenant"] = relationship("Tenant", back_populates="jobs", lazy="noload")
    scraper_results: Mapped[list["ScraperResult"]] = relationship("ScraperResult", back_populates="job", lazy="noload", cascade="all, delete-orphan")
    lien_results: Mapped[list["LienResult"]] = relationship("LienResult", back_populates="job", lazy="noload", cascade="all, delete-orphan")
    lienholders: Mapped[list["LienHolder"]] = relationship("LienHolder", back_populates="job", lazy="noload", cascade="all, delete-orphan")
    audit_logs: Mapped[list["AuditLog"]] = relationship("AuditLog", back_populates="job", lazy="noload")
    billing: Mapped["BillingRecord | None"] = relationship("BillingRecord", back_populates="job", lazy="noload", uselist=False)

    # Composite index: every query is tenant-scoped first
    __table_args__ = (
        Index("ix_jobs_tenant_status", "tenant_id", "status"),
        Index("ix_jobs_tenant_county", "tenant_id", "county"),
        Index("ix_jobs_tenant_created", "tenant_id", "created_at"),
    )

    def __repr__(self) -> str:
        return f"<Job {self.reference_id} | {self.county} | {self.status}>"
