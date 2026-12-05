"""The wizard's bank details go to Footer Side Note (txt_footer_side_html), never to Extra Footer Info
(txt_footer_custom_html). Checked on the save path and on the live-preview path, with fakes (no DB).

Run from backend/:  PYTHONPATH=. venv/Scripts/python.exe tests/test_bank_field.py
"""
import asyncio

import app.api.onboarding.service as svc
from app.api.onboarding.schema import MdlDraftPreviewRequest, MdlPaymentRequest

BANK = "Bank: HDFC Bank\nA/c: 000111222"


class _FakeTx:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False


class _FakeConn:
    async def fetchval(self, *a, **k):
        return "Test Business"

    def transaction(self):
        return _FakeTx()


class _FakeAcquire:
    async def __aenter__(self):
        return _FakeConn()

    async def __aexit__(self, *a):
        return False


class _FakePool:
    def acquire(self):
        return _FakeAcquire()


def _saved_fields_for_payment():
    captured = []

    async def fakeUpsert(conn, intUserId, strModule, dctFields):
        captured.append(dict(dctFields))

    fnReal = svc.fnPrintFieldsUpsert
    svc.fnPrintFieldsUpsert = fakeUpsert
    try:
        s = svc.ClsOnboardingService(_FakePool(), 1)
        asyncio.run(s.fnSavePayment(MdlPaymentRequest(bankDetails=BANK, upiId=None)))
    finally:
        svc.fnPrintFieldsUpsert = fnReal  # do not leak the fake into other tests
    return captured


def test_save_writes_bank_to_side_note_only():
    lstRows = _saved_fields_for_payment()
    assert len(lstRows) == len(svc.WIZARD_MODULES)
    for dctRow in lstRows:
        assert dctRow["txt_footer_side_html"] == BANK
        assert "txt_footer_custom_html" not in dctRow


def test_draft_preview_maps_bank_to_side_note_only():
    s = svc.ClsOnboardingService(_FakePool(), 1)
    dctSettings, _ = s._fnDraftOverrides(MdlDraftPreviewRequest(businessName="X", bankDetails=BANK))
    assert dctSettings["txt_footer_side_html"] == BANK
    assert "txt_footer_custom_html" not in dctSettings


if __name__ == "__main__":
    test_save_writes_bank_to_side_note_only()
    test_draft_preview_maps_bank_to_side_note_only()
    print("2 bank-field checks passed")
