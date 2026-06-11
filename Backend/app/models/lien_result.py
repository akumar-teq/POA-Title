"""
LienResult — stores Claude AI extraction output per document per job.
One row per PDF analyzed. Multiple rows per job (deed + deed of trust).
"""
from sqlalchemy import String, Float, Integer, Text, ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, TimestampMixin, new_uuid


class LienResult(Base, TimestampMixin):
    __tablename__ = "lien_results"

    id:        Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    job_id:    Mapped[str] = mapped_column(String(36), ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)

    # ── Document metadata ─────────────────────────────────────────────────────
    document_type:     Mapped[str] = mapped_column(String(50),  nullable=False, default="Deed of Trust")
    pdf_path:          Mapped[str] = mapped_column(String(500), nullable=True)

    # ── Claude extracted fields (8 core fields) ───────────────────────────────
    grantor:           Mapped[str]   = mapped_column(String(500), nullable=False, default="")
    grantee:           Mapped[str]   = mapped_column(String(500), nullable=False, default="")
    lender:            Mapped[str]   = mapped_column(String(500), nullable=False, default="")
    trustee:           Mapped[str]   = mapped_column(String(500), nullable=False, default="")
    loan_amount:       Mapped[float] = mapped_column(Float,       nullable=False, default=0.0)
    recording_date:    Mapped[str]   = mapped_column(String(20),  nullable=False, default="")
    legal_description: Mapped[str]   = mapped_column(Text,        nullable=False, default="")
    lien_type:         Mapped[str]   = mapped_column(String(50),  nullable=False, default="Unknown")
    instrument_number: Mapped[str]   = mapped_column(String(100), nullable=True)

    # ── AI metadata ───────────────────────────────────────────────────────────
    confidence:        Mapped[float] = mapped_column(Float,   nullable=False, default=0.0)
    input_tokens:      Mapped[int]   = mapped_column(Integer, nullable=False, default=0)
    output_tokens:     Mapped[int]   = mapped_column(Integer, nullable=False, default=0)
    model_used:        Mapped[str]   = mapped_column(String(50), nullable=True)
    raw_response:      Mapped[str]   = mapped_column(Text, nullable=True)  # full JSON for debugging

    # ── Relationships ─────────────────────────────────────────────────────────
    job: Mapped["Job"] = relationship("Job", back_populates="lien_results", lazy="noload")

    __table_args__ = (
        Index("ix_lien_results_tenant_job", "tenant_id", "job_id"),
    )

    def __repr__(self) -> str:
        return f"<LienResult job={self.job_id} | {self.lien_type} | conf={self.confidence}>"
