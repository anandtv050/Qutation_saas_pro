"""Header protection: the wizard and Profile save only what changed, and never rewrite a header an admin made.

Unit checks run everywhere. The byte-identical checks need the TEST database and run only when
QUOTELY_TEST_DB names it; they create a temporary user, check, and delete it again.

Run from backend/:
  venv/Scripts/python.exe -m pytest tests/test_header_protection.py
  QUOTELY_TEST_DB=db_quotation_saas_pro_test_04_12_2026 venv/Scripts/python.exe -m pytest tests/test_header_protection.py
"""
import asyncio
import os

import asyncpg
import pytest
from dotenv import dotenv_values

import app.api.onboarding.service as svc
from app.api.onboarding.schema import MdlBusinessRequest, MdlPaymentRequest
from app.api.print_settings.defaults import DEFAULT_PRINT_SETTINGS

TEST_DB = "db_quotation_saas_pro_test_04_12_2026"
EMAIL = "zz-header-protect@example.com"
ADMIN_HEADER = "Authorised Hikvision dealer\nShop 12, MG Road, Kochi\nPh: 0484 2000000"
ADDRESS = "Old address line 1"
GSTIN = "32ABCDE1234F1Z5"


# ── unit: what counts as an admin-made header ──

def test_wizard_header_is_not_custom():
    strHeader = svc.fnWizardHeader("12 Test Road\nNear Bus Stand", "Kochi, Kerala", GSTIN)
    assert not svc.fnIsCustomHeader(strHeader, "12 Test Road\nNear Bus Stand", GSTIN)
    assert svc.fnCityFromHeader(strHeader, "12 Test Road\nNear Bus Stand") == "Kochi, Kerala"


def test_admin_header_is_custom():
    assert svc.fnIsCustomHeader(ADMIN_HEADER, ADDRESS, GSTIN)


def test_empty_header_is_not_custom():
    assert not svc.fnIsCustomHeader(None, ADDRESS, GSTIN)
    assert not svc.fnIsCustomHeader("", ADDRESS, GSTIN)


def test_header_with_changed_gstin_line_is_custom():
    # An admin edited the GSTIN line only in Print Settings: no longer the wizard's, so it is protected.
    assert svc.fnIsCustomHeader(f"{ADDRESS}\nKochi\nGSTIN: 29ZZZZZ9999Z1Z5", ADDRESS, GSTIN)


def test_payment_request_knows_which_fields_were_sent():
    assert MdlPaymentRequest(terms="x").model_fields_set == {"terms"}
    assert MdlPaymentRequest().model_fields_set == set()


# ── test DB: a user-3-style row stays byte-identical ──

needs_test_db = pytest.mark.skipif(os.getenv("QUOTELY_TEST_DB") != TEST_DB,
                                   reason=f"set QUOTELY_TEST_DB={TEST_DB} to run against the test database")
COLS = [c for c in DEFAULT_PRINT_SETTINGS]
ROW_SQL = ("SELECT vchr_module, (to_jsonb(p) - 'pk_bint_print_model_settings_id' - 'tim_created_at' "
           "- 'tim_updated_at')::text AS row FROM tbl_print_model_settings p "
           "WHERE fk_bint_user_id = $1 ORDER BY vchr_module")


async def _fnPool():
    env = dotenv_values(os.path.join(os.path.dirname(__file__), "..", ".env"))
    pool = await asyncpg.create_pool(host=env["DB_HOST"], port=int(env["DB_PORT"]), user=env["DB_USER"],
                                     password=env["DB_PASSWORD"], database=TEST_DB, min_size=1, max_size=3)
    async with pool.acquire() as c:
        assert await c.fetchval("SELECT current_database()") == TEST_DB
    return pool


async def _fnMakeUser(c, strHeader: str) -> int:
    await c.execute("DELETE FROM tbl_user WHERE vchr_email = $1", EMAIL)
    uid = await c.fetchval(
        """INSERT INTO tbl_user (vchr_email, vchr_username, vchr_business_name, vchr_phone, txt_address, vchr_gst_number,
               fk_bint_plan_id, vchr_plan_status, dat_plan_start_date, dat_plan_end_date, bln_needs_onboarding)
           VALUES ($1, 'Header Protect', 'Header Protect Co', '9876500077', $2, $3,
               (SELECT pk_bint_plan_id FROM tbl_subscription_plan WHERE vchr_plan_name = 'free_trial'),
               'trial', CURRENT_DATE, CURRENT_DATE + 7, FALSE)
           RETURNING pk_bint_user_id""",
        EMAIL, ADDRESS, GSTIN)
    for strModule in ("QUOTATION", "INVOICE"):
        # User-3 style: admin header, extra footer band, QR on, signature off; no logo (no network in tests).
        dctRow = dict(DEFAULT_PRINT_SETTINGS)
        dctRow.update({
            "txt_header_custom_html": strHeader,
            "txt_footer_custom_html": "CCTV, Networking, IT Solutions",
            "txt_footer_side_html": "Bank: SBI\nA/c: 123456789",
            "txt_terms_text": "Payment within 7 days.",
            "txt_footer_note": "Thank you",
            "bln_qr_enabled": True,
            "vchr_qr_link": "upi://pay?pa=protect@upi&pn=Header%20Protect%20Co&cu=INR",
            "bln_show_signature": False,
            "vchr_logo_url": None,
        })
        lstCols = ["fk_bint_user_id", "vchr_module"] + COLS
        lstVals = [uid, strModule] + [svc.json.dumps(dctRow[c]) if c == "jsonb_columns" else dctRow[c] for c in COLS]
        lstPh = [f"${i}" + ("::jsonb" if col == "jsonb_columns" else "") for i, col in enumerate(lstCols, start=1)]
        await c.execute(f"INSERT INTO tbl_print_model_settings ({', '.join(lstCols)}) VALUES ({', '.join(lstPh)})", *lstVals)
    return uid


async def _fnRows(c, uid):
    return [(r["vchr_module"], r["row"]) for r in await c.fetch(ROW_SQL, uid)]


async def _fnPdf(pool, uid) -> bytes:
    from reportlab import rl_config
    rl_config.invariant = 1  # no timestamps or random ids: the same input gives the same bytes
    s = svc.ClsOnboardingService(pool, uid)
    objResult = await svc.ClsPdfGenerator(pool, uid).fnGetQuotationPdf(await s._fnPreviewRequest(), blnLoadProfile=True)
    return await svc.fnStreamBytes(objResult)


@needs_test_db
def test_user3_style_row_byte_identical_after_wizard_and_profile_saves(monkeypatch):
    monkeypatch.setattr(svc, "fnSendSetupEmails", lambda *a, **k: None)

    async def run():
        pool = await _fnPool()
        try:
            async with pool.acquire() as c:
                uid = await _fnMakeUser(c, ADMIN_HEADER)
                lstBefore = await _fnRows(c, uid)
            s = svc.ClsOnboardingService(pool, uid)
            bytPdfBefore = await _fnPdf(pool, uid)

            # 1. Re-saving the same values (an older client that sends everything) changes nothing.
            await s.fnSaveBusiness(MdlBusinessRequest(businessName="Header Protect Co", phone="9876500077",
                                                      address=ADDRESS, cityState=None, gstin=GSTIN))
            await s.fnSavePayment(MdlPaymentRequest())  # nothing changed: nothing sent
            await s.fnSavePayment(MdlPaymentRequest(terms="Payment within 7 days.", footerNote="Thank you",
                                                    bankDetails="Bank: SBI\nA/c: 123456789"))
            bytPdfAfter = await _fnPdf(pool, uid)
            async with pool.acquire() as c:
                assert await _fnRows(c, uid) == lstBefore, "print rows changed on a same-value save"
            assert len(bytPdfBefore) > 1000 and bytPdfBefore[:5] == b"%PDF-", "no real PDF was drawn"
            assert bytPdfAfter == bytPdfBefore, "PDF bytes changed on a same-value save"

            # 2. Changing address, city and GSTIN in Profile: the admin header is NOT rewritten.
            await s.fnSaveBusiness(MdlBusinessRequest(address="New Street 5", cityState="Kochi, Kerala", gstin="29ABCDE1234F1Z5"))
            # 3. Changing only the phone.
            await s.fnSaveBusiness(MdlBusinessRequest(phone="9876500078"))
            async with pool.acquire() as c:
                assert await _fnRows(c, uid) == lstBefore, "print rows changed by a business save"
                assert await c.fetchval("SELECT txt_address FROM tbl_user WHERE pk_bint_user_id = $1", uid) == "New Street 5"

            # 4. The wizard / Profile is told the header is the admin's, read-only.
            st = await s.fnGetState()
            assert st.blnCustomHeader is True and st.strCustomHeader == ADMIN_HEADER and st.strCityState == ""
        finally:
            async with pool.acquire() as c:
                await c.execute("DELETE FROM tbl_print_model_settings WHERE fk_bint_user_id = (SELECT pk_bint_user_id FROM tbl_user WHERE vchr_email = $1)", EMAIL)
                await c.execute("DELETE FROM tbl_user WHERE vchr_email = $1", EMAIL)
            await pool.close()

    asyncio.run(run())


@needs_test_db
def test_wizard_header_still_follows_the_details(monkeypatch):
    monkeypatch.setattr(svc, "fnSendSetupEmails", lambda *a, **k: None)

    async def run():
        pool = await _fnPool()
        try:
            async with pool.acquire() as c:
                uid = await _fnMakeUser(c, svc.fnWizardHeader(ADDRESS, "Kochi", GSTIN))
            s = svc.ClsOnboardingService(pool, uid)
            await s.fnSaveBusiness(MdlBusinessRequest(cityState="Ernakulam, Kerala"))
            async with pool.acquire() as c:
                dctHeaders = {r[0]: r[1] for r in await c.fetch("SELECT vchr_module, txt_header_custom_html FROM tbl_print_model_settings WHERE fk_bint_user_id = $1", uid)}
            assert dctHeaders["QUOTATION"] == f"{ADDRESS}\nErnakulam, Kerala\nGSTIN: {GSTIN}"
            assert dctHeaders["INVOICE"] == f"{ADDRESS}\nKochi\nGSTIN: {GSTIN}", "the wizard must not touch the INVOICE row's header"
            assert (await s.fnGetState()).blnCustomHeader is False
        finally:
            async with pool.acquire() as c:
                await c.execute("DELETE FROM tbl_print_model_settings WHERE fk_bint_user_id = (SELECT pk_bint_user_id FROM tbl_user WHERE vchr_email = $1)", EMAIL)
                await c.execute("DELETE FROM tbl_user WHERE vchr_email = $1", EMAIL)
            await pool.close()

    asyncio.run(run())
