"""
OCR Pipeline — orchestrates text extraction from county deed PDFs.

Strategy:
  1. PyMuPDF  — fast, works on digitally-created PDFs (embedded text)
  2. Tesseract — fallback for scanned/image-based PDFs (no embedded text)

Most Texas county records are scanned image PDFs, so Tesseract is the
primary workhorse. PyMuPDF catches the minority that have embedded text.
"""
from __future__ import annotations

from dataclasses import dataclass
from loguru import logger

from app.ocr.extractors import pymupdf_extractor, tesseract_extractor
from app.ocr import cleaner


# Minimum chars to consider extraction successful
MIN_TEXT_LENGTH = 100


@dataclass
class OCRResult:
    pdf_path: str
    text: str
    extractor_used: str        # "pymupdf" | "tesseract" | "failed"
    char_count: int
    success: bool
    error: str = ""


def process(pdf_path: str) -> OCRResult:
    """
    Extract and clean text from a single PDF.
    Tries PyMuPDF first, falls back to Tesseract for scanned docs.
    """
    logger.info(f"[OCR] Processing: {pdf_path}")

    # ── Step 1: Try PyMuPDF ───────────────────────────────────────────────
    raw_text = pymupdf_extractor.extract(pdf_path)

    if raw_text and len(raw_text.strip()) >= MIN_TEXT_LENGTH:
        clean_text = cleaner.clean(raw_text)
        logger.info(
            f"[OCR] PyMuPDF success | chars={len(clean_text)} | {pdf_path}"
        )
        return OCRResult(
            pdf_path=pdf_path,
            text=clean_text,
            extractor_used="pymupdf",
            char_count=len(clean_text),
            success=True,
        )

    # ── Step 2: Fallback to Tesseract ─────────────────────────────────────
    logger.info(
        f"[OCR] PyMuPDF found no text — falling back to Tesseract | {pdf_path}"
    )
    raw_text = tesseract_extractor.extract(pdf_path)

    if raw_text and len(raw_text.strip()) >= MIN_TEXT_LENGTH:
        clean_text = cleaner.clean(raw_text)
        logger.info(
            f"[OCR] Tesseract success | chars={len(clean_text)} | {pdf_path}"
        )
        return OCRResult(
            pdf_path=pdf_path,
            text=clean_text,
            extractor_used="tesseract",
            char_count=len(clean_text),
            success=True,
        )

    # ── Both failed ───────────────────────────────────────────────────────
    logger.warning(f"[OCR] Both extractors returned no text | {pdf_path}")
    return OCRResult(
        pdf_path=pdf_path,
        text="",
        extractor_used="failed",
        char_count=0,
        success=False,
        error="No text extracted — PDF may be corrupt or blank",
    )


def process_batch(pdf_paths: list[str]) -> list[OCRResult]:
    """Process multiple PDFs and return results for all."""
    results = []
    for path in pdf_paths:
        try:
            result = process(path)
        except Exception as e:
            logger.error(f"[OCR] Unexpected error on {path}: {e}")
            result = OCRResult(
                pdf_path=path,
                text="",
                extractor_used="failed",
                char_count=0,
                success=False,
                error=str(e),
            )
        results.append(result)

    success_count = sum(1 for r in results if r.success)
    logger.info(f"[OCR] Batch complete | {success_count}/{len(results)} succeeded")
    return results
