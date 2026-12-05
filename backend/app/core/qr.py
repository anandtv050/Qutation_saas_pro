"""UPI / payment QR codes, generated in memory.

Nothing is written to disk. The PDF builds the QR from the saved link at render time, so it works on
hosts with an ephemeral disk (Render) and needs no stored file.
"""
import io

import qrcode

from app.core.logger import getLogger

logger = getLogger()
MAX_QR_LINK = 1000  # a UPI link is far shorter; a longer one would give an unscannable QR


def fnQrPng(strLink: str) -> bytes | None:
    """PNG bytes of a QR code for `strLink`, or None if the link is blank, too long or cannot be drawn."""
    strLink = (strLink or "").strip()
    if not strLink:
        return None
    if len(strLink) > MAX_QR_LINK:
        logger.warning(f"QR not drawn: the link is longer than {MAX_QR_LINK} characters.")
        return None
    try:
        objBuf = io.BytesIO()
        qrcode.make(strLink).save(objBuf, format="PNG")
        return objBuf.getvalue()
    except Exception as e:  # the PDF just leaves the QR out
        logger.warning(f"QR not drawn: {type(e).__name__}")
        return None
