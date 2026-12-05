import asyncio
import html
import io
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit

from fastapi import HTTPException, UploadFile, status
from fastapi.concurrency import run_in_threadpool

from app.api.onboarding import seed
from app.core.colours import fnAccentFor, fnNormaliseHex
from app.api.onboarding.schema import (
    UPI_RE, MdlBusinessRequest, MdlChecklist, MdlDraftPreviewRequest, MdlLookRequest,
    MdlOnboardingState, MdlPaymentRequest, MdlProfileRequest, MdlTradeInfo, fnNormaliseMobile,
)
from app.api.print_settings import assets
from app.api.pdf.schema import MdlPDFItem, MdlQuotationPDFRequest
from app.api.pdf.service import ClsPdfGenerator
from app.api.print_settings.defaults import DEFAULT_PRINT_SETTINGS, fnDefaultPrintSettings
from app.core.logger import getLogger, getUserLogger
from app.core.mailer import fnSendInBackground
from app.core.notify import fnNotifyOwner

# Print models the wizard keeps in step. Invoices share the header, colours and footer with quotations.
WIZARD_MODULES = ("QUOTATION", "INVOICE")
# The only print fields the wizard / Profile may change on an INVOICE row that already exists.
INVOICE_SHARED_FIELDS = {"vchr_qr_link", "bln_qr_enabled", "txt_footer_side_html", "vchr_logo_url"}


def fnEscapeLines(strText: str | None) -> str | None:
    """Plain text from the user, trimmed, empty lines dropped. Stored as typed: the PDF escapes it once
    when it draws the text (escaping here as well would print &amp; on the page)."""
    lstLines = [ln.strip() for ln in str(strText or "").splitlines() if ln.strip()]
    return "\n".join(lstLines) or None


def fnWizardHeader(strAddress: str | None, strCity: str | None, strGstin: str | None) -> str | None:
    """The print header the wizard writes: address lines, city lines, then "GSTIN: ..."."""
    return fnEscapeLines("\n".join(filter(None, [
        strAddress, strCity, f"GSTIN: {strGstin}" if strGstin else None,
    ])))


def fnCityFromHeader(strHeader: str | None, strAddress: str | None) -> str:
    """The city lines of a wizard header: what follows the address lines (the GSTIN line left out)."""
    lstHeader = [ln for ln in (strHeader or "").split("\n") if ln and not ln.startswith("GSTIN: ")]
    lstAddress = [ln.strip() for ln in (strAddress or "").splitlines() if ln.strip()]
    return "\n".join(lstHeader[len(lstAddress):] if lstHeader[:len(lstAddress)] == lstAddress else [])


def fnIsCustomHeader(strHeader: str | None, strAddress: str | None, strGstin: str | None) -> bool:
    """True when the saved header is not the wizard's own (address/city/GSTIN from the saved details), so it
    was written by an admin in Print Settings. The wizard and Profile show it read-only and never rewrite it."""
    if not (strHeader or "").strip():
        return False
    return strHeader != fnWizardHeader(strAddress, fnCityFromHeader(strHeader, strAddress), strGstin)


def fnUpiLink(strUpi: str | None, strName: str) -> str | None:
    """upi://pay link for the payment QR, or None when there is no usable UPI ID."""
    strUpi = (strUpi or "").strip()
    if not UPI_RE.match(strUpi):
        return None
    return f"upi://pay?pa={quote(strUpi, safe='@')}&pn={quote(strName or '', safe='')}&cu=INR"


def fnLogoOnDisk(strLogoUrl: str | None) -> bool:
    """True when the saved logo can be drawn: a web URL (Supabase), or a file that exists under backend/."""
    if not strLogoUrl:
        return False
    if strLogoUrl.startswith(("http://", "https://")):
        return True
    return (Path(__file__).resolve().parents[3] / strLogoUrl.lstrip("/\\").replace("\\", "/")).is_file()


async def fnStreamBytes(objResponse) -> bytes:
    """The bytes of a StreamingResponse from the PDF service."""
    lstParts = []
    async for bytChunk in objResponse.body_iterator:
        lstParts.append(bytChunk if isinstance(bytChunk, bytes) else bytChunk.encode())
    return b"".join(lstParts)


try:
    import pypdfium2 as _pdfium  # Apache-2.0/BSD PDF renderer. If it is missing, the preview falls back to the PDF.
except (ImportError, OSError):
    _pdfium = None


def fnFirstPagePng(bytPdf: bytes, dblScale: float = 2.0) -> bytes:
    """Page 1 of a PDF as PNG (pypdfium2). Scale 2 = 144 dpi, so the picture is sharp on phone screens.
    Android Chrome cannot show a PDF in an iframe, so the wizard shows this picture."""
    if _pdfium is None:
        raise RuntimeError("pypdfium2 is not installed")
    objDoc = _pdfium.PdfDocument(bytPdf)
    try:
        objPage = objDoc[0]
        try:
            objBuffer = io.BytesIO()
            objPage.render(scale=dblScale).to_pil().save(objBuffer, format="PNG")
            return objBuffer.getvalue()
        finally:
            objPage.close()
    finally:
        objDoc.close()


async def fnPrintFieldsUpsert(conn, intUserId: int, strModule: str, dctFields: dict) -> None:
    """Save only dctFields for this user and module.

    A new row starts from DEFAULT_PRINT_SETTINGS (the same values the PDF uses when no row exists).
    An existing row changes only the keys in dctFields, so anything else the user set stays as it is.
    """
    if strModule != "QUOTATION":
        # The wizard / Profile write the QUOTATION row only. An INVOICE row that already exists may take the
        # shared fields; no other row is touched, and no INVOICE (or any other module) row is ever created here.
        dctShared = {k: v for k, v in dctFields.items() if k in INVOICE_SHARED_FIELDS} if strModule == "INVOICE" else {}
        if not dctShared:
            return
        lstKeys = list(dctShared)
        await conn.execute(
            "UPDATE tbl_print_model_settings SET " + ", ".join(f"{k} = ${i}" for i, k in enumerate(lstKeys, start=1)) +
            f" WHERE fk_bint_user_id = ${len(lstKeys) + 1} AND vchr_module = ${len(lstKeys) + 2}",
            *[dctShared[k] for k in lstKeys], intUserId, strModule,
        )
        return
    # Only a brand-new row uses these defaults; a Google-only account gets its email hidden on it.
    blnGoogleOnly = await conn.fetchval(
        "SELECT vchr_google_sub IS NOT NULL AND vchr_password_hash IS NULL "
        "FROM tbl_user WHERE pk_bint_user_id = $1",
        intUserId,
    )
    dctRow = fnDefaultPrintSettings(bool(blnGoogleOnly))
    dctRow.update(dctFields)
    lstCols = list(DEFAULT_PRINT_SETTINGS.keys())
    lstValues = []
    for strCol in lstCols:
        val = dctRow[strCol]
        lstValues.append(json.dumps(val) if strCol == "jsonb_columns" else val)

    lstAllCols = ["fk_bint_user_id", "vchr_module"] + lstCols
    lstPlaceholders = [f"${i}" for i in range(1, len(lstAllCols) + 1)]
    lstPlaceholders[lstCols.index("jsonb_columns") + 2] += "::jsonb"
    lstUpdate = [f"{col} = EXCLUDED.{col}" for col in dctFields.keys()]
    if "jsonb_columns" in dctFields:
        lstValues[lstCols.index("jsonb_columns")] = json.dumps(dctFields["jsonb_columns"])

    strSql = (
        f"INSERT INTO tbl_print_model_settings ({', '.join(lstAllCols)}) "
        f"VALUES ({', '.join(lstPlaceholders)}) "
        "ON CONFLICT (fk_bint_user_id, vchr_module) DO UPDATE SET "
        + (", ".join(lstUpdate) if lstUpdate else "vchr_module = EXCLUDED.vchr_module")
    )
    await conn.execute(strSql, intUserId, strModule, *lstValues)


_logger = getLogger()
SUPPORT_WHATSAPP_URL = "https://wa.me/918848644935"
SUPPORT_WHATSAPP_TEXT = "+91 88486 44935"
IST = timezone(timedelta(hours=5, minutes=30))


def fnFirstName(strName: str | None) -> str:
    lstParts = (strName or "").strip().split()
    return lstParts[0] if lstParts else "there"


def fnSendSetupEmails(strEmail: str, strName: str, strBusiness: str, strPhone: str) -> None:
    """First phone save only: a welcome email to the user and an owner alert to support.
    Both are sent in the background. Missing settings or a failed send is logged, never raised."""
    try:
        strFirst = fnFirstName(strName)
        strBiz = strBusiness or "-"
        strProfile = "https://quotelypro.in/profile"
        strUserText = (
            f"Hi {strFirst},\n\n"
            "Thanks for signing up. Your quotations now carry your business details.\n\n"
            f"Next, add your logo, UPI QR code and terms (log in with the same account): {strProfile}\n\n"
            "Want to talk directly with our engineer? Reply to this email or WhatsApp "
            f"{SUPPORT_WHATSAPP_TEXT}: {SUPPORT_WHATSAPP_URL}\n\n"
            "Quotely Pro"
        )
        strBtn = ("display:inline-block;background:#111;color:#fff;text-decoration:none;"
                  "padding:12px 22px;border-radius:8px;font-weight:600")
        strUserHtml = (
            '<div style="font-family:Arial,Helvetica,sans-serif;font-size:15px;line-height:1.6;'
            'color:#222;max-width:520px;margin:0 auto;padding:16px">'
            f"<p>Hi {html.escape(strFirst)},</p>"
            "<p>Thanks for signing up. Your quotations now carry your business details.</p>"
            "<p>Next, add your logo, UPI QR code and terms:</p>"
            f'<p><a href="{strProfile}" style="{strBtn}">Open my profile</a></p>'
            '<p style="color:#666;font-size:13px">Log in with the same account you signed up with.</p>'
            "<p>Want to talk directly with our engineer? Reply to this email or WhatsApp "
            f'<a href="{SUPPORT_WHATSAPP_URL}">{SUPPORT_WHATSAPP_TEXT}</a>.</p>'
            "<p>Quotely Pro</p></div>"
        )
        fnSendInBackground(strEmail, "Welcome to Quotely Pro: finish your quotation setup", strUserText, strUserHtml)

        strWaText = quote(
            f"Hi {strFirst}, this is Anand from Quotely. Your quotation setup is ready. "
            "Send your logo here and we'll add it for you.",
            safe="",
        )
        strDigits = "".join(ch for ch in str(strPhone or "") if ch.isdigit())[-10:]
        strAlert = (
            f"Name: {strName or '-'}\n"
            f"Business: {strBiz}\n"
            f"Email: {strEmail}\n"
            f"Phone: {strPhone}\n"
            f"Time: {datetime.now(IST).strftime('%d-%m-%Y %H:%M')} IST\n\n"
            f"One tap to WhatsApp: https://wa.me/91{strDigits}?text={strWaText}"
        )
        asyncio.get_running_loop().create_task(
            fnNotifyOwner(strAlert, f"New signup: {strBiz} \u2013 {strPhone}")
        )
    except Exception as e:
        _logger.warning(f"Setup emails not sent: {e}")


class ClsOnboardingService:
    def __init__(self, objPool, intUserId: int) -> None:
        self.objPool = objPool
        self.intUserId = intUserId
        self.logger = getUserLogger(intUserId)

    async def fnGetState(self) -> MdlOnboardingState:
        async with self.objPool.acquire() as conn:
            rstUser = await conn.fetchrow(
                """SELECT vchr_username, vchr_business_name, vchr_phone, txt_address, vchr_gst_number,
                          vchr_signup_trade, bln_needs_onboarding, tim_onboarded_at, tim_first_pdf_at
                   FROM tbl_user WHERE pk_bint_user_id = $1""",
                self.intUserId,
            )
            if not rstUser:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

            intQuotations = await conn.fetchval(
                "SELECT COUNT(*) FROM tbl_quotation WHERE fk_bint_user_id = $1", self.intUserId,
            )
            intInventory = await conn.fetchval(
                "SELECT COUNT(*) FROM tbl_inventory WHERE fk_bint_user_id = $1", self.intUserId,
            )
            rstPrint = await conn.fetchrow(
                """SELECT vchr_logo_url, vchr_qr_link, txt_header_custom_html, txt_footer_side_html,
                          txt_terms_text, txt_footer_note
                   FROM tbl_print_model_settings
                   WHERE fk_bint_user_id = $1 AND vchr_module = 'QUOTATION'""",
                self.intUserId,
            )

        dctPrint = dict(rstPrint) if rstPrint else {}
        strLink = dctPrint.get("vchr_qr_link") or ""
        strUpi = parse_qs(urlsplit(strLink).query).get("pa", [""])[0] if strLink.startswith("upi://") else ""
        # The wizard's header holds: address lines, city lines, then "GSTIN: ...". The city is what follows
        # the address lines, so it can be shown back in its own field. A header an admin wrote is shown as is.
        strHeader = dctPrint.get("txt_header_custom_html")
        blnCustomHeader = fnIsCustomHeader(strHeader, rstUser["txt_address"], rstUser["vchr_gst_number"])
        strCity = "" if blnCustomHeader else fnCityFromHeader(strHeader, rstUser["txt_address"])

        objChecklist = MdlChecklist(
            blnFirstQuotation=intQuotations > 0,
            # A logo counts only when it can actually be drawn on the PDF (the file exists, or it is a web URL).
            blnLogo=fnLogoOnDisk(dctPrint.get("vchr_logo_url")),
            blnPdfDownloaded=rstUser["tim_first_pdf_at"] is not None,
        )
        blnAllDone = objChecklist.blnFirstQuotation and objChecklist.blnLogo and objChecklist.blnPdfDownloaded
        return MdlOnboardingState(
            blnNeedsOnboarding=bool(rstUser["bln_needs_onboarding"]),
            blnShowChecklist=rstUser["tim_onboarded_at"] is not None and not blnAllDone,
            strUserName=rstUser["vchr_username"] or "",
            strBusinessName=rstUser["vchr_business_name"] or "",
            strPhone=rstUser["vchr_phone"] or "",
            strAddress=rstUser["txt_address"] or "",
            strCityState=strCity,
            blnCustomHeader=blnCustomHeader,
            strCustomHeader=strHeader if blnCustomHeader else None,
            strUpiId=strUpi,
            strBankDetails=dctPrint.get("txt_footer_side_html"),
            strTerms=dctPrint.get("txt_terms_text"),
            strFooterNote=dctPrint.get("txt_footer_note"),
            strGstin=rstUser["vchr_gst_number"] or "",
            strTrade=rstUser["vchr_signup_trade"] or "",
            blnNeedsTrade=intInventory == 0,
            intInventoryCount=intInventory,
            intQuotationCount=intQuotations,
            dctChecklist=objChecklist,
            lstTrades=[MdlTradeInfo(strKey=t["key"], strLabel=t["label"]) for t in seed.fnLoadTrades().values()],
        )

    async def fnSaveProfile(self, mdlRequest: MdlProfileRequest) -> dict:
        """Older name/phone-only save, kept for existing callers."""
        async with self.objPool.acquire() as conn:
            await conn.execute(
                """UPDATE tbl_user
                   SET vchr_business_name = $1, vchr_phone = COALESCE($2, vchr_phone),
                       tim_updated_at = CURRENT_TIMESTAMP
                   WHERE pk_bint_user_id = $3""",
                mdlRequest.businessName, mdlRequest.phone, self.intUserId,
            )
        return {"strBusinessName": mdlRequest.businessName}

    async def fnSaveBusiness(self, mdlRequest: MdlBusinessRequest) -> dict:
        """Step 1 and Profile: saves only the fields the client sent (what the user changed).

        The address / city / GSTIN lines on the print header are rebuilt per module, and only while that
        module's header is still the wizard's own. A header an admin wrote in Print Settings is never touched.
        """
        setSent = mdlRequest.model_fields_set
        dctUserCols = {"businessName": "vchr_business_name", "phone": "vchr_phone",
                       "address": "txt_address", "gstin": "vchr_gst_number"}
        lstUserKeys = [k for k in dctUserCols if k in setSent]
        async with self.objPool.acquire() as conn:
            async with conn.transaction():
                rstOld = await conn.fetchrow(
                    """SELECT vchr_business_name, vchr_phone, txt_address, vchr_gst_number, vchr_email, vchr_username
                       FROM tbl_user WHERE pk_bint_user_id = $1 FOR UPDATE""",
                    self.intUserId,
                )
                if rstOld is None:
                    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")
                if lstUserKeys:
                    strSet = ", ".join(f"{dctUserCols[k]} = ${i}" for i, k in enumerate(lstUserKeys, start=1))
                    await conn.execute(
                        f"UPDATE tbl_user SET {strSet}, tim_updated_at = CURRENT_TIMESTAMP "
                        f"WHERE pk_bint_user_id = ${len(lstUserKeys) + 1}",
                        *[getattr(mdlRequest, k) for k in lstUserKeys], self.intUserId,
                    )
                if setSent & {"address", "cityState", "gstin"}:
                    for strModule in WIZARD_MODULES:
                        strOldHeader = await conn.fetchval(
                            "SELECT txt_header_custom_html FROM tbl_print_model_settings "
                            "WHERE fk_bint_user_id = $1 AND vchr_module = $2",
                            self.intUserId, strModule,
                        )
                        if fnIsCustomHeader(strOldHeader, rstOld["txt_address"], rstOld["vchr_gst_number"]):
                            continue  # written by an admin: keep it exactly as it is
                        strNewHeader = fnWizardHeader(
                            mdlRequest.address if "address" in setSent else rstOld["txt_address"],
                            mdlRequest.cityState if "cityState" in setSent
                            else fnCityFromHeader(strOldHeader, rstOld["txt_address"]),
                            mdlRequest.gstin if "gstin" in setSent else rstOld["vchr_gst_number"],
                        )
                        if strNewHeader != strOldHeader:
                            await fnPrintFieldsUpsert(conn, self.intUserId, strModule, {"txt_header_custom_html": strNewHeader})

        strName = mdlRequest.businessName if "businessName" in setSent else rstOld["vchr_business_name"]
        strPhone = mdlRequest.phone if "phone" in setSent else rstOld["vchr_phone"]
        # True only on the first save that puts a phone number on the account.
        blnFirstPhone = "phone" in setSent and bool(strPhone) and not (rstOld["vchr_phone"] or "").strip()
        if blnFirstPhone:
            # Never fails the save: the helper logs its own problems.
            fnSendSetupEmails(rstOld["vchr_email"], rstOld["vchr_username"], strName, strPhone)
        return {"strBusinessName": strName, "strPhone": strPhone, "blnFirstPhone": blnFirstPhone}

    async def fnSaveLook(self, mdlRequest: MdlLookRequest) -> dict:
        async with self.objPool.acquire() as conn:
            async with conn.transaction():
                strAccent = fnAccentFor(mdlRequest.primaryColor)
                for strModule in WIZARD_MODULES:
                    await fnPrintFieldsUpsert(conn, self.intUserId, strModule, {
                        "vchr_primary_color": mdlRequest.primaryColor,
                        "vchr_accent_color": strAccent,
                    })
        return {"strPrimaryColor": mdlRequest.primaryColor}

    async def fnSavePayment(self, mdlRequest: MdlPaymentRequest) -> dict:
        """Saves only the fields the client sent (what the user changed); the rest keep their saved values."""
        setSent = mdlRequest.model_fields_set
        dctMap = {"terms": "txt_terms_text", "footerNote": "txt_footer_note", "bankDetails": "txt_footer_side_html"}
        dctFields = {strCol: fnEscapeLines(getattr(mdlRequest, strKey)) for strKey, strCol in dctMap.items() if strKey in setSent}
        async with self.objPool.acquire() as conn:
            strName = await conn.fetchval(
                "SELECT vchr_business_name FROM tbl_user WHERE pk_bint_user_id = $1", self.intUserId,
            ) or ""
            # UPI QR. Only written when a UPI ID is given, so skipping this never removes a QR.
            strLink = fnUpiLink(mdlRequest.upiId, strName) if "upiId" in setSent else None
            if not dctFields and not strLink:
                return {"strUpiId": mdlRequest.upiId, "blnQrEnabled": False}
            async with conn.transaction():
                for strModule in WIZARD_MODULES:
                    dctModuleFields = dict(dctFields)
                    if strLink:
                        dctModuleFields.update({
                            "vchr_qr_link": strLink,
                            "bln_qr_enabled": True,
                        })
                    await fnPrintFieldsUpsert(conn, self.intUserId, strModule, dctModuleFields)
        return {"strUpiId": mdlRequest.upiId, "blnQrEnabled": bool(strLink)}

    async def fnSelectTrade(self, strTrade: str) -> dict:
        """Seed the catalogue for a trade. Safe to call repeatedly (no duplicates)."""
        dctTrade = seed.fnGetTrade(strTrade)
        if not dctTrade:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Please choose a valid trade.")

        async with self.objPool.acquire() as conn:
            async with conn.transaction():
                strOldTrade = await conn.fetchval(
                    "SELECT vchr_signup_trade FROM tbl_user WHERE pk_bint_user_id = $1 FOR UPDATE",
                    self.intUserId,
                )
                # Going back and picking another trade: drop the previous trade's seeded items,
                # but only the ones the user has not edited (same code, name and rate).
                dctOld = seed.fnGetTrade(strOldTrade)
                if dctOld and dctOld["key"] != dctTrade["key"]:
                    for dctItem in dctOld["items"]:
                        await conn.execute(
                            """DELETE FROM tbl_inventory
                               WHERE fk_bint_user_id = $1 AND vchr_item_code = $2
                                 AND vchr_item_name = $3 AND dbl_unit_price = $4""",
                            self.intUserId, dctItem["code"], dctItem["name"], dctItem["price"],
                        )

                # Guard: a user who already has items (their own, or this trade's samples) gets nothing seeded,
                # and their service is not changed. Only an empty catalogue is filled with samples.
                intExisting = await conn.fetchval(
                    "SELECT COUNT(*) FROM tbl_inventory WHERE fk_bint_user_id = $1", self.intUserId,
                )
                blnSeed = intExisting == 0
                if blnSeed:
                    for dctItem in dctTrade["items"]:
                        await conn.execute(
                            """INSERT INTO tbl_inventory (
                                   fk_bint_user_id, vchr_item_code, vchr_item_name, vchr_category,
                                   vchr_unit, dbl_unit_price, int_warranty_years, int_warranty_months
                               ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
                               ON CONFLICT (fk_bint_user_id, vchr_item_code) WHERE vchr_item_code LIKE 'SMP-%'
                               DO NOTHING""",
                            self.intUserId, dctItem["code"], dctItem["name"], dctItem["category"],
                            dctItem["unit"], dctItem["price"], dctItem["warrantyYears"], dctItem["warrantyMonths"],
                        )
                    await conn.execute(
                        """UPDATE tbl_user
                           SET vchr_signup_trade = $1,
                               fk_bint_service_id = COALESCE(
                                   (SELECT pk_bint_service_id FROM tbl_service WHERE vchr_service_name = $2),
                                   fk_bint_service_id)
                           WHERE pk_bint_user_id = $3""",
                        dctTrade["key"], dctTrade["service"], self.intUserId,
                    )
                else:
                    await conn.execute(
                        "UPDATE tbl_user SET vchr_signup_trade = $1 WHERE pk_bint_user_id = $2",
                        dctTrade["key"], self.intUserId,
                    )
                intCount = await conn.fetchval(
                    "SELECT COUNT(*) FROM tbl_inventory WHERE fk_bint_user_id = $1 AND vchr_item_code LIKE 'SMP-%'",
                    self.intUserId,
                )
        return {"strTrade": dctTrade["key"], "intItemCount": intCount, "blnSeeded": blnSeed}

    async def fnUploadLogo(self, objFile: UploadFile) -> dict:
        """Store the logo and make it the quotation logo. New rows start from the defaults."""
        strPath = await assets.fnStoreAsset(self.objPool, self.intUserId, "logo", "QUOTATION", objFile)
        async with self.objPool.acquire() as conn:
            await fnPrintFieldsUpsert(conn, self.intUserId, "QUOTATION", {"vchr_logo_url": strPath})
        return {"vchUrl": strPath}

    async def fnPreviewPdf(self):
        """The real quotation PDF with the user's saved settings: their latest quotation, or a built-in sample
        when they have none. The sample is rendered only and never saved."""
        return await ClsPdfGenerator(self.objPool, self.intUserId).fnGetQuotationPdf(
            await self._fnPreviewRequest(), blnLoadProfile=True,
        )

    def _fnDraftOverrides(self, mdlDraft: MdlDraftPreviewRequest) -> tuple[dict, dict]:
        """The unsaved wizard values as print-setting and profile overrides, mapped the same way the save maps them."""
        strName = (mdlDraft.businessName or "").strip()
        strLink = fnUpiLink(mdlDraft.upiId, strName)
        dctSettings = {
            "txt_header_custom_html": fnEscapeLines("\n".join(filter(None, [
                mdlDraft.address,
                mdlDraft.cityState,
                f"GSTIN: {mdlDraft.gstin}" if mdlDraft.gstin else None,
            ]))),
            "txt_terms_text": fnEscapeLines(mdlDraft.terms),
            "txt_footer_note": fnEscapeLines(mdlDraft.footerNote),
            "txt_footer_side_html": fnEscapeLines(mdlDraft.bankDetails),
            "bln_qr_enabled": bool(strLink),
            "vchr_qr_link": strLink,
        }
        strColour = fnNormaliseHex(mdlDraft.primaryColor)
        if strColour:
            dctSettings["vchr_primary_color"] = strColour
            dctSettings["vchr_accent_color"] = fnAccentFor(strColour)
        dctProfile = {
            "businessName": strName,
            "phone": fnNormaliseMobile(mdlDraft.phone or "") or "",
            "gstin": (mdlDraft.gstin or "").strip().upper(),
        }
        return dctSettings, dctProfile

    async def fnDraftPreview(self, mdlDraft: MdlDraftPreviewRequest) -> tuple[bytes, str]:
        """The quotation drawn with the unsaved wizard values, as (bytes, media type). Reads only: nothing is written.

        Page 1 as a PNG when pypdfium2 works. If it is missing or fails to draw, the whole PDF is returned instead,
        so the wizard can still show the quotation (no 500).
        """
        dctSettings, dctProfile = self._fnDraftOverrides(mdlDraft)
        # An admin-made header is drawn as saved: the wizard never replaces it, so neither does its preview.
        async with self.objPool.acquire() as conn:
            rstHeader = await conn.fetchrow(
                """SELECT u.txt_address, u.vchr_gst_number, p.txt_header_custom_html
                   FROM tbl_user u
                   LEFT JOIN tbl_print_model_settings p
                          ON p.fk_bint_user_id = u.pk_bint_user_id AND p.vchr_module = 'QUOTATION'
                   WHERE u.pk_bint_user_id = $1""",
                self.intUserId,
            )
        if rstHeader and fnIsCustomHeader(rstHeader["txt_header_custom_html"], rstHeader["txt_address"], rstHeader["vchr_gst_number"]):
            dctSettings.pop("txt_header_custom_html", None)
        objGenerator = ClsPdfGenerator(self.objPool, self.intUserId)
        objGenerator.dctSettingsOverride = dctSettings
        objGenerator.dctProfileOverride = dctProfile
        objResult = await objGenerator.fnGetQuotationPdf(await self._fnPreviewRequest(), blnLoadProfile=True)
        if isinstance(objResult, dict):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Could not draw the preview.")
        bytPdf = await fnStreamBytes(objResult)
        try:
            return await run_in_threadpool(fnFirstPagePng, bytPdf), "image/png"
        except Exception as e:
            _logger.warning(f"Preview picture not made, sending the PDF instead: {e}")
            return bytPdf, "application/pdf"

    async def fnSetQuoteTax(self, intQuotationId: int, dblTaxPercent: float) -> dict:
        """GST % for one of this user's quotations. Stored tax and total are recomputed from its items."""
        async with self.objPool.acquire() as conn:
            async with conn.transaction():
                rstQuote = await conn.fetchrow(
                    """UPDATE tbl_quotation AS q
                       SET dbl_tax_percent = $3::numeric,
                           dbl_subtotal = s.dblSub,
                           dbl_tax_amount = ROUND(s.dblSub * $3::numeric / 100, 2),
                           dbl_total_amount = s.dblSub + ROUND(s.dblSub * $3::numeric / 100, 2)
                                              - COALESCE(q.dbl_discount_amount, 0)
                       FROM (SELECT COALESCE(SUM(dbl_quantity * dbl_unit_price), 0) AS dblSub
                             FROM tbl_quotation_item WHERE fk_bint_quotation_id = $1) AS s
                       WHERE q.pk_bint_quotation_id = $1 AND q.fk_bint_user_id = $2
                       RETURNING q.dbl_tax_percent, q.dbl_tax_amount, q.dbl_total_amount""",
                    intQuotationId, self.intUserId, dblTaxPercent,
                )
        if not rstQuote:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quotation not found.")
        return {
            "dblTaxPercent": float(rstQuote["dbl_tax_percent"]),
            "dblTaxAmount": float(rstQuote["dbl_tax_amount"]),
            "dblTotalAmount": float(rstQuote["dbl_total_amount"]),
        }

    async def _fnPreviewRequest(self) -> MdlQuotationPDFRequest:
        """The quotation the preview draws: the latest one, or a built-in sample when there is none."""
        async with self.objPool.acquire() as conn:
            intLatest = await conn.fetchval(
                "SELECT pk_bint_quotation_id FROM tbl_quotation WHERE fk_bint_user_id = $1 "
                "ORDER BY tim_created_at DESC, pk_bint_quotation_id DESC LIMIT 1",
                self.intUserId,
            )
        if intLatest:
            mdlRequest = MdlQuotationPDFRequest(intQuotationId=intLatest)
        else:
            mdlRequest = MdlQuotationPDFRequest(
                strCustomerName="Sample Customer",
                strCustomerAddress="Sample address, City",
                strQuotationDate=date.today().isoformat(),
                strQuotationNumber="SAMPLE-001",
                lstItems=[
                    MdlPDFItem(strItemName="Sample item one", dblQuantity=4, dblUnitPrice=3200),
                    MdlPDFItem(strItemName="Sample item two", dblQuantity=1, dblUnitPrice=7800),
                    MdlPDFItem(strItemName="Sample item three", dblQuantity=2, dblUnitPrice=1450),
                ],
                dblTaxPercent=18,
            )
        return mdlRequest

    async def fnFinish(self, blnSkipSample: bool = False) -> dict:
        """Close the wizard and alert the owner once. No sample quotation is created any more."""
        async with self.objPool.acquire() as conn:
            rstUser = await conn.fetchrow(
                """UPDATE tbl_user
                   SET bln_needs_onboarding = FALSE, tim_onboarded_at = COALESCE(tim_onboarded_at, $2)
                   WHERE pk_bint_user_id = $1
                   RETURNING vchr_username, vchr_email, vchr_business_name, vchr_phone,
                             vchr_signup_trade, vchr_signup_source,
                             (tim_onboarded_at = $2) AS bln_first_finish""",
                self.intUserId, datetime.now(),
            )

        if rstUser and rstUser["bln_first_finish"]:
            await fnNotifyOwner(
                "Quotely Pro: new user finished setup\n"
                f"{rstUser['vchr_username']} - {rstUser['vchr_business_name'] or '-'}\n"
                f"Trade: {rstUser['vchr_signup_trade'] or 'skipped'}\n"
                f"Phone: {rstUser['vchr_phone'] or '-'}\n"
                f"Email: {rstUser['vchr_email']}\n"
                f"Source: {rstUser['vchr_signup_source'] or 'direct'}"
            )
        return {"intQuotationId": None}
