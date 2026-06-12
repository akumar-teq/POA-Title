"""
Week 6 — Lien detection engine.
Takes the list of LienHolder rows already saved to DB and determines:
  - Whether any qualifying lien exists (send_letter=True)
  - The primary lien type for the Job record
  - Which lienholders require action (vestee / letter)
"""
from __future__ import annotations

from dataclasses import dataclass, field

from app.models.lienholder import LienHolder, LIEN_FLAGS


# Lien types that qualify for NFC action (Annie's rule: send_letter=True)
QUALIFYING_TYPES = {
    lien_type
    for lien_type, flags in LIEN_FLAGS.items()
    if flags["send_letter"]
}


@dataclass
class LienSummary:
    has_qualifying_lien: bool
    primary_lien_type: str        # lien type string (not enum) for the most significant lien
    qualifying_lienholders: list[LienHolder] = field(default_factory=list)
    all_lienholders: list[LienHolder] = field(default_factory=list)


def detect(lienholders: list[LienHolder]) -> LienSummary:
    """
    Analyse saved LienHolder rows for a job and return a LienSummary.

    Priority for primary_lien_type:
      1. Qualifying lien with highest loan_amount
      2. Any lien found (even Purchase Money)
      3. "Unknown" if nothing found
    """
    qualifying = [lh for lh in lienholders if lh.lien_type in QUALIFYING_TYPES]
    has_qualifying = len(qualifying) > 0

    # Determine primary lien type
    if qualifying:
        # Pick qualifying lien with highest loan amount as the "primary"
        primary = max(qualifying, key=lambda lh: lh.loan_amount or 0)
        primary_type = primary.lien_type
    elif lienholders:
        primary = max(lienholders, key=lambda lh: lh.loan_amount or 0)
        primary_type = primary.lien_type
    else:
        primary_type = "Unknown"

    return LienSummary(
        has_qualifying_lien=has_qualifying,
        primary_lien_type=primary_type,
        qualifying_lienholders=qualifying,
        all_lienholders=lienholders,
    )


def load_lienholders_for_job(job_id: str, tenant_id: str) -> list[LienHolder]:
    """Sync DB query — called from Celery worker."""
    from app.core.database import SyncSessionLocal
    from sqlalchemy import select

    with SyncSessionLocal() as session:
        rows = session.execute(
            select(LienHolder).where(
                LienHolder.job_id == job_id,
                LienHolder.tenant_id == tenant_id,
            )
        ).scalars().all()
    return list(rows)
