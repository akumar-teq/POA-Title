"""Unit tests for the NFC PDF generator — no DB or API required."""
import os
from app.services.lien_detector import LienSummary
from app.services.nfc_generator import generate_nfc
from app.models.lienholder import LienHolder


def _make_summary(qualifying: bool) -> LienSummary:
    if not qualifying:
        return LienSummary(
            has_qualifying_lien=False,
            primary_lien_type="Unknown",
        )
    lh = LienHolder()
    lh.lender = "Test Bank NA"
    lh.lienholder_name = "Test Bank NA"
    lh.lien_type = "Cash Advanced/HELOC"
    lh.loan_amount = 250000.0
    lh.recording_date = "2023-06-15"
    lh.instrument_number = "2023-00012345"
    lh.send_letter = True
    lh.primary = True
    lh.vestee = True
    return LienSummary(
        has_qualifying_lien=True,
        primary_lien_type="Cash Advanced/HELOC",
        qualifying_lienholders=[lh],
        all_lienholders=[lh],
    )


def test_nfc_no_liens_creates_pdf():
    path = generate_nfc(
        reference_id="UNIT-TEST-001",
        matter_id="M-001",
        file_number="F-001",
        owner_name="Test Owner",
        property_address="100 Test St, Austin TX 78701",
        county="Travis",
        lien_summary=_make_summary(False),
    )
    assert os.path.exists(path)
    assert os.path.getsize(path) > 1000
    assert path.endswith(".pdf")
    os.unlink(path)  # cleanup


def test_nfc_with_lienholders_creates_pdf():
    path = generate_nfc(
        reference_id="UNIT-TEST-002",
        matter_id="M-002",
        file_number="F-002",
        owner_name="John & Jane Doe",
        property_address="200 Oak Ave, Houston TX 77001",
        county="Harris",
        lien_summary=_make_summary(True),
    )
    assert os.path.exists(path)
    assert os.path.getsize(path) > 1000
    os.unlink(path)  # cleanup


def test_nfc_filename_contains_reference_id():
    path = generate_nfc(
        reference_id="REF-UNIQUE-XYZ",
        matter_id="M-003",
        file_number="F-003",
        owner_name="Test",
        property_address="300 Main St",
        county="Bexar",
        lien_summary=_make_summary(False),
    )
    assert "REF-UNIQUE-XYZ" in path
    os.unlink(path)
