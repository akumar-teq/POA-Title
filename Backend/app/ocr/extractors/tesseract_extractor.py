"""
Fallback OCR extractor — Tesseract.
Used when PyMuPDF finds no text (scanned/image-based PDFs).
Renders each PDF page as an image then runs Tesseract OCR on it.

Install Tesseract: sudo apt install tesseract-ocr
"""
from __future__ import annotations

from loguru import logger

try:
    import fitz
    PYMUPDF_AVAILABLE = True
except ImportError:
    PYMUPDF_AVAILABLE = False

try:
    import pytesseract
    from PIL import Image
    import io
    TESSERACT_AVAILABLE = True
except ImportError:
    TESSERACT_AVAILABLE = False


# DPI for page rendering — higher = more accurate OCR, slower
RENDER_DPI = 300


def extract(pdf_path: str) -> str:
    """
    Render each PDF page as an image and run Tesseract OCR.
    Returns extracted text or empty string if Tesseract not installed.
    """
    if not TESSERACT_AVAILABLE:
        logger.warning(
            "[Tesseract] pytesseract not installed. "
            "Run: sudo apt install tesseract-ocr && pip install pytesseract Pillow"
        )
        return ""

    if not PYMUPDF_AVAILABLE:
        logger.warning("[Tesseract] PyMuPDF required to render PDF pages")
        return ""

    try:
        doc = fitz.open(pdf_path)
        pages_text: list[str] = []
        page_count = len(doc)
        matrix = fitz.Matrix(RENDER_DPI / 72, RENDER_DPI / 72)

        for page_num in range(page_count):
            page = doc[page_num]
            pixmap = page.get_pixmap(matrix=matrix, alpha=False)

            # Convert pixmap to PIL Image
            img = Image.open(io.BytesIO(pixmap.tobytes("png")))

            # Run Tesseract
            text = pytesseract.image_to_string(img, config="--psm 6")
            if text.strip():
                pages_text.append(text)

        doc.close()
        full_text = "\n".join(pages_text).strip()

        logger.debug(
            f"[Tesseract] Extracted {len(full_text)} chars from {page_count} pages | {pdf_path}"
        )
        return full_text

    except Exception as e:
        logger.error(f"[Tesseract] Extraction failed: {e} | {pdf_path}")
        return ""
