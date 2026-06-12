"""
Week 7 — Applega CRM writeback client.
Calls Chris's API to create lienholders and update legal descriptions.

Config required (Backend/.env):
    APPLEGA_BASE_URL=https://api.applega.com   ← provided by Chris
    APPLEGA_API_KEY=<key>                       ← provided by Chris

If APPLEGA_BASE_URL is empty the client is disabled and all calls return
gracefully so the pipeline continues without writeback.
"""
from __future__ import annotations

import httpx
from loguru import logger

from app.core.config import get_settings

settings = get_settings()

TIMEOUT = 30  # seconds


def _is_configured() -> bool:
    return bool(settings.applega_base_url and settings.applega_api_key)


def _headers() -> dict:
    return {
        "Authorization": f"Bearer {settings.applega_api_key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }


def create_lienholder(
    account_id: str,
    matter_id: str,
    lienholder_name: str,
    lienholder_address: str,
    lender: str,
    trustee: str,
    loan_amount: float,
    recording_date: str,
    lien_type: str,
    send_letter: bool,
    primary: bool,
    vestee: bool,
) -> str | None:
    """
    POST /lienholders — create a lienholder record in Applega.
    Returns the Applega lienholder_id on success, None on failure.

    Per Annie's doc (point 3 + 4), payload includes all core fields
    plus the send_letter/primary/vestee flags.
    """
    if not _is_configured():
        logger.info("[Applega] Base URL not configured — skipping lienholder create")
        return None

    url = f"{settings.applega_base_url.rstrip('/')}/lienholders"
    body = {
        "matter_id":          matter_id,
        "account_id":         account_id,
        "lienholder_name":    lienholder_name,
        "lienholder_address": lienholder_address,
        "lender":             lender,
        "trustee":            trustee,
        "loan_amount":        str(loan_amount),
        "recording_date":     recording_date,
        "lien_type":          lien_type,
        "send_letter":        send_letter,
        "primary":            primary,
        "vestee":             vestee,
    }

    try:
        resp = httpx.post(url, json=body, headers=_headers(), timeout=TIMEOUT)
        resp.raise_for_status()
        data = resp.json()
        lienholder_id = (
            data.get("lienholder_id")
            or data.get("id")
            or data.get("data", {}).get("id")
        )
        logger.info(
            f"[Applega] Lienholder created | matter={matter_id} "
            f"| lender={lender} | id={lienholder_id}"
        )
        return str(lienholder_id) if lienholder_id else None
    except httpx.HTTPStatusError as e:
        logger.error(
            f"[Applega] HTTP error creating lienholder | "
            f"status={e.response.status_code} | body={e.response.text[:200]}"
        )
        return None
    except Exception as e:
        logger.error(f"[Applega] Lienholder create failed: {e}")
        return None


def update_legal_description(account_id: str, legal_description: str) -> bool:
    """
    PUT /account/{id} — write extracted legal description back to Applega.
    Per Annie's doc (point 2, pending confirmation from Chris).
    Returns True on success.
    """
    if not _is_configured():
        logger.info("[Applega] Base URL not configured — skipping legal description update")
        return False

    url = f"{settings.applega_base_url.rstrip('/')}/account/{account_id}"
    body = {"legal_description": legal_description}

    try:
        resp = httpx.put(url, json=body, headers=_headers(), timeout=TIMEOUT)
        resp.raise_for_status()
        logger.info(f"[Applega] Legal description updated | account={account_id}")
        return True
    except httpx.HTTPStatusError as e:
        logger.error(
            f"[Applega] HTTP error updating legal description | "
            f"status={e.response.status_code} | body={e.response.text[:200]}"
        )
        return False
    except Exception as e:
        logger.error(f"[Applega] Legal description update failed: {e}")
        return False
