"""
LienHolder — lienholder data extracted per job, ready for Applega writeback (Week 7).
One row per lienholder identified. Stores send_letter/primary/vestee flags
per Annie's lien type rules.
"""
from sqlalchemy import String, Float, Boolean, Text, ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, TimestampMixin, new_uuid


class LienHolder(Base, TimestampMixin):
    __tablename__ = "lienholders"

    id:        Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    tenant_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenants.id"), nullable=False, index=True)
    job_id:    Mapped[str] = mapped_column(String(36), ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True)

    # ── Core lienholder fields (from Claude extraction) ───────────────────────
    lienholder_name:    Mapped[str]   = mapped_column(String(500), nullable=False, default="")
    lienholder_address: Mapped[str]   = mapped_column(String(500), nullable=False, default="")
    lender:             Mapped[str]   = mapped_column(String(500), nullable=False, default="")
    trustee:            Mapped[str]   = mapped_column(String(500), nullable=False, default="")
    loan_amount:        Mapped[float] = mapped_column(Float,       nullable=False, default=0.0)
    recording_date:     Mapped[str]   = mapped_column(String(20),  nullable=False, default="")
    legal_description:  Mapped[str]   = mapped_column(Text,        nullable=True)
    instrument_number:  Mapped[str]   = mapped_column(String(100), nullable=True)
    lien_type:          Mapped[str]   = mapped_column(String(50),  nullable=False, default="Unknown")

    # ── Applega flags (set by lien type rules per Annie) ──────────────────────
    # Purchase Money        → send_letter=False, primary=False, vestee=False
    # Owelty of Partition   → send_letter=True,  primary=True,  vestee=True
    # Renewal and Extension → send_letter=True,  primary=True,  vestee=True
    # Cash Advanced/HELOC   → send_letter=True,  primary=True,  vestee=True
    send_letter: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    primary:     Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    vestee:      Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    # ── Applega writeback status (Week 7) ─────────────────────────────────────
    applega_synced:       Mapped[bool] = mapped_column(Boolean,     nullable=False, default=False)
    applega_lienholder_id: Mapped[str] = mapped_column(String(100), nullable=True)

    # ── Relationships ─────────────────────────────────────────────────────────
    job: Mapped["Job"] = relationship("Job", back_populates="lienholders", lazy="noload")

    __table_args__ = (
        Index("ix_lienholders_tenant_job", "tenant_id", "job_id"),
    )

    def __repr__(self) -> str:
        return f"<LienHolder {self.lender} | {self.lien_type} | job={self.job_id}>"


# ── Flag rules per lien type ──────────────────────────────────────────────────

LIEN_FLAGS: dict[str, dict] = {
    "Purchase Money":       {"send_letter": False, "primary": False, "vestee": False},
    "Owelty of Partition":  {"send_letter": True,  "primary": True,  "vestee": True},
    "Renewal and Extension":{"send_letter": True,  "primary": True,  "vestee": True},
    "Cash Advanced/HELOC":  {"send_letter": True,  "primary": True,  "vestee": True},
    "Unknown":              {"send_letter": False, "primary": False, "vestee": False},
}


def get_flags(lien_type: str) -> dict:
    return LIEN_FLAGS.get(lien_type, LIEN_FLAGS["Unknown"])
