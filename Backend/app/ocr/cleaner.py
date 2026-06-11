"""
OCR text cleaner — normalises raw extracted text before sending to Claude AI.
Fixes common OCR artifacts from scanned Texas county deed documents.
"""
from __future__ import annotations

import re


def clean(raw_text: str) -> str:
    """
    Clean and normalise OCR-extracted text from deed/deed-of-trust PDFs.
    Returns text ready for Claude AI analysis.
    """
    if not raw_text:
        return ""

    text = raw_text

    # ── Fix common OCR character substitutions ────────────────────────────
    text = text.replace("|", "I")
    text = text.replace("0", "O") if _is_mostly_caps(text) else text
    text = re.sub(r"[''`]", "'", text)
    text = re.sub(r'["""]', '"', text)

    # ── Normalize whitespace ──────────────────────────────────────────────
    text = re.sub(r"\r\n", "\n", text)
    text = re.sub(r"\r", "\n", text)
    text = re.sub(r"[ \t]+", " ", text)           # multiple spaces → single
    text = re.sub(r"\n{3,}", "\n\n", text)         # max 2 consecutive newlines
    text = re.sub(r" *\n *", "\n", text)           # trim spaces around newlines

    # ── Remove page headers/footers (common in county docs) ──────────────
    text = re.sub(r"Page \d+ of \d+", "", text, flags=re.IGNORECASE)
    text = re.sub(r"^\d+\s*$", "", text, flags=re.MULTILINE)  # lone page numbers

    # ── Fix split words from line wrapping ────────────────────────────────
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)

    # ── Normalize dollar amounts ──────────────────────────────────────────
    text = re.sub(r"\$\s+(\d)", r"$\1", text)
    text = re.sub(r"(\d),(\d{3})", r"\1,\2", text)

    # ── Normalize dates (common Texas deed formats) ───────────────────────
    text = re.sub(r"(\d{1,2})/(\d{1,2})/(\d{2,4})", r"\1/\2/\3", text)

    # ── Strip null bytes and control characters ───────────────────────────
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)

    return text.strip()


def _is_mostly_caps(text: str) -> bool:
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return False
    return sum(1 for c in letters if c.isupper()) / len(letters) > 0.7
