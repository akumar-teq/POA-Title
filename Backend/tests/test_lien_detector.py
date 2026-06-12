"""Unit tests for the lien detection engine — no DB required."""
from app.services.lien_detector import detect, LienSummary
from app.models.lienholder import LienHolder


def _make_lh(lien_type: str, loan_amount: float = 100000.0) -> LienHolder:
    lh = LienHolder()
    lh.id = "test-id"
    lh.lender = f"Bank ({lien_type})"
    lh.lienholder_name = lh.lender
    lh.lien_type = lien_type
    lh.loan_amount = loan_amount
    lh.send_letter = lien_type != "Purchase Money" and lien_type != "Unknown"
    lh.primary = lh.send_letter
    lh.vestee = lh.send_letter
    return lh


def test_no_lienholders():
    summary = detect([])
    assert summary.has_qualifying_lien is False
    assert summary.primary_lien_type == "Unknown"
    assert summary.qualifying_lienholders == []


def test_purchase_money_not_qualifying():
    summary = detect([_make_lh("Purchase Money")])
    assert summary.has_qualifying_lien is False
    assert summary.primary_lien_type == "Purchase Money"
    assert len(summary.qualifying_lienholders) == 0


def test_heloc_is_qualifying():
    summary = detect([_make_lh("Cash Advanced/HELOC")])
    assert summary.has_qualifying_lien is True
    assert summary.primary_lien_type == "Cash Advanced/HELOC"
    assert len(summary.qualifying_lienholders) == 1


def test_renewal_is_qualifying():
    summary = detect([_make_lh("Renewal and Extension")])
    assert summary.has_qualifying_lien is True


def test_owelty_is_qualifying():
    summary = detect([_make_lh("Owelty of Partition")])
    assert summary.has_qualifying_lien is True


def test_mixed_picks_highest_qualifying():
    lh1 = _make_lh("Cash Advanced/HELOC", 200000)
    lh2 = _make_lh("Purchase Money", 500000)
    summary = detect([lh1, lh2])
    assert summary.has_qualifying_lien is True
    assert summary.primary_lien_type == "Cash Advanced/HELOC"
    assert len(summary.qualifying_lienholders) == 1
    assert len(summary.all_lienholders) == 2


def test_qualifying_picks_largest_amount():
    lh1 = _make_lh("Cash Advanced/HELOC", 100000)
    lh2 = _make_lh("Renewal and Extension", 300000)
    summary = detect([lh1, lh2])
    assert summary.primary_lien_type == "Renewal and Extension"
