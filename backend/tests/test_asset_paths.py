"""Logo and signature: new uploads go to Supabase (same bucket, <user_id>/signature_<hex>.png), and the PDF
reads both new absolute URLs and old relative paths.

Run from backend/:  venv/Scripts/python.exe -m pytest tests/test_asset_paths.py
"""
import asyncio
import io
import re

import pytest
from PIL import Image as PILImage
from starlette.datastructures import UploadFile

from app.api.pdf import service as pdf_service
from app.api.print_settings import assets
from app.core import storage

SUPA = "https://proj.supabase.co/storage/v1/object/public/logos"


def fnPng() -> bytes:
    objBuf = io.BytesIO()
    PILImage.new("RGB", (40, 20), (31, 42, 103)).save(objBuf, "PNG")
    return objBuf.getvalue()


def fnGenerator():
    return pdf_service.ClsPdfGenerator(None, 1)


# ── PDF reads ──

def test_old_relative_path_resolves_to_local_uploads(monkeypatch):
    # A row saved before this change: "uploads/signatures/x.png" on disk. Missing file: no image, no crash.
    assert fnGenerator()._image_source("uploads/signatures/does_not_exist.png") is None


def test_absolute_supabase_url_is_downloaded(monkeypatch):
    seen = {}

    def fakeFetch(strUrl):
        seen["url"] = strUrl
        return fnPng()

    monkeypatch.setattr(pdf_service, "fnFetchRemoteImage", fakeFetch)
    objSrc = fnGenerator()._image_source(f"{SUPA}/7/signature_ab12cd34.png")
    assert seen["url"] == f"{SUPA}/7/signature_ab12cd34.png"
    assert isinstance(objSrc, io.BytesIO)


def test_absolute_url_that_fails_to_download_gives_none(monkeypatch):
    monkeypatch.setattr(pdf_service, "fnFetchRemoteImage", lambda strUrl: None)
    assert fnGenerator()._image_source(f"{SUPA}/7/signature_ab12cd34.png") is None


def test_legacy_local_absolute_uploads_url_still_resolves(monkeypatch):
    strPath = fnGenerator()._asset_path_or_url("https://api.example.com/uploads/signatures/signature_1_QUOTATION_ab12cd34.png")
    assert strPath.replace("\\", "/").endswith("uploads/signatures/signature_1_QUOTATION_ab12cd34.png")


# ── uploads ──

def fnUpload(strKind: str, strModule: str = "QUOTATION") -> UploadFile:
    return UploadFile(file=io.BytesIO(fnPng()), filename="s.png", headers=None)


@pytest.mark.parametrize("strKind", ["signature", "logo"])
def test_upload_goes_to_storage_when_enabled(monkeypatch, strKind):
    seen = {}

    async def fakeUpload(strObject, bytData):
        seen["object"] = strObject
        return f"{SUPA}/{strObject}"

    monkeypatch.setattr(assets, "fnStorageEnabled", lambda: True)
    monkeypatch.setattr(assets, "fnUploadPublicPng", fakeUpload)
    strUrl = asyncio.run(assets.fnStoreAsset(None, 7, strKind, "QUOTATION", fnUpload(strKind)))
    assert strUrl.startswith(f"{SUPA}/7/")
    if strKind == "signature":
        assert re.fullmatch(r"7/signature_[0-9a-f]{8}\.png", seen["object"])
    else:
        assert re.fullmatch(r"7/QUOTATION_[0-9a-f]{8}\.png", seen["object"])
