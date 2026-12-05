"""The wizard and Profile write the QUOTATION print row only. They never create an INVOICE (or any other module) row,
and an INVOICE row that already exists takes only the shared fields (UPI link, side note, logo).

Needs the TEST database (QUOTELY_TEST_DB); creates temporary users and deletes them.
"""
import asyncio
import os

import asyncpg
import pytest
from dotenv import dotenv_values

import app.api.onboarding.service as svc
from app.api.onboarding.schema import MdlBusinessRequest, MdlLookRequest, MdlPaymentRequest

TEST_DB = "db_quotation_saas_pro_test_04_12_2026"
EMAIL = "zz-wizard-modules@example.com"
pytestmark = pytest.mark.skipif(os.getenv("QUOTELY_TEST_DB") != TEST_DB, reason=f"set QUOTELY_TEST_DB={TEST_DB}")


async def _fnPool():
    env = dotenv_values(os.path.join(os.path.dirname(__file__), "..", ".env"))
    pool = await asyncpg.create_pool(host=env["DB_HOST"], port=int(env["DB_PORT"]), user=env["DB_USER"],
                                     password=env["DB_PASSWORD"], database=TEST_DB, min_size=1, max_size=2)
    async with pool.acquire() as c:
        assert await c.fetchval("SELECT current_database()") == TEST_DB
    return pool


async def _fnUser(c, lstModules):
    await c.execute("DELETE FROM tbl_user WHERE vchr_email = $1", EMAIL)
    uid = await c.fetchval(
        """INSERT INTO tbl_user (vchr_email, vchr_username, vchr_business_name, vchr_phone, txt_address, fk_bint_plan_id,
               vchr_plan_status, dat_plan_start_date, dat_plan_end_date, bln_needs_onboarding)
           VALUES ($1, 'Wizard Modules', 'Modules Co', '9876500088', '1 Road',
               (SELECT pk_bint_plan_id FROM tbl_subscription_plan WHERE vchr_plan_name = 'free_trial'),
               'trial', CURRENT_DATE, CURRENT_DATE + 7, FALSE) RETURNING pk_bint_user_id""", EMAIL)
    for strModule in lstModules:
        await c.execute(
            """INSERT INTO tbl_print_model_settings (fk_bint_user_id, vchr_module, vchr_header_title, vchr_primary_color,
                   txt_terms_text, txt_footer_note, txt_footer_side_html, txt_header_custom_html, vchr_qr_link, bln_qr_enabled)
               VALUES ($1, $2, $2, '#1f2a67', 'OWN TERMS', 'OWN NOTE', 'OWN BANK', 'OWN HEADER', NULL, FALSE)""", uid, strModule)
    return uid


async def _fnClean(pool):
    async with pool.acquire() as c:
        await c.execute("DELETE FROM tbl_print_model_settings WHERE fk_bint_user_id = (SELECT pk_bint_user_id FROM tbl_user WHERE vchr_email = $1)", EMAIL)
        await c.execute("DELETE FROM tbl_user WHERE vchr_email = $1", EMAIL)
    await pool.close()


async def _fnRows(pool, uid):
    async with pool.acquire() as c:
        return {r["vchr_module"]: dict(r) for r in await c.fetch("SELECT * FROM tbl_print_model_settings WHERE fk_bint_user_id = $1", uid)}


def test_no_invoice_or_other_row_is_ever_created(monkeypatch):
    monkeypatch.setattr(svc, "fnSendSetupEmails", lambda *a, **k: None)

    async def run():
        pool = await _fnPool()
        try:
            for lstStart in ([], ["QUOTATION"], ["QUOTATION", "ADVANCE_RECEIPT", "WARRANTY"]):
                async with pool.acquire() as c:
                    uid = await _fnUser(c, lstStart)
                s = svc.ClsOnboardingService(pool, uid)
                await s.fnSaveLook(MdlLookRequest(primaryColor="#123456"))
                await s.fnSaveBusiness(MdlBusinessRequest(address="2 New Road", cityState="Kochi", gstin="32ABCDE1234F1Z5"))
                await s.fnSavePayment(MdlPaymentRequest(upiId="shop@upi", terms="New terms", footerNote="Bye", bankDetails="Bank X"))
                dctRows = await _fnRows(pool, uid)
                assert set(dctRows) == {"QUOTATION", *lstStart}, f"started with {lstStart}, now {sorted(dctRows)}"
                assert dctRows["QUOTATION"]["vchr_primary_color"] == "#123456" and dctRows["QUOTATION"]["txt_terms_text"] == "New terms"
                for strOther in set(lstStart) - {"QUOTATION"}:  # ADVANCE_RECEIPT / WARRANTY rows: not one column changed
                    assert dctRows[strOther]["txt_terms_text"] == "OWN TERMS" and dctRows[strOther]["vchr_primary_color"] == "#1f2a67"
                    assert dctRows[strOther]["vchr_qr_link"] is None and dctRows[strOther]["txt_footer_side_html"] == "OWN BANK"
        finally:
            await _fnClean(pool)

    asyncio.run(run())


def test_an_existing_invoice_row_takes_only_the_shared_fields(monkeypatch):
    monkeypatch.setattr(svc, "fnSendSetupEmails", lambda *a, **k: None)

    async def run():
        pool = await _fnPool()
        try:
            async with pool.acquire() as c:
                uid = await _fnUser(c, ["QUOTATION", "INVOICE"])
            s = svc.ClsOnboardingService(pool, uid)
            before = (await _fnRows(pool, uid))["INVOICE"]
            await s.fnSaveLook(MdlLookRequest(primaryColor="#123456"))
            await s.fnSaveBusiness(MdlBusinessRequest(address="2 New Road", cityState="Kochi"))
            await s.fnSavePayment(MdlPaymentRequest(upiId="shop@upi", terms="New terms", footerNote="Bye", bankDetails="Bank X"))
            after = (await _fnRows(pool, uid))["INVOICE"]
            dctChanged = {k for k in before if before[k] != after[k] and k != "tim_updated_at"}
            assert dctChanged <= {"vchr_qr_link", "bln_qr_enabled", "txt_footer_side_html", "vchr_logo_url"}, dctChanged
            assert after["vchr_qr_link"].startswith("upi://pay?pa=shop@upi") and after["bln_qr_enabled"] is True
            assert after["txt_footer_side_html"] == "Bank X"
            assert after["txt_terms_text"] == "OWN TERMS" and after["vchr_header_title"] == "INVOICE" and after["vchr_primary_color"] == "#1f2a67"
            assert after["txt_header_custom_html"] == "OWN HEADER"
        finally:
            await _fnClean(pool)

    asyncio.run(run())
