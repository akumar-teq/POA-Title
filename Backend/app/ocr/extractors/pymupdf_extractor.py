"""
Primary OCR extractor — PyMuPDF.
Fast text extraction for digitally-created PDFs.
For scanned/image-based PDFs, text will be empty → triggers Tesseract fallback.
"""
from __future__ import annotations

from loguru import logger

try:
    import fitz  # PyMuPDF
    PYMUPDF_AVAILABLE = True
except ImportError:
    PYMUPDF_AVAILABLE = False


def extract(pdf_path: str) -> str:
    """
    Extract text from a PDF using PyMuPDF.
    Returns empty string if PDF is image-based (no embedded text).
    """
    if not PYMUPDF_AVAILABLE:
        logger.warning("[PyMuPDF] Not installed — skipping")
        return ""

    try:
        doc = fitz.open(pdf_path)
        pages_text: list[str] = []
        page_count = len(doc)

        for page_num in range(page_count):
            page = doc[page_num]
            text = page.get_text("text")
            if text.strip():
                pages_text.append(text)

        doc.close()
        full_text = "\n".join(pages_text).strip()

        logger.debug(
            f"[PyMuPDF] Extracted {len(full_text)} chars from {page_count} pages | {pdf_path}"
        )
        return full_text

    except Exception as e:
        logger.error(f"[PyMuPDF] Extraction failed: {e} | {pdf_path}")
        return ""
