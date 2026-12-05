"""Email sending through Gmail SMTP (App Password).

Env vars: EMAIL_HOST (default smtp.gmail.com), EMAIL_PORT (default 587), EMAIL_USER, EMAIL_PASSWORD.
If EMAIL_USER or EMAIL_PASSWORD is missing, nothing is sent and nothing fails.
Sending runs in a worker thread in the background. A failure is logged and never raised, so it can
never break the request that triggered it.
"""
import asyncio
import os
import re
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr

from app.core.logger import getLogger

logger = getLogger()

_lstPending: set = set()
SMTP_TIMEOUT = 15  # seconds, for connect and every SMTP command
_ADDRESS_RE = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


def fnHeaderValue(strValue, intMax: int = 200) -> str:
    """A safe one-line header value: user text (a business name in a subject) cannot add header lines."""
    return " ".join(str(strValue or "").replace("\r", " ").replace("\n", " ").split())[:intMax]


def fnCleanAddress(strAddress) -> str | None:
    """One plain address, or None. Anything with line breaks, spaces or several @ is refused."""
    strAddress = str(strAddress or "").strip()
    if len(strAddress) > 254 or not _ADDRESS_RE.fullmatch(strAddress):
        return None
    return strAddress


def fnCleanCc(lstCc, strTo: str) -> list[str]:
    """CC addresses that are plain single addresses, without duplicates and without the main recipient."""
    lstOut, setSeen = [], {str(strTo or "").strip().lower()}
    for strAddress in lstCc or ():
        strClean = fnCleanAddress(strAddress)
        if strClean and strClean.lower() not in setSeen:
            setSeen.add(strClean.lower())
            lstOut.append(strClean)
    return lstOut


def fnBuildMessage(strTo: str, strSubject: str, strText: str, strHtml: str | None, strFrom: str, lstCc=None) -> EmailMessage | None:
    """The email to send, or None when the recipient is not a usable address."""
    strCleanTo = fnCleanAddress(strTo)
    if strCleanTo is None:
        return None
    objMsg = EmailMessage()
    objMsg["Subject"] = fnHeaderValue(strSubject)
    objMsg["From"] = formataddr(("Quotely", strFrom))
    objMsg["To"] = strCleanTo
    lstCleanCc = fnCleanCc(lstCc, strCleanTo)
    if lstCleanCc:
        objMsg["Cc"] = ", ".join(lstCleanCc)  # send_message() delivers to To and Cc
    objMsg.set_content(strText or "")
    if strHtml:
        objMsg.add_alternative(strHtml, subtype="html")
    return objMsg


def _fnSendNow(strTo: str, strSubject: str, strText: str, strHtml: str | None, lstCc=None) -> None:
    strHost = (os.getenv("EMAIL_HOST") or "smtp.gmail.com").strip()
    intPort = int(os.getenv("EMAIL_PORT") or 587)
    strUser = (os.getenv("EMAIL_USER") or "").strip()
    strPassword = (os.getenv("EMAIL_PASSWORD") or "").strip()
    if not strUser or not strPassword:
        return  # not configured: skip silently

    objMsg = fnBuildMessage(strTo, strSubject, strText, strHtml, strUser, lstCc)
    if objMsg is None:
        logger.warning("Email not sent: the recipient address is not valid.")
        return

    with smtplib.SMTP(strHost, intPort, timeout=SMTP_TIMEOUT) as objServer:
        # Verify the server's certificate and host name (a bare starttls() does not).
        objServer.starttls(context=ssl.create_default_context())
        objServer.login(strUser, strPassword)
        objServer.send_message(objMsg)


def _fnSendSafe(strTo: str, strSubject: str, strText: str, strHtml: str | None, lstCc=None) -> None:
    try:
        _fnSendNow(strTo, strSubject, strText, strHtml, lstCc)
    except Exception as e:  # logged, never raised; the password is never part of the message
        logger.warning(f"Email ('{fnHeaderValue(strSubject, 80)}') failed: {type(e).__name__}: {e}")


def fnSendInBackground(strTo: str, strSubject: str, strText: str, strHtml: str | None = None, lstCc=None) -> None:
    """Start sending without waiting. Call from async code; returns at once."""
    try:
        objTask = asyncio.get_running_loop().create_task(
            asyncio.to_thread(_fnSendSafe, strTo, strSubject, strText, strHtml, lstCc)
        )
    except RuntimeError:  # no running loop (should not happen inside the API)
        _fnSendSafe(strTo, strSubject, strText, strHtml, lstCc)
        return
    _lstPending.add(objTask)
    objTask.add_done_callback(_lstPending.discard)
