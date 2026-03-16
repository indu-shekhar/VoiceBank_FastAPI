"""
Input validation helpers for uploaded files.
"""
from fastapi import HTTPException, UploadFile


async def read_and_validate_upload(
    upload: UploadFile,
    *,
    field_name: str,
    allowed_mime_types: set[str],
    max_bytes: int,
) -> bytes:
    if upload is None or not upload.filename:
        raise HTTPException(status_code=400, detail=f"{field_name} file is required")

    content_type = (upload.content_type or "").lower().strip()
    if content_type not in allowed_mime_types:
        raise HTTPException(status_code=415, detail=f"Unsupported {field_name} MIME type: {content_type or 'unknown'}")

    data = await upload.read()
    if not data:
        raise HTTPException(status_code=400, detail=f"Empty {field_name} file")
    if len(data) > max_bytes:
        raise HTTPException(status_code=413, detail=f"{field_name} file too large")
    return data
