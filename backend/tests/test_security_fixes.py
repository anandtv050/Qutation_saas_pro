"""Security fixes in app/core: mailer headers, remote image fetch, QR length, health check message.

No network and no database: everything external is replaced. Run from backend/:
  venv/Scripts/python.exe -m pytest tests/test_security_fixes.py
"""
import asyncio

import httpx
import pytest

from app.core import mailer, qr, storage
from app.core.database import ClsDatabasepool

SUPA = "https://abcd.supabase.co"


# ---------- mailer ----------

def test_header_value_strips_line_breaks_and_caps_length():
    assert mailer.fnHeaderValue("New trial: Acme\r\nBcc: victim@example.com") == "New trial: Acme Bcc: victim@example.com"
    assert "\n" not in mailer.fnHeaderValue("a\nb") and "\r" not in mailer.fnHeaderValue("a\rb")
    assert len(mailer.fnHeaderValue("x" * 500)) == 200


@pytest.mark.parametrize("strBad", ["", None, "no-at-sign", "a@b", "a b@c.com", "a@b.com\r\nBcc: x@y.com",
                                    "a@b.com, c@d.com", "a@@b.com", "x" * 250 + "@b.com"])
def test_bad_recipient_is_refused(strBad):
    assert mailer.fnCleanAddress(strBad) is None
    assert mailer.fnBuildMessage(strBad, "s", "t", None, "from@example.com") is None


def test_message_is_built_with_safe_headers():
    objMsg = mailer.fnBuildMessage(" owner@example.com ", "Hello\r\nX-Evil: 1", "body", "<p>body</p>", "from@example.com")
    assert objMsg["To"] == "owner@example.com"
    assert objMsg["Subject"] == "Hello X-Evil: 1"
    assert objMsg["X-Evil"] is None
    lstHeaderLines = objMsg.as_string().split("\n\n", 1)[0].splitlines()
    assert not any(s.lower().startswith("x-evil") for s in lstHeaderLines)


def test_smtp_uses_verified_tls_and_a_timeout(monkeypatch):
    seen = {}

    class FakeSmtp:
        def __init__(self, host, port, timeout=None):
            seen["timeout"] = timeout

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def starttls(self, context=None):
            seen["context"] = context

        def login(self, u, p):
            pass

        def send_message(self, m):
            seen["sent"] = m

    monkeypatch.setenv("EMAIL_USER", "from@example.com")
    monkeypatch.setenv("EMAIL_PASSWORD", "app-password")
    monkeypatch.setattr(mailer.smtplib, "SMTP", FakeSmtp)
    mailer._fnSendNow("owner@example.com", "Hi", "t", None)
    assert seen["timeout"] == mailer.SMTP_TIMEOUT
    assert seen["context"] is not None and seen["context"].check_hostname and seen["context"].verify_mode.name == "CERT_REQUIRED"
    assert seen["sent"]["To"] == "owner@example.com"

    seen.clear()
    mailer._fnSendNow("bad\r\nBcc: x@y.com", "Hi", "t", None)  # refused before connecting
    assert seen == {}


def test_send_failure_never_raises_and_never_logs_the_password(monkeypatch):
    lstLogged = []
    monkeypatch.setenv("EMAIL_USER", "from@example.com")
    monkeypatch.setenv("EMAIL_PASSWORD", "app-password")
    monkeypatch.setattr(mailer.smtplib, "SMTP", lambda *a, **k: (_ for _ in ()).throw(OSError("down")))
    monkeypatch.setattr(mailer.logger, "warning", lambda s: lstLogged.append(s))
    mailer._fnSendSafe("owner@example.com", "Hi", "t", None)
    assert lstLogged and "app-password" not in lstLogged[0]


# ---------- storage: remote images for the PDF ----------

@pytest.fixture
def supabase(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", SUPA)
    monkeypatch.setenv("SUPABASE_SERVICE_KEY", "service-key")


@pytest.mark.parametrize("strUrl", [
    "http://abcd.supabase.co/storage/v1/object/public/logos/1/a.png",   # not https
    "https://evil.example.com/a.png",
    "https://abcd.supabase.co.evil.com/a.png",
    "https://169.254.169.254/latest/meta-data",
    "https://localhost:5432/",
    "https://abcd.supabase.co:8443/a.png",
    "file:///etc/passwd",
    "not a url",
])
def test_only_the_storage_host_is_fetched(supabase, monkeypatch, strUrl):
    monkeypatch.setattr(storage.httpx, "stream", lambda *a, **k: pytest.fail("must not fetch " + strUrl))
    assert storage.fnIsAllowedImageUrl(strUrl) is False
    assert storage.fnFetchRemoteImage(strUrl) is None


def test_nothing_is_fetched_when_storage_is_not_configured(monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    assert storage.fnIsAllowedImageUrl(SUPA + "/a.png") is False


def _fnFakeStream(intStatus, strType, bytBody, seen):
    class Resp:
        status_code = intStatus
        headers = {"content-type": strType}

        def iter_bytes(self):
            for i in range(0, len(bytBody), 65536):
                yield bytBody[i:i + 65536]

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def stream(method, url, **k):
        seen.update(k)
        return Resp()
    return stream


def test_good_image_is_returned_without_following_redirects(supabase, monkeypatch):
    seen = {}
    monkeypatch.setattr(storage.httpx, "stream", _fnFakeStream(200, "image/png", b"\x89PNG data", seen))
    assert storage.fnFetchRemoteImage(SUPA + "/storage/v1/object/public/logos/1/a.png") == b"\x89PNG data"
    assert seen["follow_redirects"] is False and seen["timeout"] == 8


@pytest.mark.parametrize("intStatus,strType,intSize", [
    (302, "image/png", 10),                                  # redirect is not followed
    (404, "image/png", 10),
    (200, "text/html", 10),                                  # not an image
    (200, "image/png", storage.MAX_REMOTE_IMAGE_BYTES + 1),  # too large
])
def test_bad_responses_give_no_image(supabase, monkeypatch, intStatus, strType, intSize):
    monkeypatch.setattr(storage.httpx, "stream", _fnFakeStream(intStatus, strType, b"x" * intSize, {}))
    assert storage.fnFetchRemoteImage(SUPA + "/a.png") is None


def test_network_error_gives_no_image(supabase, monkeypatch):
    def boom(*a, **k):
        raise httpx.ConnectError("down")
    monkeypatch.setattr(storage.httpx, "stream", boom)
    assert storage.fnFetchRemoteImage(SUPA + "/a.png") is None


# ---------- qr ----------

def test_qr_normal_link_long_link_and_failure(monkeypatch):
    assert qr.fnQrPng("upi://pay?pa=shop@okaxis&pn=Shop").startswith(b"\x89PNG")
    assert qr.fnQrPng("   ") is None
    assert qr.fnQrPng("x" * (qr.MAX_QR_LINK + 1)) is None
    monkeypatch.setattr(qr.qrcode, "make", lambda s: (_ for _ in ()).throw(ValueError("data too long")))
    assert qr.fnQrPng("upi://pay?pa=a@b") is None


# ---------- database health check ----------

def test_health_check_does_not_leak_the_error(monkeypatch):
    class Pool:
        def acquire(self):
            raise OSError("connection to db.internal:5432 failed for user quotely_admin")

    monkeypatch.setattr(ClsDatabasepool, "_shared_pool", Pool())
    dct = asyncio.run(ClsDatabasepool().fnHealthCheck())
    assert dct == {"status": "unhealthy", "error": "database unreachable"}


# ---------- CC on owner alerts ----------

def test_owner_alert_copies_the_two_hardcoded_addresses(monkeypatch):
    from app.core import notify
    assert notify.OWNER_CC == ("anandtv050@gmail.com", "support@co-mate.tech")
    seen = {}
    monkeypatch.setattr(notify, "fnSendInBackground", lambda *a, **k: seen.update(args=a, kwargs=k))
    asyncio.run(notify.fnNotifyOwner("New trial", "Subject"))
    assert seen["args"][0] == notify.OWNER_EMAIL and seen["kwargs"]["lstCc"] == notify.OWNER_CC


def test_cc_is_in_the_header_and_cleaned():
    objMsg = mailer.fnBuildMessage("owner@example.com", "s", "t", None, "from@example.com",
                                   ["a@example.com", "A@example.com", "owner@example.com", "bad\r\nBcc: x@y.com", "b@example.com"])
    assert objMsg["Cc"] == "a@example.com, b@example.com"     # no duplicate, not the To address, bad one dropped
    assert objMsg["Bcc"] is None
    assert mailer.fnBuildMessage("owner@example.com", "s", "t", None, "from@example.com")["Cc"] is None  # others: no CC


def test_cc_recipients_are_delivered_to(monkeypatch):
    seen = {}

    class FakeSmtp:
        def __init__(self, *a, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def starttls(self, context=None): pass
        def login(self, u, p): pass
        def send_message(self, m): seen["msg"] = m

    monkeypatch.setenv("EMAIL_USER", "from@example.com")
    monkeypatch.setenv("EMAIL_PASSWORD", "app-password")
    monkeypatch.setattr(mailer.smtplib, "SMTP", FakeSmtp)
    mailer._fnSendNow("owner@example.com", "Hi", "t", None, ["c1@example.com", "c2@example.com"])
    assert seen["msg"]["Cc"] == "c1@example.com, c2@example.com"
