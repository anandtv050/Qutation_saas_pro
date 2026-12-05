"""Admin Print Settings save and existing customers (needs the TEST database; creates and deletes temporary users).

- A saved row loaded and saved again with the same values keeps every column and the same PDF bytes. The one
  expected change: vchr_qr_image_path becomes NULL, because the QR is now drawn from the saved link.
- A body with no settings is refused (it would reset the row to defaults).
- A user with no print row renders a PDF and no row is created by rendering.

Run from backend/:
  QUOTELY_TEST_DB=db_quotation_saas_pro_test_04_12_2026 venv/Scripts/python.exe -m pytest tests/test_admin_print_save.py
"""
import asyncio
import json
import os

import asyncpg
import pytest
from dotenv import dotenv_values
from pydantic import ValidationError
from reportlab import rl_config

from app.api.pdf.schema import MdlQuotationPDFRequest
from app.api.pdf.service import ClsPdfGenerator
from app.api.print_settings.defaults import fnDefaultPrintSettings
from app.api.print_settings.schema import MdlSavePrintSettingsRequest
from app.api.print_settings.service import ClsPrintSettingsService

TEST_DB = "db_quotation_saas_pro_test_04_12_2026"
EMAIL = "zz-admin-save@example.com"
pytestmark = pytest.mark.skipif(os.getenv("QUOTELY_TEST_DB") != TEST_DB,
                                reason=f"set QUOTELY_TEST_DB={TEST_DB} to run against the test database")


def test_empty_save_is_refused():
    with pytest.raises(ValidationError):
        MdlSavePrintSettingsRequest()
    assert MdlSavePrintSettingsRequest(vchPrimaryColor="#1f2a67").vchPrimaryColor == "#1f2a67"


async def _fnPool():
    env = dotenv_values(os.path.join(os.path.dirname(__file__), "..", ".env"))
    pool = await asyncpg.create_pool(host=env["DB_HOST"], port=int(env["DB_PORT"]), user=env["DB_USER"],
                                     password=env["DB_PASSWORD"], database=TEST_DB, min_size=1, max_size=3)
    async with pool.acquire() as c:
        assert await c.fetchval("SELECT current_database()") == TEST_DB
    return pool


async def _fnUserWithQuote(pool):
    async with pool.acquire() as c:
        await c.execute("DELETE FROM tbl_user WHERE vchr_email = $1", EMAIL)
        uid = await c.fetchval(
            """INSERT INTO tbl_user (vchr_email, vchr_username, vchr_business_name, vchr_phone, txt_address, fk_bint_plan_id,
                   vchr_plan_status, dat_plan_start_date, dat_plan_end_date, bln_needs_onboarding)
               VALUES ($1, 'Admin Save', 'Legacy Traders', '9822222222', '9 Old Road, Thrissur',
                   (SELECT pk_bint_plan_id FROM tbl_subscription_plan WHERE vchr_plan_name = 'free_trial'),
                   'trial', CURRENT_DATE, CURRENT_DATE + 7, FALSE) RETURNING pk_bint_user_id""", EMAIL)
        qid = await c.fetchval(
            """INSERT INTO tbl_quotation (fk_bint_user_id, vchr_quotation_number, dat_quotation_date, vchr_customer_name,
                   dbl_subtotal, dbl_tax_percent, dbl_tax_amount, dbl_total_amount)
               VALUES ($1, 'QT-ADM-1', DATE '2026-12-05', 'Customer', 3000, 0, 0, 3000) RETURNING pk_bint_quotation_id""", uid)
        await c.execute("""INSERT INTO tbl_quotation_item (fk_bint_quotation_id, vchr_item_name, vchr_unit, dbl_quantity, dbl_unit_price,
                               dbl_total_price, int_sort_order) VALUES ($1, 'Dome camera', 'piece', 2, 1500, 3000, 1)""", qid)
    return uid, qid


async def _fnCleanup(pool, uid):
    async with pool.acquire() as c:
        await c.execute("DELETE FROM tbl_quotation_item WHERE fk_bint_quotation_id IN (SELECT pk_bint_quotation_id FROM tbl_quotation WHERE fk_bint_user_id = $1)", uid)
        await c.execute("DELETE FROM tbl_quotation WHERE fk_bint_user_id = $1", uid)
        await c.execute("DELETE FROM tbl_print_model_settings WHERE fk_bint_user_id = $1", uid)
        await c.execute("DELETE FROM tbl_user WHERE pk_bint_user_id = $1", uid)
    await pool.close()


async def _fnPdf(pool, uid, qid) -> bytes:
    rl_config.invariant = 1
    objResp = await ClsPdfGenerator(pool, uid).fnGetQuotationPdf(MdlQuotationPDFRequest(intQuotationId=qid))
    lstParts = []
    async for ch in objResp.body_iterator:
        lstParts.append(ch if isinstance(ch, bytes) else ch.encode())
    return b"".join(lstParts)


ROW_SQL = ("SELECT to_jsonb(p) - 'pk_bint_print_model_settings_id' - 'tim_created_at' - 'tim_updated_at' AS j "
           "FROM tbl_print_model_settings p WHERE fk_bint_user_id = $1 AND vchr_module = 'QUOTATION'")


def test_admin_save_of_a_legacy_row_changes_nothing_but_the_unused_qr_image_path():
    async def run():
        pool = await _fnPool()
        uid, qid = await _fnUserWithQuote(pool)
        try:
            async with pool.acquire() as c:
                await c.execute(
                    """INSERT INTO tbl_print_model_settings (fk_bint_user_id, vchr_module, vchr_primary_color, vchr_accent_color,
                           vchr_header_title, bln_show_signature, bln_qr_enabled, vchr_qr_link, vchr_qr_label, vchr_qr_image_path,
                           txt_terms_text, txt_footer_note, txt_footer_custom_html, txt_header_custom_html, jsonb_columns)
                       VALUES ($1, 'QUOTATION', '#0f766e', '#0ea5a4', 'ESTIMATE', TRUE, TRUE, 'upi://pay?pa=legacy@upi&pn=Legacy',
                           'Pay here', 'uploads/qrcodes/gone.png', 'Old terms line', 'Old note', 'Extra footer', 'Admin header line',
                           $2::jsonb)""",
                    uid, json.dumps([{"key": "item_name", "visible": True, "order": 1, "widthPct": 60},
                                     {"key": "qty", "visible": True, "order": 2, "widthPct": 15},
                                     {"key": "amount", "visible": True, "order": 3, "widthPct": 25}]))
                before = json.loads(await c.fetchval(ROW_SQL, uid))
            pdfBefore = await _fnPdf(pool, uid, qid)

            svc = ClsPrintSettingsService(pool, uid)
            dctData = (await svc.fnGetPrintSettings("QUOTATION")).data.model_dump()
            dctSend = {k: v for k, v in dctData.items() if k in MdlSavePrintSettingsRequest.model_fields}
            dctSend["vchModule"] = "QUOTATION"
            await svc.fnSavePrintSettings(MdlSavePrintSettingsRequest(**dctSend))

            async with pool.acquire() as c:
                after = json.loads(await c.fetchval(ROW_SQL, uid))
            dctChanged = {k for k in before if before[k] != after.get(k)}
            assert dctChanged <= {"vchr_qr_image_path"}, f"admin save changed: {dctChanged}"
            assert after["vchr_qr_image_path"] is None
            assert await _fnPdf(pool, uid, qid) == pdfBefore, "PDF bytes changed after an admin save of the same values"
        finally:
            await _fnCleanup(pool, uid)

    asyncio.run(run())


def test_user_with_no_row_gets_a_pdf_and_rendering_creates_no_row():
    async def run():
        pool = await _fnPool()
        uid, qid = await _fnUserWithQuote(pool)
        try:
            pdf = await _fnPdf(pool, uid, qid)
            assert pdf.startswith(b"%PDF")
            async with pool.acquire() as c:
                assert await c.fetchval("SELECT count(*) FROM tbl_print_model_settings WHERE fk_bint_user_id = $1", uid) == 0
            svc = ClsPrintSettingsService(pool, uid)
            resp = await svc.fnGetPrintSettings("QUOTATION")
            assert resp.data is not None and resp.data.blnIsDefault is True
            dctDef = fnDefaultPrintSettings()
            assert resp.data.vchPrimaryColor == dctDef["vchr_primary_color"]
            assert resp.data.txtTermsText == dctDef["txt_terms_text"]
            assert resp.data.blnShowSignature is dctDef["bln_show_signature"]
            assert [c.key for c in resp.data.lstColumns if c.visible] == [c["key"] for c in dctDef["jsonb_columns"] if c["visible"]]
            assert (await svc.fnGetPrintSettings("INVOICE")).data is None  # other modules: the page keeps its own defaults
            async with pool.acquire() as c:  # reading creates nothing
                assert await c.fetchval("SELECT count(*) FROM tbl_print_model_settings WHERE fk_bint_user_id = $1", uid) == 0
        finally:
            await _fnCleanup(pool, uid)

    asyncio.run(run())


def test_a_saved_row_is_not_flagged_as_default():
    async def run():
        pool = await _fnPool()
        uid, qid = await _fnUserWithQuote(pool)
        try:
            async with pool.acquire() as c:
                await c.execute("INSERT INTO tbl_print_model_settings (fk_bint_user_id, vchr_module, vchr_primary_color) VALUES ($1, 'QUOTATION', '#0f766e')", uid)
            resp = await ClsPrintSettingsService(pool, uid).fnGetPrintSettings("QUOTATION")
            assert resp.data.blnIsDefault is False and resp.data.vchPrimaryColor == "#0f766e"
        finally:
            await _fnCleanup(pool, uid)

    asyncio.run(run())


def test_new_quote_gst_default_is_the_last_quotations_rate_or_zero():
    from types import SimpleNamespace
    from app.api.quotation.router import fnTaxDefault

    async def run():
        pool = await _fnPool()
        uid, qid = await _fnUserWithQuote(pool)  # its one quotation has 0% GST
        ctx = SimpleNamespace(objPool=pool, intUserId=uid)
        try:
            assert (await fnTaxDefault(ctx))["dblDefaultTaxPercent"] == 0.0
            async with pool.acquire() as c:
                await c.execute("""INSERT INTO tbl_quotation (fk_bint_user_id, vchr_quotation_number, dat_quotation_date, vchr_customer_name, dbl_tax_percent)
                                   VALUES ($1, 'QT-ADM-2', CURRENT_DATE, 'Later', 12)""", uid)
            assert (await fnTaxDefault(ctx))["dblDefaultTaxPercent"] == 12.0      # newest wins
            async with pool.acquire() as c:
                await c.execute("UPDATE tbl_quotation SET dbl_tax_percent = 15 WHERE fk_bint_user_id = $1 AND vchr_quotation_number = 'QT-ADM-2'", uid)
            assert (await fnTaxDefault(ctx))["dblDefaultTaxPercent"] == 0.0       # a rate the picker cannot show gives 0
            async with pool.acquire() as c:
                await c.execute("DELETE FROM tbl_quotation WHERE fk_bint_user_id = $1", uid)
            assert (await fnTaxDefault(ctx))["dblDefaultTaxPercent"] == 0.0       # no quotations at all
        finally:
            await _fnCleanup(pool, uid)

    asyncio.run(run())


def _fnText(bytPdf: bytes) -> str:
    import pypdfium2 as pdfium
    d = pdfium.PdfDocument(bytPdf)
    return "\n".join(d[i].get_textpage().get_text_range() for i in range(len(d)))


def test_signature_block_only_with_an_image_and_one_qr_line():
    """For EVERY user (saved row or none): no blank "For <business> / Authorised signatory" block. The signature block
    ("Authorized Signature" + image) is drawn only when a signature image exists. The QR line is ONE line,
    "Scan to Pay · UPI: id", with no business-name line."""
    import io
    from pathlib import Path
    from PIL import Image

    async def run():
        pool = await _fnPool()
        uid, qid = await _fnUserWithQuote(pool)
        strRel = f"uploads/signatures/zz_admin_save_{uid}.png"
        pathSig = Path(__file__).resolve().parents[1] / strRel
        try:
            strNoRow = _fnText(await _fnPdf(pool, uid, qid))
            assert "Authorised signatory" not in strNoRow and "For Legacy Traders" not in strNoRow and "Authorized Signature" not in strNoRow
            async with pool.acquire() as c:
                await c.execute(
                    """INSERT INTO tbl_print_model_settings (fk_bint_user_id, vchr_module, bln_show_signature, bln_qr_enabled, vchr_qr_link)
                       VALUES ($1, 'QUOTATION', TRUE, TRUE, 'upi://pay?pa=legacy@upi&pn=Legacy%20Traders')""", uid)
            strRow = _fnText(await _fnPdf(pool, uid, qid))
            assert "Authorised signatory" not in strRow and "For Legacy Traders" not in strRow
            assert "Authorized Signature" not in strRow              # signature on, no image: nothing drawn
            assert "Scan to Pay · UPI: legacy@upi" in strRow     # one line, middle dot
            strAfterQr = strRow.split("Scan to Pay")[-1]
            assert "Legacy Traders" not in strAfterQr               # no business-name line under the QR
            pathSig.parent.mkdir(parents=True, exist_ok=True)
            Image.new("RGB", (240, 80), (20, 20, 160)).save(pathSig, "PNG")
            async with pool.acquire() as c:
                await c.execute("UPDATE tbl_print_model_settings SET vchr_signature_url = $2 WHERE fk_bint_user_id = $1", uid, strRel)
            strWith = _fnText(await _fnPdf(pool, uid, qid))
            assert "Authorized Signature" in strWith and "Authorised signatory" not in strWith
        finally:
            pathSig.unlink(missing_ok=True)
            await _fnCleanup(pool, uid)

    asyncio.run(run())
