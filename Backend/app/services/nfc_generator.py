"""
Week 6 — Nothing Further Certificate (NFC) PDF generator.
Uses reportlab to produce a professional legal certificate.
"""
from __future__ import annotations

import os
from datetime import date, datetime, timezone
from pathlib import Path

from loguru import logger
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_JUSTIFY
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.core.config import get_settings
from app.services.lien_detector import LienSummary

settings = get_settings()

# Brand colours
NAVY  = colors.HexColor("#1a3c5e")
LIGHT = colors.HexColor("#e8eef4")
GREY  = colors.HexColor("#666666")


def _styles():
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "Title",
            parent=base["Heading1"],
            fontSize=18,
            textColor=NAVY,
            alignment=TA_CENTER,
            spaceAfter=4,
            fontName="Helvetica-Bold",
        ),
        "subtitle": ParagraphStyle(
            "Subtitle",
            parent=base["Normal"],
            fontSize=10,
            textColor=GREY,
            alignment=TA_CENTER,
            spaceAfter=4,
        ),
        "section": ParagraphStyle(
            "Section",
            parent=base["Normal"],
            fontSize=11,
            textColor=NAVY,
            fontName="Helvetica-Bold",
            spaceBefore=14,
            spaceAfter=4,
        ),
        "body": ParagraphStyle(
            "Body",
            parent=base["Normal"],
            fontSize=9,
            leading=14,
            alignment=TA_LEFT,
        ),
        "cert": ParagraphStyle(
            "Cert",
            parent=base["Normal"],
            fontSize=9,
            leading=14,
            alignment=TA_JUSTIFY,
            spaceBefore=8,
        ),
        "small": ParagraphStyle(
            "Small",
            parent=base["Normal"],
            fontSize=8,
            textColor=GREY,
            alignment=TA_CENTER,
        ),
        "label": ParagraphStyle(
            "Label",
            parent=base["Normal"],
            fontSize=9,
            fontName="Helvetica-Bold",
        ),
        "value": ParagraphStyle(
            "Value",
            parent=base["Normal"],
            fontSize=9,
        ),
    }


def _info_table(rows: list[tuple[str, str]], styles) -> Table:
    """Two-column key/value table for property details."""
    data = [
        [Paragraph(k, styles["label"]), Paragraph(v or "—", styles["value"])]
        for k, v in rows
    ]
    t = Table(data, colWidths=[1.8 * inch, 5.0 * inch])
    t.setStyle(TableStyle([
        ("BACKGROUND",  (0, 0), (-1, 0), LIGHT),
        ("ROWBACKGROUNDS", (0, 0), (-1, -1), [colors.white, LIGHT]),
        ("BOX",         (0, 0), (-1, -1), 0.5, colors.HexColor("#cccccc")),
        ("INNERGRID",   (0, 0), (-1, -1), 0.25, colors.HexColor("#dddddd")),
        ("LEFTPADDING",  (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING",   (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING",(0, 0), (-1, -1), 5),
        ("VALIGN",      (0, 0), (-1, -1), "TOP"),
    ]))
    return t


def _lienholder_table(lienholders, styles) -> Table:
    """Full-width table listing each lienholder."""
    headers = ["#", "Lienholder / Lender", "Lien Type", "Loan Amount", "Recording Date", "Instrument #"]
    header_row = [Paragraph(h, styles["label"]) for h in headers]

    data_rows = []
    for i, lh in enumerate(lienholders, 1):
        amount = f"${lh.loan_amount:,.2f}" if lh.loan_amount else "—"
        data_rows.append([
            Paragraph(str(i), styles["body"]),
            Paragraph(lh.lender or lh.lienholder_name or "—", styles["body"]),
            Paragraph(lh.lien_type or "—", styles["body"]),
            Paragraph(amount, styles["body"]),
            Paragraph(lh.recording_date or "—", styles["body"]),
            Paragraph(lh.instrument_number or "—", styles["body"]),
        ])

    t = Table(
        [header_row] + data_rows,
        colWidths=[0.3*inch, 1.8*inch, 1.4*inch, 1.1*inch, 1.2*inch, 1.0*inch],
    )
    t.setStyle(TableStyle([
        ("BACKGROUND",   (0, 0), (-1, 0), NAVY),
        ("TEXTCOLOR",    (0, 0), (-1, 0), colors.white),
        ("FONTNAME",     (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE",     (0, 0), (-1, 0), 9),
        ("ROWBACKGROUNDS",(0, 1), (-1, -1), [colors.white, LIGHT]),
        ("BOX",          (0, 0), (-1, -1), 0.5, colors.HexColor("#cccccc")),
        ("INNERGRID",    (0, 0), (-1, -1), 0.25, colors.HexColor("#dddddd")),
        ("LEFTPADDING",  (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING",   (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING",(0, 0), (-1, -1), 5),
        ("VALIGN",       (0, 0), (-1, -1), "TOP"),
    ]))
    return t


def generate_nfc(
    reference_id: str,
    matter_id: str,
    file_number: str,
    owner_name: str,
    property_address: str,
    county: str,
    lien_summary: LienSummary,
    search_from_date: str = "",
    search_to_date: str = "",
) -> str:
    """
    Generate the NFC PDF and return its absolute file path.

    Files are saved to settings.nfc_output_dir/<reference_id>.pdf.
    The directory is created if it does not exist.
    """
    out_dir = Path(settings.nfc_output_dir)
    if not out_dir.is_absolute():
        # Resolve relative paths from the Backend root (parent of app/)
        backend_root = Path(__file__).resolve().parent.parent.parent
        out_dir = backend_root / out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    pdf_path = out_dir / f"NFC_{reference_id}.pdf"
    today = date.today()
    cert_date = today.strftime("%B %d, %Y")
    cert_number = f"POA-{reference_id.upper()}"
    search_from = search_from_date or "Inception of Records"
    search_to   = search_to_date   or today.strftime("%B %d, %Y")

    doc = SimpleDocTemplate(
        str(pdf_path),
        pagesize=LETTER,
        leftMargin=0.85 * inch,
        rightMargin=0.85 * inch,
        topMargin=0.75 * inch,
        bottomMargin=0.75 * inch,
    )

    st = _styles()
    story = []

    # ── Header bar ────────────────────────────────────────────────────────────
    header_data = [[
        Paragraph("<font color='white'><b>POA TITLE</b></font>", ParagraphStyle(
            "HdrLeft", fontSize=14, textColor=colors.white, fontName="Helvetica-Bold",
        )),
        Paragraph(
            "<font color='white'>Automated Lien Search Platform</font>",
            ParagraphStyle("HdrRight", fontSize=9, textColor=colors.white, alignment=2),
        ),
    ]]
    hdr = Table(header_data, colWidths=[3.5 * inch, 3.5 * inch])
    hdr.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), NAVY),
        ("LEFTPADDING",  (0, 0), (-1, -1), 12),
        ("RIGHTPADDING", (0, 0), (-1, -1), 12),
        ("TOPPADDING",   (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING",(0, 0), (-1, -1), 10),
        ("VALIGN",       (0, 0), (-1, -1), "MIDDLE"),
    ]))
    story.append(hdr)
    story.append(Spacer(1, 0.2 * inch))

    # ── Title ─────────────────────────────────────────────────────────────────
    story.append(Paragraph("NOTHING FURTHER CERTIFICATE", st["title"]))
    story.append(Paragraph("Texas Real Estate Lien Search Report", st["subtitle"]))
    story.append(HRFlowable(width="100%", thickness=1.5, color=NAVY))
    story.append(Spacer(1, 0.1 * inch))

    # ── Certificate metadata row ───────────────────────────────────────────────
    meta_data = [[
        Paragraph(f"Certificate No: <b>{cert_number}</b>", st["body"]),
        Paragraph(f"Date Issued: <b>{cert_date}</b>", ParagraphStyle(
            "MetaRight", parent=st["body"], alignment=2,
        )),
    ]]
    meta = Table(meta_data, colWidths=[3.5 * inch, 3.5 * inch])
    meta.setStyle(TableStyle([
        ("LEFTPADDING",  (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING",   (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING",(0, 0), (-1, -1), 0),
    ]))
    story.append(meta)
    story.append(Spacer(1, 0.15 * inch))

    # ── Property details ───────────────────────────────────────────────────────
    story.append(Paragraph("PROPERTY INFORMATION", st["section"]))
    story.append(_info_table([
        ("Matter ID",         matter_id),
        ("File Number",       file_number),
        ("Owner / Grantor",   owner_name),
        ("Property Address",  property_address),
        ("County",            f"{county} County, Texas"),
        ("Search Period",     f"{search_from}  through  {search_to}"),
    ], st))

    # ── Findings ───────────────────────────────────────────────────────────────
    story.append(Paragraph("SEARCH FINDINGS", st["section"]))

    if lien_summary.all_lienholders:
        qualifying_count = len(lien_summary.qualifying_lienholders)
        total_count = len(lien_summary.all_lienholders)

        finding_text = (
            f"The search of the public real property records of <b>{county} County, Texas</b> "
            f"has identified <b>{total_count} lien instrument(s)</b> affecting the above-described "
            f"property, of which <b>{qualifying_count}</b> are qualifying lien(s) requiring action."
        )
        story.append(Paragraph(finding_text, st["cert"]))
        story.append(Spacer(1, 0.1 * inch))
        story.append(_lienholder_table(lien_summary.all_lienholders, st))
    else:
        story.append(Paragraph(
            f"The search of the public real property records of <b>{county} County, Texas</b> "
            f"<b>REVEALED NO QUALIFYING LIENS</b> or encumbrances affecting the above-described "
            f"property during the search period.",
            st["cert"],
        ))

    # ── Certification paragraph ────────────────────────────────────────────────
    story.append(Spacer(1, 0.2 * inch))
    story.append(HRFlowable(width="100%", thickness=0.5, color=GREY))
    story.append(Paragraph("CERTIFICATION", st["section"]))
    story.append(Paragraph(
        "This Nothing Further Certificate is issued based upon a search of the publicly "
        "available real property records of the county named above. This certificate reflects "
        "the records as of the date of this report and is subject to instruments that may have "
        "been filed but not yet indexed at the time of the search. This certificate does not "
        "constitute a title opinion, title insurance commitment, or guarantee of title and "
        "should not be relied upon as such. POA Title makes no representation regarding "
        "the accuracy or completeness of the underlying public records.",
        st["cert"],
    ))

    # ── Signature area ─────────────────────────────────────────────────────────
    story.append(Spacer(1, 0.3 * inch))
    sig_data = [[
        Paragraph(
            "_________________________________<br/>"
            "<b>POA Title</b><br/>"
            "<font color='grey'>Authorized Representative</font>",
            ParagraphStyle("SigLeft", parent=st["body"], fontSize=9, leading=14),
        ),
        Paragraph(
            "_________________________________<br/>"
            f"<b>Date: {cert_date}</b><br/>"
            "<font color='grey'>Date of Certificate</font>",
            ParagraphStyle("SigRight", parent=st["body"], fontSize=9, leading=14, alignment=2),
        ),
    ]]
    sig = Table(sig_data, colWidths=[3.5 * inch, 3.5 * inch])
    sig.setStyle(TableStyle([
        ("LEFTPADDING",  (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING",   (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING",(0, 0), (-1, -1), 0),
        ("VALIGN",       (0, 0), (-1, -1), "TOP"),
    ]))
    story.append(sig)

    # ── Footer ─────────────────────────────────────────────────────────────────
    story.append(Spacer(1, 0.25 * inch))
    story.append(HRFlowable(width="100%", thickness=0.5, color=GREY))
    story.append(Spacer(1, 0.05 * inch))
    story.append(Paragraph(
        f"Generated by POA Title Automated Lien Search Platform  ·  "
        f"Reference: {reference_id}  ·  {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}",
        st["small"],
    ))

    doc.build(story)

    logger.info(f"[NFC] PDF generated | ref={reference_id} | path={pdf_path}")
    return str(pdf_path)
