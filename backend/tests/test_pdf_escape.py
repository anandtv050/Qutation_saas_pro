"""PDF text escaping: "&" must print once, whether the saved text is raw or already escaped.

Run from backend/:  venv/Scripts/python.exe -m pytest tests/test_pdf_escape.py
"""
from reportlab.platypus import Paragraph
from reportlab.lib.styles import getSampleStyleSheet

from app.api.pdf.service import fnEsc

stStyle = getSampleStyleSheet()["Normal"]


def fnPrinted(strStored: str) -> str:
    """What the PDF shows for a stored value: ReportLab's own parse of the escaped markup."""
    return Paragraph(fnEsc(strStored), stStyle).getPlainText()


def test_raw_ampersand_prints_once():
    assert fnPrinted("Camera & Mount") == "Camera & Mount"


def test_already_escaped_ampersand_prints_once():
    assert fnPrinted("Camera &amp; Mount") == "Camera & Mount"


def test_angle_brackets_round_trip():
    assert fnPrinted("Cable <5m> &lt;x&gt;") == "Cable <5m> <x>"


def test_none_and_numbers():
    assert fnPrinted(None) == ""
    assert fnPrinted(1500) == "1500"


if __name__ == "__main__":
    test_raw_ampersand_prints_once()
    test_already_escaped_ampersand_prints_once()
    test_angle_brackets_round_trip()
    test_none_and_numbers()
    print("4 escaping checks passed")
