"""
Shared utilities for Tyler Technologies PublicSearch portal scrapers.
Used by Bexar, Dallas, Collin, Tarrant, Travis, Williamson, etc.
"""
from __future__ import annotations

import io

import fitz  # PyMuPDF
from PIL import Image


def save_images_as_pdf(images: list[Image.Image], local_path: str, source_dpi: int = 200) -> None:
    """
    Save a list of PIL images as a compact 1-bit PDF (same format as county-issued PDFs).

    Why 1-bit: county recording offices distribute scanned deeds as bilevel
    (black/white only) images, achieving ~100 KB/page vs ~1 MB/page for 8-bit
    color/gray. A threshold of 200 (out of 255) keeps text, stamps, and
    notarial seals as black while turning near-white backgrounds pure white.
    This matches the reference PDFs that clients receive from the county.

    source_dpi is the physical resolution of the scan — used to set page
    dimensions in PDF points (1 pt = 1/72 in) so the page size is correct.
    """
    doc = fitz.open()
    for img in images:
        gray = img.convert("L")
        # Threshold: pixels below 200 (dark) → black; 200+ (light/white bg) → white
        binary = gray.point(lambda x: 255 if x >= 200 else 0).convert("1")
        buf = io.BytesIO()
        binary.save(buf, format="PNG", optimize=True)
        png_bytes = buf.getvalue()
        w, h = binary.size
        pt_w = w / source_dpi * 72
        pt_h = h / source_dpi * 72
        page = doc.new_page(width=pt_w, height=pt_h)
        page.insert_image(fitz.Rect(0, 0, pt_w, pt_h), stream=png_bytes)
    doc.save(local_path, garbage=4, deflate=True)
    doc.close()
