"""Owner alerts (new signups and similar), sent by email to the support inbox.

Uses the same EMAIL_* settings as core/mailer.py. With those unset, nothing is sent. This never raises
and never waits for the send, so an alert failure cannot break the request that caused it.
"""
from app.core.mailer import fnSendInBackground

OWNER_EMAIL = "supportquotely@gmail.com"
# Also copied on every owner alert (hardcoded on purpose).
OWNER_CC = ("anandtv050@gmail.com", "support@co-mate.tech")


async def fnNotifyOwner(strText: str, strSubject: str = "Quotely Pro alert") -> None:
    try:
        fnSendInBackground(OWNER_EMAIL, strSubject, strText, lstCc=OWNER_CC)
    except Exception:
        pass  # an alert must never break the caller
