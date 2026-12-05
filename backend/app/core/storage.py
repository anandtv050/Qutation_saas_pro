"""Supabase Storage for uploaded logos (public bucket).

Env vars:
  SUPABASE_URL           e.g. https://<project>.supabase.co
  SUPABASE_SERVICE_KEY   service role key. Server-side only; never sent to the browser.
  SUPABASE_LOGO_BUCKET   optional, default "logos". The bucket must be public, so the PDF and the
                         browser can read the logo by its URL.

Object paths inside the bucket look like <user_id>/QUOTATION_<hex>.png, so the full public URL is
<SUPABASE_URL>/storage/v1/object/public/<bucket>/<user_id>/QUOTATION_<hex>.png
"""
import os

import httpx

from app.core.logger import getLogger

logger = getLogger()


def fnSupabaseConfig() -> tuple[str, str, str]:
    strUrl = (os.getenv("SUPABASE_URL") or "").strip().rstrip("/")
    strKey = (os.getenv("SUPABASE_SERVICE_KEY") or "").strip()
    strBucket = (os.getenv("SUPABASE_LOGO_BUCKET") or "logos").strip() or "logos"
    return strUrl, strKey, strBucket


def fnStorageEnabled() -> bool:
    strUrl, strKey, _ = fnSupabaseConfig()
    return bool(strUrl and strKey)


async def fnUploadPublicPng(strObjectPath: str, bytData: bytes) -> str:
    """Upload PNG bytes and return the public URL. Raises on any failure (the caller decides)."""
    strUrl, strKey, strBucket = fnSupabaseConfig()
    strEndpoint = f"{strUrl}/storage/v1/object/{strBucket}/{strObjectPath}"
    dctHeaders = {
        "Authorization": f"Bearer {strKey}",
        "apikey": strKey,
        "Content-Type": "image/png",
        "x-upsert": "true",
    }
    async with httpx.AsyncClient(timeout=20) as objClient:
        objResponse = await objClient.post(strEndpoint, content=bytData, headers=dctHeaders)
    if objResponse.status_code not in (200, 201):
        raise RuntimeError(f"Supabase upload failed with HTTP {objResponse.status_code}")
    return f"{strUrl}/storage/v1/object/public/{strBucket}/{strObjectPath}"


MAX_REMOTE_IMAGE_BYTES = 5 * 1024 * 1024


def fnIsAllowedImageUrl(strUrl: str) -> bool:
    """Only https URLs on our own Supabase host. The saved URL can come from a client, so the server
    must not fetch arbitrary addresses (internal services, cloud metadata) while building a PDF."""
    strBase, _, _ = fnSupabaseConfig()
    if not strBase:
        return False
    try:
        objUrl, objBase = httpx.URL(strUrl), httpx.URL(strBase)
    except Exception:
        return False
    return objUrl.scheme == "https" and bool(objUrl.host) and objUrl.host == objBase.host and objUrl.port == objBase.port


def fnFetchRemoteImage(strUrl: str) -> bytes | None:
    """Download an image for the PDF. Returns None on any failure, so the PDF just leaves the image out.
    No redirects, an image content type only, and at most MAX_REMOTE_IMAGE_BYTES."""
    if not fnIsAllowedImageUrl(strUrl):
        logger.warning("Image not loaded for PDF: the URL is not on the storage host.")
        return None
    try:
        with httpx.stream("GET", strUrl, timeout=8, follow_redirects=False) as objResponse:
            if objResponse.status_code != 200:
                logger.warning(f"Image not loaded for PDF: HTTP {objResponse.status_code}")
                return None
            if not objResponse.headers.get("content-type", "").lower().startswith("image/"):
                logger.warning("Image not loaded for PDF: the response is not an image.")
                return None
            bytData = bytearray()
            for bytChunk in objResponse.iter_bytes():
                bytData.extend(bytChunk)
                if len(bytData) > MAX_REMOTE_IMAGE_BYTES:
                    logger.warning("Image not loaded for PDF: larger than the limit.")
                    return None
            return bytes(bytData)
    except Exception as e:
        logger.warning(f"Image not loaded for PDF: {type(e).__name__}")
        return None
