"""Colour helpers for the wizard and the PDF: validation, WCAG contrast, readable text colours.

Saved colours are never rewritten here. These functions only decide how text is drawn on top of a colour.
"""
import re

HEX_PATTERN = re.compile(r"#[0-9a-fA-F]{6}")
WHITE = "#ffffff"
INK = "#111111"
MIN_CONTRAST = 3.0  # WCAG large/bold text: one rule everywhere. Text on a fill stays white, and coloured
#                     headings on white keep their colour, unless the contrast is below this.


def fnNormaliseHex(value) -> str | None:
    """'#AaBbCc' -> '#aabbcc'. Anything that is not #RRGGBB returns None."""
    if not isinstance(value, str):
        return None
    strValue = value.strip()
    if not HEX_PATTERN.fullmatch(strValue):
        return None
    return strValue.lower()


def _fnRgb(strHex: str) -> tuple[float, float, float]:
    return tuple(int(strHex[i:i + 2], 16) / 255 for i in (1, 3, 5))


def fnRelativeLuminance(strHex: str) -> float:
    """WCAG 2.x relative luminance, 0 (black) to 1 (white)."""
    def fnChannel(c: float) -> float:
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (fnChannel(c) for c in _fnRgb(strHex))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def fnContrast(strA: str, strB: str) -> float:
    lumA, lumB = fnRelativeLuminance(strA), fnRelativeLuminance(strB)
    hi, lo = max(lumA, lumB), min(lumA, lumB)
    return (hi + 0.05) / (lo + 0.05)


def fnTextOnFill(strFill: str) -> str:
    """Text drawn ON a coloured fill (table header, footer band): white, or dark ink if white is too faint (under 3:1)."""
    return WHITE if fnContrast(WHITE, strFill) >= MIN_CONTRAST else INK


def fnInkOnWhite(strHex: str) -> str:
    """A colour used as TEXT on white. Returns the colour itself when it is readable (every preset is),
    otherwise the same hue darkened in 5% steps until it reaches 3:1 on white."""
    strBase = fnNormaliseHex(strHex)
    if strBase is None:
        return INK
    if fnContrast(strBase, WHITE) >= MIN_CONTRAST:
        return strBase
    r, g, b = (round(c * 255) for c in _fnRgb(strBase))
    for intStep in range(1, 21):
        fFactor = 1 - intStep * 0.05
        strCandidate = "#{:02x}{:02x}{:02x}".format(round(r * fFactor), round(g * fFactor), round(b * fFactor))
        if fnContrast(strCandidate, WHITE) >= MIN_CONTRAST:
            return strCandidate
    return INK


def fnAccentFor(strPrimary: str) -> str:
    """Accent for a new save when the user did not pick one: the primary, readable as text on white."""
    return fnInkOnWhite(strPrimary)
