import re
from typing import List, Optional

from pydantic import BaseModel, field_validator

from app.core.colours import fnNormaliseHex

GSTIN_RE = re.compile(r"^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
UPI_RE = re.compile(r"^[A-Za-z0-9.\-_]{2,}@[A-Za-z]{2,}$")
MOBILE_RE = re.compile(r"^[6-9]\d{9}$")



def fnNormaliseMobile(strRaw: str) -> Optional[str]:
    """Indian mobile as 10 digits starting 6-9, or None. Accepts +91 / 0 prefixes and spaces."""
    strDigits = re.sub(r"[\s\-().]", "", str(strRaw or ""))
    strDigits = re.sub(r"^\+?91(?=\d{10}$)", "", strDigits)
    strDigits = re.sub(r"^0(?=\d{10}$)", "", strDigits)
    return strDigits if MOBILE_RE.match(strDigits) else None


class MdlProfileRequest(BaseModel):
    businessName: str
    phone: Optional[str] = None

    @field_validator("businessName")
    @classmethod
    def validate_business_name(cls, v):
        v = (v or "").strip()
        if not v:
            raise ValueError("Business name is required")
        return v[:200]

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v):
        v = (v or "").strip()
        return v[:20] or None


class MdlBusinessRequest(BaseModel):
    """Step 1 (required) and Profile: the business details every quotation shows.

    Only the fields the client sends are saved (the wizard and Profile send what the user changed); a field
    that is left out keeps its saved value. A field that is sent is validated, so an empty name is refused.
    """
    businessName: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    cityState: Optional[str] = None
    gstin: Optional[str] = None

    @field_validator("businessName")
    @classmethod
    def validate_business_name(cls, v):
        v = (v or "").strip()
        if not v:
            raise ValueError("Enter your business name")
        return v[:200]

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v):
        strPhone = fnNormaliseMobile(v)
        if not strPhone:
            raise ValueError("Enter a valid 10-digit mobile number")
        return strPhone

    @field_validator("address", "cityState")
    @classmethod
    def clean_text(cls, v):
        v = (v or "").strip()
        return v[:300] or None

    @field_validator("gstin")
    @classmethod
    def validate_gstin(cls, v):
        v = (v or "").strip().upper()
        if not v:
            return None
        if not GSTIN_RE.match(v):
            raise ValueError("GSTIN must be 15 characters, like 29ABCDE1234F1Z5")
        return v


class MdlLookRequest(BaseModel):
    """Step 3 (optional): any colour as #RRGGBB. The presets are only UI suggestions. The logo uses the separate upload endpoint."""
    primaryColor: str

    @field_validator("primaryColor")
    @classmethod
    def validate_colour(cls, v):
        strHex = fnNormaliseHex(v)
        if strHex is None:
            raise ValueError("Colour must look like #1f2a67")
        return strHex


class MdlDraftPreviewRequest(BaseModel):
    """Live preview: the wizard's UNSAVED values. Only used to draw the picture; nothing is saved."""
    businessName: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    cityState: Optional[str] = None
    gstin: Optional[str] = None
    primaryColor: Optional[str] = None
    upiId: Optional[str] = None
    bankDetails: Optional[str] = None
    terms: Optional[str] = None
    footerNote: Optional[str] = None


GST_CHOICES = (0.0, 5.0, 12.0, 18.0, 28.0)


class MdlQuoteTaxRequest(BaseModel):
    """Wizard last step: GST % for one saved quotation. Recomputes its stored tax and total."""
    intQuotationId: int
    dblTaxPercent: float

    @field_validator("dblTaxPercent")
    @classmethod
    def validate_tax(cls, v):
        if v not in GST_CHOICES:
            raise ValueError("Pick 0%, 5%, 12%, 18% or 28%")
        return v


class MdlPaymentRequest(BaseModel):
    """Step 4 (optional): UPI QR, bank details, terms and the thank-you line."""
    upiId: Optional[str] = None
    bankDetails: Optional[str] = None
    terms: Optional[str] = None
    footerNote: Optional[str] = None

    @field_validator("upiId")
    @classmethod
    def validate_upi(cls, v):
        v = (v or "").strip()
        if not v:
            return None
        if not UPI_RE.match(v):
            raise ValueError("UPI ID looks wrong. It should be like name@bank")
        return v[:100]

    @field_validator("bankDetails", "terms", "footerNote")
    @classmethod
    def clean_multiline(cls, v):
        v = (v or "").strip()
        return v[:2000] or None


class MdlFinishRequest(BaseModel):
    """Optional body of POST /onboarding/finish. blnSkipSample is accepted for old callers and ignored."""
    blnSkipSample: bool = False


class MdlTradeRequest(BaseModel):
    strTrade: str


class MdlTradeInfo(BaseModel):
    strKey: str
    strLabel: str


class MdlChecklist(BaseModel):
    blnAccount: bool = True
    blnFirstQuotation: bool = False
    blnLogo: bool = False
    blnPdfDownloaded: bool = False


class MdlOnboardingState(BaseModel):
    blnNeedsOnboarding: bool
    blnShowChecklist: bool                # self-serve user who has not ticked everything yet
    strUserName: str = ""
    strBusinessName: str = ""
    strPhone: str = ""
    strAddress: str = ""
    strCityState: str = ""
    # Saved wizard values for steps 4 and 5, so returning to the wizard shows them (Next saves what is shown).
    strUpiId: Optional[str] = None
    strBankDetails: Optional[str] = None
    strTerms: Optional[str] = None
    strFooterNote: Optional[str] = None
    strGstin: str = ""
    # A header written by an admin in Print Settings (not the wizard's address/city/GSTIN lines): shown
    # read-only in the wizard and Profile, and never rewritten by them.
    blnCustomHeader: bool = False
    strCustomHeader: Optional[str] = None
    strTrade: str = ""
    blnNeedsTrade: bool = True            # step 2 is shown only when the user has no inventory items
    intInventoryCount: int = 0
    intSampleQuotationId: Optional[int] = None   # legacy; no sample is created any more
    intQuotationCount: int = 0
    dctChecklist: MdlChecklist
    lstTrades: List[MdlTradeInfo]
