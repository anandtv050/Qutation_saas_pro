"""Colour rules: any #RRGGBB is accepted, text on a fill and coloured headings are readable (one 3:1 rule), presets render as before.

Run from backend/:  venv/Scripts/python.exe -m pytest tests/test_colours.py
"""
import pytest
from pydantic import ValidationError

from app.core.colours import (
    INK, WHITE, fnAccentFor, fnContrast, fnInkOnWhite, fnNormaliseHex, fnTextOnFill,
)
from app.api.onboarding.schema import MdlLookRequest

# The six presets the wizard suggests. Their saved look must not change.
PRESETS = ["#1f2a67", "#111111", "#0b4f8a", "#0f766e", "#7c2d12", "#9d174d"]


def test_yellow_fill_gets_dark_text():
    assert fnTextOnFill("#ffff00") == INK
    assert fnContrast(WHITE, "#ffff00") < 3.0


def test_navy_fill_gets_white_text():
    assert fnTextOnFill("#1f2a67") == WHITE
    assert fnContrast(WHITE, "#1f2a67") >= 4.5


def test_yellow_as_text_on_white_is_darkened_to_readable():
    strInk = fnInkOnWhite("#ffff00")
    assert strInk != "#ffff00"
    assert fnContrast(strInk, WHITE) >= 3.0


@pytest.mark.parametrize("strPreset", PRESETS)
def test_presets_keep_their_look(strPreset):
    # Existing users' saved presets: white text stays white, and the colour is used as is for text.
    assert fnTextOnFill(strPreset) == WHITE
    assert fnInkOnWhite(strPreset) == strPreset


def test_accent_for_a_new_save_is_readable_text_colour():
    assert fnAccentFor("#1f2a67") == "#1f2a67"
    assert fnContrast(fnAccentFor("#ffff00"), WHITE) >= 3.0


@pytest.mark.parametrize("strValue, strExpected", [
    ("#AaBbCc", "#aabbcc"),
    ("  #1F2A67 ", "#1f2a67"),
    ("#abc", None),
    ("red", None),
    ("#gggggg", None),
    ("#1f2a6700", None),
    (None, None),
])
def test_hex_format(strValue, strExpected):
    assert fnNormaliseHex(strValue) == strExpected


def test_look_request_accepts_any_colour_and_lowercases():
    assert MdlLookRequest(primaryColor="#FFFF00").primaryColor == "#ffff00"


def test_look_request_rejects_bad_format():
    with pytest.raises(ValidationError):
        MdlLookRequest(primaryColor="yellow")


def test_pdf_generator_uses_dark_text_on_yellow_header():
    from reportlab.lib import colors
    from app.api.pdf.service import ClsPdfGenerator
    gen = ClsPdfGenerator(None, 1)
    gen._fnSetBrand("#ffff00", "#ffff00")
    assert gen.TEXT_ON_BRAND == colors.HexColor(INK)      # header / band text
    assert gen.TABLE_HEADER == colors.HexColor("#ffff00")  # the fill itself is unchanged


def test_pdf_generator_uses_white_text_on_navy_header():
    from reportlab.lib import colors
    from app.api.pdf.service import ClsPdfGenerator
    gen = ClsPdfGenerator(None, 1)
    gen._fnSetBrand("#1f2a67", "#0ea5a4")
    assert gen.TEXT_ON_BRAND == colors.HexColor(WHITE)
    assert gen.BRAND_DARK == colors.HexColor("#1f2a67")
    assert gen.BRAND_ACCENT == colors.HexColor("#0ea5a4")  # saved accent is used as saved


def test_text_on_a_fill_stays_white_unless_white_is_under_3_to_1():
    # User 7's real saved colour: white contrast is 3.57, so it keeps white text (it was 4.5:1 before).
    assert fnContrast(WHITE, "#ff3839") > 3.0 and fnTextOnFill("#ff3839") == WHITE
    # Light colours still get dark text.
    assert fnContrast(WHITE, "#ffff00") < 3.0 and fnTextOnFill("#ffff00") != WHITE
    assert fnTextOnFill("#8df312") != WHITE
    # Presets and dark colours keep white.
    for strHex in ("#1f2a67", "#0f766e", "#e22400", "#a60891", "#171717"):
        assert fnTextOnFill(strHex) == WHITE


def test_user_7_saved_colour_is_unchanged_everywhere():
    # #ff3839 (white contrast 3.57): white text on the fill AND the heading colour is the saved colour itself, as in base.
    assert fnTextOnFill("#ff3839") == WHITE
    assert fnInkOnWhite("#ff3839") == "#ff3839"
    assert fnAccentFor("#ff3839") == "#ff3839"
    # Just under 3:1 is the first that changes.
    assert fnTextOnFill("#ffff00") == INK and fnInkOnWhite("#ffff00") != "#ffff00"
