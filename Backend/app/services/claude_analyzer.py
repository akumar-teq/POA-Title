"""
Week 5 — Claude AI lien document analyzer.
Receives OCR-extracted text from a deed/deed-of-trust PDF and returns
structured lien data as a validated Python dict.
"""
from __future__ import annotations

import json
import anthropic
from loguru import logger

from app.core.config import get_settings

settings = get_settings()

# Lazy singleton — client created once when first needed
_client: anthropic.Anthropic | None = None


def _get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        if not settings.anthropic_api_key:
            raise RuntimeError("ANTHROPIC_API_KEY is not set in .env")
        _client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
    return _client


# ── Lien Types ────────────────────────────────────────────────────────────────

LIEN_TYPES = [
    "Purchase Money",
    "Owelty of Partition",
    "Renewal and Extension",
    "Cash Advanced/HELOC",
    "Unknown",
]

# ── Structured output schema ──────────────────────────────────────────────────

LIEN_JSON_SCHEMA = {
    "type": "object",
    "properties": {
        "grantor": {
            "type": "string",
            "description": "Borrower(s) / property owner(s) granting the lien",
        },
        "grantee": {
            "type": "string",
            "description": "Party receiving the lien (usually the lender or trustee)",
        },
        "lender": {
            "type": "string",
            "description": "Financial institution providing the loan",
        },
        "trustee": {
            "type": "string",
            "description": "Third-party trustee named in the deed of trust",
        },
        "loan_amount": {
            "type": "number",
            "description": "Principal loan amount in USD (numeric only, no $ symbol)",
        },
        "recording_date": {
            "type": "string",
            "description": "Date the instrument was recorded — ISO 8601 format YYYY-MM-DD",
        },
        "legal_description": {
            "type": "string",
            "description": "Full legal description of the property from the document",
        },
        "lien_type": {
            "type": "string",
            "enum": LIEN_TYPES,
            "description": "Classification of lien based on Texas real property law",
        },
        "instrument_number": {
            "type": "string",
            "description": "County clerk instrument/document number if present",
        },
        "confidence": {
            "type": "number",
            "description": "Extraction confidence 0.0-1.0 — lower when OCR text is degraded",
        },
    },
    "required": [
        "grantor",
        "grantee",
        "lender",
        "trustee",
        "loan_amount",
        "recording_date",
        "legal_description",
        "lien_type",
        "confidence",
    ],
}

# ── System prompt ─────────────────────────────────────────────────────────────

SYSTEM_PROMPT = """You are a Texas real estate paralegal specializing in lien analysis.
Your task is to extract structured data from deed of trust and warranty deed documents.

Lien type classification rules (Texas Property Code):
- Purchase Money: loan proceeds used to purchase the property (purchase-money mortgage)
- Owelty of Partition: lien created to equalize value when co-owners partition property
- Renewal and Extension: refinance or extension of an existing lien against the same property
- Cash Advanced/HELOC: home equity loan, home equity line of credit, or cash-out refinance
- Unknown: text is too degraded or ambiguous to classify confidently

Important:
- Return ONLY valid JSON. No explanations, preamble, or markdown fences.
- If a field is genuinely absent from the document, use an empty string (for strings) or 0 (for numbers).
- For loan_amount, return the raw number (e.g. 285000.00), never a formatted string.
- recording_date must be YYYY-MM-DD; infer the year from context if only partial date is visible.
- confidence reflects overall OCR quality and extraction certainty, not just one field."""


# ── Main function ─────────────────────────────────────────────────────────────

def analyze_lien_document(ocr_text: str, county: str, document_type: str = "Deed of Trust") -> dict:
    """
    Send OCR-extracted PDF text to Claude and return structured lien fields.

    Args:
        ocr_text:       Raw text from PyMuPDF extraction (may be messy/scanned)
        county:         Texas county name — used to give Claude localization context
        document_type:  "Deed of Trust", "Warranty Deed", etc.

    Returns:
        dict with 10 structured fields + raw model usage stats
    """
    client = _get_client()

    # Truncate to avoid exceeding context or burning excess tokens on boilerplate
    trimmed_text = ocr_text[: settings.claude_ocr_char_limit]
    if len(ocr_text) > settings.claude_ocr_char_limit:
        logger.warning(
            f"[Claude] OCR text truncated from {len(ocr_text):,} to {settings.claude_ocr_char_limit:,} chars "
            f"| county={county}"
        )

    user_message = (
        f"Extract lien information from this {document_type} recorded in {county} County, Texas.\n\n"
        f"Return ONLY valid JSON conforming to the schema. No markdown, no commentary.\n\n"
        f"Document text:\n{trimmed_text}"
    )

    logger.info(f"[Claude] Sending document for analysis | county={county} | type={document_type} | chars={len(trimmed_text):,}")

    # Stream to avoid timeout on large OCR payloads
    with client.messages.stream(
        model=settings.claude_model,
        max_tokens=settings.claude_max_tokens,
        thinking={"type": "adaptive"},
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_message}],
        output_config={
            "format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "lien_extraction",
                    "strict": True,
                    "schema": LIEN_JSON_SCHEMA,
                },
            }
        },
    ) as stream:
        message = stream.get_final_message()

    raw_json = message.content[0].text
    result = json.loads(raw_json)

    logger.info(
        f"[Claude] Extraction complete | lien_type={result.get('lien_type')} "
        f"| confidence={result.get('confidence')} "
        f"| input_tokens={message.usage.input_tokens} "
        f"| output_tokens={message.usage.output_tokens}"
    )

    # Attach token usage for cost tracking
    result["_usage"] = {
        "input_tokens": message.usage.input_tokens,
        "output_tokens": message.usage.output_tokens,
        "model": settings.claude_model,
    }

    return result
