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
    source_of_title: dict | None = None,
    tax_info: dict | None = None,
    ucc_search_result: str = "",
) -> str:
    """
    source_of_title keys: grantor, grantee, recording_number, dated, filed
    tax_info keys: tax_account_number, paid_through_year, past_due_balance,
                   lot_size, exemptions, within_city_limits,
                   appraised_land, appraised_improvements, appraised_total
    """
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
        ("Matter ID",         file_number),
        ("Firm File Number",  matter_id),
        ("Owner / Grantor",   owner_name),
        ("Property Address",  property_address),
        ("County",            f"{county} County, Texas"),
        ("Search Period",     f"{search_from}  through  {search_to}"),
    ], st))

    # ── Purported owner / source of title ──────────────────────────────────────
    if source_of_title:
        story.append(Paragraph("PURPORTED OWNER / SOURCE OF TITLE", st["section"]))
        story.append(_info_table([
            ("Purported Owner",  owner_name),
            ("Instrument",       source_of_title.get("instrument", "Warranty Deed")),
            ("Grantor",          source_of_title.get("grantor")),
            ("Grantee",          source_of_title.get("grantee")),
            ("Recording No.",    source_of_title.get("recording_number")),
            ("Dated",            source_of_title.get("dated")),
            ("Filed",            source_of_title.get("filed")),
        ], st))

    # ── Tax information ──────────────────────────────────────────────────────
    if tax_info:
        story.append(Paragraph("TAX INFORMATION", st["section"]))
        past_due = tax_info.get("past_due_balance")
        past_due_str = f"${past_due:,.2f}" if isinstance(past_due, (int, float)) else (past_due or "Current — not delinquent")
        land  = tax_info.get("appraised_land")
        impr  = tax_info.get("appraised_improvements")
        total = tax_info.get("appraised_total")
        appraised_str = (
            f"Land: ${land:,.2f}  /  Improvements: ${impr:,.2f}  /  Total: ${total:,.2f}"
            if all(isinstance(v, (int, float)) for v in (land, impr, total))
            else "—"
        )
        story.append(_info_table([
            ("Tax Account Number",   tax_info.get("tax_account_number")),
            ("Taxes Paid Through",   str(tax_info.get("paid_through_year", "—"))),
            ("Taxes Past Due",       past_due_str),
            ("Lot Size",             tax_info.get("lot_size", "n/a")),
            ("Exemptions",           tax_info.get("exemptions", "None")),
            ("Within City Limits",   tax_info.get("within_city_limits", "—")),
            ("County Appraised Value", appraised_str),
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

    # ── Reporters' remarks ──────────────────────────────────────────────────────
    story.append(Spacer(1, 0.2 * inch))
    story.append(HRFlowable(width="100%", thickness=0.5, color=GREY))
    story.append(Paragraph("REPORTERS' REMARKS", st["section"]))
    story.append(Paragraph(
        f"A search for any UCC filings of record for the subject property reveals the "
        f"following: <b>{ucc_search_result or 'none'}</b>.",
        st["cert"],
    ))
    story.append(Paragraph(
        "The above Property Report is a correct showing of the most recent deed transactions, "
        "purported owners, and valid, attachable lienholders (if any) of the above-cited "
        "property according to a partial name search of the deed records of the county cited "
        "herein above; this search is a search of those real property records for "
        "“constructive notice” purposes only; for purposes of this search, liens that show "
        "to have been “renewed and extended” by subsequent transactions are considered "
        "released, without the necessity of a release being filed, as the lien is being "
        "replaced by the subsequent transaction; no liability is assumed for any renewal and "
        "extension instrument that is incorrect; this search is not a search of any records "
        "that would be considered “actual notice”; no warranties are made or implied as to "
        "chain of title or validity of chain of title; this Property Report is not an abstract "
        "of title, nor is this report insured under the regulations of the State Board of "
        "Insurance, nor has any title examination or opinion been conducted and no warranty is "
        "made or implied; the name search is based on the information provided; no liability "
        "is assumed for any names which were not provided by the beneficiary of this report or "
        "which do not appear as a matter of course in the chain of title; this report is "
        "provided in reference to the property description only, no warranties or guarantees "
        "are made as to the accuracy of the street address; except as cited herein above, there "
        "are no other Federal or State Tax Liens or Abstracts of Judgments filed of record; "
        "unless otherwise cited, no search of the ad valorem taxes has been conducted and no "
        "financial responsibility is assumed for tax-related information; taxes are current "
        "and are not delinquent until January of the following year, taxes may be due however "
        "are considered current until they become delinquent; this report does not inure to "
        "the benefit of any third parties and is for the exclusive use of the beneficiary cited "
        "herein above; the information provided regarding lot size or parcel size is retrieved "
        "from public records and no liability is assumed for the accuracy thereof; unless "
        "cited otherwise, no bankruptcy records have been searched.",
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
