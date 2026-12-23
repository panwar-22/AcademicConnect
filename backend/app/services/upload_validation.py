import re
import uuid
from dataclasses import dataclass
from pathlib import Path

from fastapi import HTTPException, status

from app.models.enums import DocumentPurpose

IMAGE_PURPOSES = {DocumentPurpose.AVATAR.value, DocumentPurpose.LOGO.value}
DOC_PURPOSES = {
    DocumentPurpose.CV.value,
    DocumentPurpose.DEGREE.value,
    DocumentPurpose.ID_PROOF.value,
    DocumentPurpose.AFFILIATION_LETTER.value,
    DocumentPurpose.INSTITUTION_REG.value,
    DocumentPurpose.COMMUNITY_REG.value,
    DocumentPurpose.OTHER.value,
}

# Max bytes per purpose
MAX_SIZE_BY_PURPOSE: dict[str, int] = {
    DocumentPurpose.AVATAR.value: 2 * 1024 * 1024,
    DocumentPurpose.LOGO.value: 2 * 1024 * 1024,
    DocumentPurpose.CV.value: 5 * 1024 * 1024,
    DocumentPurpose.DEGREE.value: 10 * 1024 * 1024,
    DocumentPurpose.ID_PROOF.value: 10 * 1024 * 1024,
    DocumentPurpose.AFFILIATION_LETTER.value: 10 * 1024 * 1024,
    DocumentPurpose.INSTITUTION_REG.value: 10 * 1024 * 1024,
    DocumentPurpose.COMMUNITY_REG.value: 10 * 1024 * 1024,
    DocumentPurpose.OTHER.value: 5 * 1024 * 1024,
}

ALLOWED_EXT_BY_PURPOSE: dict[str, set[str]] = {
    DocumentPurpose.AVATAR.value: {".png", ".jpg", ".jpeg", ".webp"},
    DocumentPurpose.LOGO.value: {".png", ".jpg", ".jpeg", ".webp"},
    DocumentPurpose.CV.value: {".pdf"},
    DocumentPurpose.DEGREE.value: {".pdf", ".png", ".jpg", ".jpeg"},
    DocumentPurpose.ID_PROOF.value: {".pdf", ".png", ".jpg", ".jpeg"},
    DocumentPurpose.AFFILIATION_LETTER.value: {".pdf", ".png", ".jpg", ".jpeg"},
    DocumentPurpose.INSTITUTION_REG.value: {".pdf", ".png", ".jpg", ".jpeg"},
    DocumentPurpose.COMMUNITY_REG.value: {".pdf", ".png", ".jpg", ".jpeg"},
    DocumentPurpose.OTHER.value: {".pdf", ".png", ".jpg", ".jpeg"},
}

EXT_TO_MIME: dict[str, str] = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}


@dataclass(frozen=True)
class ValidatedUpload:
    sanitized_filename: str
    extension: str
    detected_mime: str
    storage_key: str
    size_bytes: int


def sanitize_filename(raw_name: str | None) -> str:
    if not raw_name:
        return "document"
    basename = Path(raw_name.replace("\\", "/")).name
    cleaned = re.sub(r"[^A-Za-z0-9._\- ]+", "_", basename).strip(" ._")
    if not cleaned:
        return "document"
    return cleaned[:180]


def detect_mime_from_magic_bytes(data: bytes) -> str | None:
    """Inspect real file header bytes — never trust client-supplied Content-Type."""
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def validate_uploaded_file(
    *,
    filename: str | None,
    data: bytes,
    purpose: str,
) -> ValidatedUpload:
    if not data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )

    max_bytes = MAX_SIZE_BY_PURPOSE.get(purpose, 5 * 1024 * 1024)
    if len(data) > max_bytes:
        max_mb = max_bytes // (1024 * 1024)
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds the maximum allowed size of {max_mb} MB.",
        )

    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()
    allowed_exts = ALLOWED_EXT_BY_PURPOSE.get(purpose, set())
    if ext not in allowed_exts:
        allowed_list = ", ".join(sorted(allowed_exts))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File extension '{ext or '(none)'}' is not allowed. Allowed: {allowed_list}.",
        )

    detected_mime = detect_mime_from_magic_bytes(data)
    expected_mime = EXT_TO_MIME.get(ext)
    if detected_mime is None or detected_mime != expected_mime:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File contents do not match the declared file type.",
        )

    storage_key = f"{purpose.lower()}/{uuid.uuid4().hex}{ext}"
    return ValidatedUpload(
        sanitized_filename=safe_name,
        extension=ext,
        detected_mime=detected_mime,
        storage_key=storage_key,
        size_bytes=len(data),
    )
