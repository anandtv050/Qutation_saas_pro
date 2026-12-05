"""Quotation footer helpers: the UPI ID under the QR, and the valid-till fallback.

Run from backend/:  PYTHONPATH=. venv/Scripts/python.exe tests/test_quote_footer.py
"""
from datetime import date

from app.api.pdf.service import fnUpiPayeeId, fnValidTillDisplay


def test_payee_id():
    assert fnUpiPayeeId("upi://pay?pa=sukoor@okaxis&pn=X") == "sukoor@okaxis"
    assert fnUpiPayeeId(None) == ""


def test_valid_till_saved_date_wins():
    assert fnValidTillDisplay(date(2027, 1, 3), date(2026, 12, 4)) == "03-01-2027"


def test_valid_till_is_quote_date_plus_ten_days():
    assert fnValidTillDisplay(None, date(2026, 12, 4)) == "14-12-2026"
    assert fnValidTillDisplay(None, "2026-12-22") == "01-01-2027"


def test_valid_till_empty_without_a_date():
    assert fnValidTillDisplay(None, None) == ""


if __name__ == "__main__":
    for fn in [test_payee_id, test_valid_till_saved_date_wins,
               test_valid_till_is_quote_date_plus_ten_days, test_valid_till_empty_without_a_date]:
        fn()
    print("4 footer checks passed")
