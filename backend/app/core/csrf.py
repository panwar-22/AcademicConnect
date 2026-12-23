import secrets
from urllib.parse import urlparse

from fastapi import HTTPException, Request, status

from app.core.config import Settings


def generate_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def _extract_origin(header_value: str) -> str:
    parsed = urlparse(header_value)
    if not parsed.scheme or not parsed.netloc:
        return ""
    return f"{parsed.scheme}://{parsed.netloc}".lower()


def verify_csrf_and_origin(request: Request, settings: Settings) -> None:
    """Protect cookie-authenticated endpoints against CSRF using Origin check + double-submit token."""
    allowed = {o.lower() for o in settings.cors_origin_list}
    origin = request.headers.get("Origin")
    referer = request.headers.get("Referer")

    if origin:
        if origin.lower() not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Origin is not allowed.",
            )
    elif referer:
        ref_origin = _extract_origin(referer)
        if ref_origin not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Referer origin is not allowed.",
            )
    elif settings.is_production_like:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Missing Origin header.",
        )

    cookie_token = request.cookies.get(settings.cookie_csrf_name)
    header_token = request.headers.get("X-CSRF-Token")
    if not cookie_token or not header_token or not secrets.compare_digest(cookie_token, header_token):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid or missing CSRF token.",
        )
