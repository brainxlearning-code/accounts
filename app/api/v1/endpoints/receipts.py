"""Receipt upload + OCR. Stores the file on Bunny (or local disk) and returns a
best-effort field suggestion from PaddleOCR for auto-filling the expense form."""

import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from app.core.config import settings
from app.deps import get_current_user, require_account_editor
from app.services import bunny_service, ocr_service

router = APIRouter(prefix="/businesses/{business_id}", tags=["receipts"])

# content-type -> extension; OCR runs only on raster images.
EXT_BY_TYPE = {
    "image/jpeg": "jpg",
    "image/jpg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
    "application/pdf": "pdf",
}
MAX_BYTES = 10 * 1024 * 1024  # 10 MB


# Sync endpoint => FastAPI runs it in a threadpool, so the (slow) OCR call does
# not block the event loop.
@router.post("/receipts")
def upload_receipt(
    business_id: str,
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_user),
):
    require_account_editor(business_id, current_user["id"])

    content = file.file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Empty file")
    if len(content) > MAX_BYTES:
        raise HTTPException(status_code=413, detail="File too large (max 10 MB)")

    ext = EXT_BY_TYPE.get((file.content_type or "").lower())
    if not ext:
        name = (file.filename or "").lower()
        ext = next((e for e in ("jpg", "png", "webp", "pdf") if name.endswith(e)), None)
    if not ext:
        raise HTTPException(status_code=400, detail="Unsupported file type (use JPG, PNG, WEBP or PDF)")

    key = f"{settings.RECEIPTS_PREFIX}/{business_id}/{uuid.uuid4().hex}.{ext}"
    try:
        url = bunny_service.upload_bytes(content, key, file.content_type or "application/octet-stream")
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Upload failed: {e}")

    suggestion = {"available": False}
    if ext in ("jpg", "png", "webp", "pdf"):
        try:
            suggestion = ocr_service.extract_receipt(content)
        except Exception as e:  # never fail the upload on OCR error
            print(f"[receipts] OCR error: {e}")

    return {"url": url, "filename": file.filename, "suggestion": suggestion}
