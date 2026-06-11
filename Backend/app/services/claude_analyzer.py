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

_client: anthropic.Anthropic | None = None


def _get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        if not settings.anthropic_api_key or settings.anthropic_api_key == "sk-ant-api03-your-key-here":
            raise RuntimeError("ANTHROPIC_API_KEY is not configured in .env")
        _client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
    return _client


# ── Lien type classification rules ───────────────────────────────────────────

LIEN_TYPES = [
    "Purchase Money",
    "Owelty of Partition",
    "Renewal and Extension",
    "Cash Advanced/HELOC",
    "Unknown",
]

# ── JSON schema for structured output ────────────────────────────────────────

LIEN_JSON_SCHEMA = {
    "type": "object",
    "properties": {
        "grantor": {
            "type": "string",
            "description": "Borrower(s) / property owner(s) granting the lien",
        },
        "grantee": {
            "type": "string",
            "description": "Party receiving the lien (lender or trustee)",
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
            "description": "Principal loan amount in USD — numeric only, no $ symbol",
        },
        "recording_date": {
            "type": "string",
            "description": "Date the instrument was recorded — YYYY-MM-DD format",
        },
        "legal_description": {
            "type": "string",
            "description": "Full legal description of the property",
        },
        "lien_type": {
            "type": "string",
            "enum": LIEN_TYPES,
            "description": "Classification per Texas Property Code",
        },
        "instrument_number": {
            "type": "string",
            "description": "County clerk instrument/document number if present",
        },
        "confidence": {
            "type": "number",
            "description": "Extraction confidence 0.0–1.0",
        },
    },
    "required": [
        "grantor", "grantee", "lender", "trustee",
        "loan_amount", "recording_date", "legal_description",
        "lien_type", "confidence",
    ],
}

# ── System prompt ─────────────────────────────────────────────────────────────

SYSTEM_PROMPT = """You are a Texas real estate paralegal specializing in lien analysis.
Extract structured data from deed of trust and warranty deed documents.

Lien type classification rules (Texas Property Code):
- Purchase Money: loan proceeds used to PURCHASE the property
- Owelty of Partition: lien created to equalize value when co-owners partition property
- Renewal and Extension: refinance or extension of an EXISTING lien on the same property
- Cash Advanced/HELOC: home equity loan, HELOC, or cash-out refinance after purchase
- Unknown: text too degraded or ambiguous to classify with confidence

Extraction rules:
- Return ONLY valid JSON — no markdown fences, no explanations, no preamble.
- Absent fields: use "" for strings, 0 for numbers.
- loan_amount: numeric only e.g. 285000.00 never "$285,000".
- recording_date: YYYY-MM-DD — infer year from context if partial.
- confidence: 0.9-1.0 = clean text, 0.6-0.9 = minor OCR issues, <0.6 = degraded scan."""


# ── Core extraction function ──────────────────────────────────────────────────

def analyze_lien_document(
    ocr_text: str,
    county: str,
    document_type: str = "Deed of Trust",
) -> dict:
    """
    Send OCR-extracted text to Claude and return structured lien fields.

    Returns dict with extracted fields + _usage metadata.
    Raises RuntimeError if API key not configured or API call fails.
    """
    client = _get_client()

    trimmed = ocr_text[: settings.claude_ocr_char_limit]
    if len(ocr_text) > settings.claude_ocr_char_limit:
        logger.warning(
            f"[Claude] Text truncated {len(ocr_text):,} → {settings.claude_ocr_char_limit:,} chars"
        )

    user_message = (
        f"Extract lien information from this {document_type} "
        f"recorded in {county} County, Texas.\n\n"
        f"Return ONLY valid JSON. No markdown. No commentary.\n\n"
        f"Document text:\n{trimmed}"
    )

    logger.info(
        f"[Claude] Analyzing | county={county} | type={document_type} "
        f"| chars={len(trimmed):,} | model={settings.claude_model}"
    )

    # Use streaming to avoid timeouts on large OCR payloads
    with client.messages.stream(
        model=settings.claude_model,
        max_tokens=settings.claude_max_tokens,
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

    # Extract text block (skip thinking blocks if present)
    raw_json = next(
        (b.text for b in message.content if hasattr(b, "text") and b.text.strip().startswith("{")),
        None,
    )

    if not raw_json:
        raise RuntimeError(f"[Claude] No JSON in response. Content: {message.content}")

    result = json.loads(raw_json)

    logger.info(
        f"[Claude] Done | lien_type={result.get('lien_type')} "
        f"| confidence={result.get('confidence')} "
        f"| tokens={message.usage.input_tokens}+{message.usage.output_tokens}"
    )

    result["_usage"] = {
        "input_tokens":  message.usage.input_tokens,
        "output_tokens": message.usage.output_tokens,
        "model":         settings.claude_model,
    }
    return result


def analyze_batch(
    ocr_texts: list[str],
    county: str,
    document_types: list[str] | None = None,
) -> list[dict]:
    """
    Analyze multiple OCR-extracted documents for a single job.
    Returns list of extraction results (one per document).
    Skips blank texts rather than sending empty calls to Claude.
    """
    results = []
    types = document_types or ["Deed of Trust"] * len(ocr_texts)

    for i, (text, doc_type) in enumerate(zip(ocr_texts, types)):
        if not text or len(text.strip()) < 100:
            logger.warning(f"[Claude] Skipping doc {i+1} — text too short")
            continue
        try:
            result = analyze_lien_document(text, county, doc_type)
            result["_doc_index"] = i
            results.append(result)
        except Exception as e:
            logger.error(f"[Claude] Doc {i+1} failed: {e}")
            results.append({
                "_doc_index": i,
                "_error": str(e),
                "lien_type": "Unknown",
                "confidence": 0.0,
            })

    return results


def pick_primary_lien(results: list[dict]) -> dict | None:
    """
    From multiple document extractions, pick the most relevant lien result.
    Priority: highest confidence DOT result, or any result with known lien type.
    """
    if not results:
        return None

    valid = [r for r in results if "_error" not in r and r.get("lien_type") != "Unknown"]
    if valid:
        return max(valid, key=lambda r: r.get("confidence", 0))

    return max(results, key=lambda r: r.get("confidence", 0))
