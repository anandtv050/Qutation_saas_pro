from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status

from app.api.onboarding.schema import (
    MdlBusinessRequest, MdlDraftPreviewRequest, MdlFinishRequest, MdlLookRequest, MdlOnboardingState,
    MdlPaymentRequest, MdlProfileRequest, MdlQuoteTaxRequest, MdlTradeRequest,
)
from app.api.onboarding.service import ClsOnboardingService
from app.core.database import ClsDatabasepool
from app.core.logger import getLogger
from app.core.security import fnGetCurrentUser

logger = getLogger()

router = APIRouter(prefix="/onboarding", tags=["Onboarding"])


async def fnGetService(intUserId: int = Depends(fnGetCurrentUser)) -> ClsOnboardingService:
    objPool = await ClsDatabasepool().fnGetPool()
    return ClsOnboardingService(objPool, intUserId)


def fnFail(strWhere: str, e: Exception) -> HTTPException:
    logger.error(f"Onboarding {strWhere} error: {str(e)}", exc_info=True)
    return HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="Something went wrong. Please try again.",
    )


@router.post("/state", response_model=MdlOnboardingState)
async def fnGetState(insService: ClsOnboardingService = Depends(fnGetService)):
    """Wizard prefill + trade chips + dashboard checklist flags."""
    try:
        return await insService.fnGetState()
    except HTTPException:
        raise
    except Exception as e:
        raise fnFail("state", e)


@router.post("/profile")
async def fnSaveProfile(mdlRequest: MdlProfileRequest, insService: ClsOnboardingService = Depends(fnGetService)):
    """Step 1: business name (required) and phone."""
    try:
        return await insService.fnSaveProfile(mdlRequest)
    except HTTPException:
        raise
    except Exception as e:
        raise fnFail("profile", e)


@router.post("/business")
async def fnSaveBusiness(mdlRequest: MdlBusinessRequest, insService: ClsOnboardingService = Depends(fnGetService)):
    """Wizard step 1 (required): business name, mobile, address, city/state, GSTIN."""
    try:
        return await insService.fnSaveBusiness(mdlRequest)
    except HTTPException:
        raise
    except Exception as e:
        raise fnFail("business", e)


@router.post("/look")
async def fnSaveLook(mdlRequest: MdlLookRequest, insService: ClsOnboardingService = Depends(fnGetService)):
    """Wizard step 3 (optional): colour preset."""
    try:
        return await insService.fnSaveLook(mdlRequest)
    except HTTPException:
        raise
    except Exception as e:
        raise fnFail("look", e)


@router.post("/payment")
async def fnSavePayment(mdlRequest: MdlPaymentRequest, insService: ClsOnboardingService = Depends(fnGetService)):
    """Wizard step 4 (optional): UPI QR, bank details, terms, thank-you line."""
    try:
        return await insService.fnSavePayment(mdlRequest)
    except HTTPException:
        raise
    except Exception as e:
        raise fnFail("payment", e)


@router.post("/preview")
async def fnPreviewPdf(insService: ClsOnboardingService = Depends(fnGetService)):
    """The real quotation PDF with the user's current settings (latest quotation, or a sample)."""
    try:
        return await insService.fnPreviewPdf()
    except HTTPException:
        raise
    except Exception as e:
        raise fnFail("preview", e)


@router.post("/preview-draft")
async def fnPreviewDraft(mdlRequest: MdlDraftPreviewRequest, insService: ClsOnboardingService = Depends(fnGetService)):
    """Live preview while the user types: page 1 of the real quotation as a PNG, drawn with the unsaved values.
    Nothing is saved. If a picture cannot be made, the whole PDF is returned (media type application/pdf)."""
    try:
        bytBody, strMediaType = await insService.fnDraftPreview(mdlRequest)
        return Response(content=bytBody, media_type=strMediaType, headers={"Cache-Control": "no-store"})
    except HTTPException:
        raise
    except Exception as e:
        raise fnFail("preview-draft", e)


@router.post("/quote-tax")
async def fnSetQuoteTax(mdlRequest: MdlQuoteTaxRequest, insService: ClsOnboardingService = Depends(fnGetService)):
    """Wizard last step: GST % on the saved quotation. Recomputes its stored tax and total."""
    try:
        return await insService.fnSetQuoteTax(mdlRequest.intQuotationId, mdlRequest.dblTaxPercent)
    except HTTPException:
        raise
    except Exception as e:
        raise fnFail("quote-tax", e)


@router.post("/trade")
async def fnSelectTrade(mdlRequest: MdlTradeRequest, insService: ClsOnboardingService = Depends(fnGetService)):
    """Step 2: pick a trade; seeds the catalogue (idempotent)."""
    try:
        return await insService.fnSelectTrade(mdlRequest.strTrade)
    except HTTPException:
        raise
    except Exception as e:
        raise fnFail("trade", e)


@router.post("/logo")
async def fnUploadLogo(objFile: UploadFile = File(...), insService: ClsOnboardingService = Depends(fnGetService)):
    """Step 3: logo upload (PNG/JPG/WEBP, max 2 MB, resized)."""
    try:
        return await insService.fnUploadLogo(objFile)
    except HTTPException:
        raise
    except Exception as e:
        raise fnFail("logo", e)


@router.post("/finish")
async def fnFinish(
    mdlRequest: MdlFinishRequest | None = None,
    insService: ClsOnboardingService = Depends(fnGetService),
):
    """Mark onboarding done and alert the owner once. No sample quotation is created."""
    try:
        return await insService.fnFinish(bool(mdlRequest and mdlRequest.blnSkipSample))
    except HTTPException:
        raise
    except Exception as e:
        raise fnFail("finish", e)
