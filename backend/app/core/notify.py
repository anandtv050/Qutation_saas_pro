"""Owner alerts (new signups and similar), sent by email to the support inbox.

Uses the same EMAIL_* settings as core/mailer.py. With those unset, nothing is sent. This never raises
and never waits for the send, so an alert failure cannot break the request that caused it.
"""
from app.core.mailer import fnSendInBackground

OWNER_EMAIL = "supportquotely@gmail.com"


async def fnNotifyOwner(strText: str, strSubject: str = "Quotely Pro alert") -> None:
    try:
        fnSendInBackground(OWNER_EMAIL, strSubject, strText)
    except Exception:
        pass  # an alert must never break the caller
