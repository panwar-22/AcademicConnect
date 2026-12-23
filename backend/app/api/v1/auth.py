from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.adapters.email import EmailProvider
from app.core.config import Settings, get_settings
from app.core.csrf import generate_csrf_token, verify_csrf_and_origin
from app.core.deps import get_client_ip, get_current_user, get_email_provider, get_request_id
from app.core.rate_limit import rate_limit
from app.database.session import get_db
from app.models.user import User
from app.schemas.auth import (
    AccountDeletionRequest,
    ActivateCapabilityRequest,
    AuthTokenResponse,
    ForgotPasswordRequest,
    LoginRequest,
    MessageResponse,
    RegisterRequest,
    ResendVerificationRequest,
    ResetPasswordRequest,
    UserMeResponse,
    VerifyEmailRequest,
)
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _set_auth_cookies(response: Response, raw_refresh: str, settings: Settings) -> None:
    max_age = settings.refresh_token_expire_days * 24 * 60 * 60
    response.set_cookie(
        key=settings.cookie_refresh_name,
        value=raw_refresh,
        max_age=max_age,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        path=f"{settings.api_v1_prefix}/auth",
    )
    response.set_cookie(
        key=settings.cookie_csrf_name,
        value=generate_csrf_token(),
        max_age=max_age,
        httponly=False,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        path="/",
    )


def _clear_auth_cookies(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        key=settings.cookie_refresh_name,
        path=f"{settings.api_v1_prefix}/auth",
    )
    response.delete_cookie(key=settings.cookie_csrf_name, path="/")


@router.post(
    "/register",
    response_model=UserMeResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("auth_register", max_requests=10, window_seconds=60))],
)
def register(
    payload: RegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    email_provider: EmailProvider = Depends(get_email_provider),
) -> UserMeResponse:
    if settings.is_registration_disabled:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Public registration is currently disabled.",
        )
    return auth_service.register_user(
        db,
        payload=payload,
        settings=settings,
        email_provider=email_provider,
        client_ip=get_client_ip(request),
        request_id=get_request_id(request),
    )


@router.post(
    "/login",
    response_model=AuthTokenResponse,
    dependencies=[Depends(rate_limit("auth_login", max_requests=15, window_seconds=60))],
)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthTokenResponse:
    token_response, raw_refresh = auth_service.login_user(
        db,
        email=payload.email,
        password=payload.password,
        settings=settings,
        user_agent=request.headers.get("User-Agent"),
        client_ip=get_client_ip(request),
        request_id=get_request_id(request),
    )
    _set_auth_cookies(response, raw_refresh, settings)
    return token_response


@router.post(
    "/refresh",
    response_model=AuthTokenResponse,
    dependencies=[Depends(rate_limit("auth_refresh", max_requests=30, window_seconds=60))],
)
def refresh(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthTokenResponse:
    verify_csrf_and_origin(request, settings)
    raw_refresh = request.cookies.get(settings.cookie_refresh_name)
    token_response, new_raw_refresh = auth_service.refresh_session(
        db,
        raw_refresh_token=raw_refresh,
        settings=settings,
        user_agent=request.headers.get("User-Agent"),
        client_ip=get_client_ip(request),
        request_id=get_request_id(request),
    )
    _set_auth_cookies(response, new_raw_refresh, settings)
    return token_response


@router.post("/logout", response_model=MessageResponse)
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MessageResponse:
    verify_csrf_and_origin(request, settings)
    raw_refresh = request.cookies.get(settings.cookie_refresh_name)
    auth_service.logout_user(
        db,
        raw_refresh_token=raw_refresh,
        settings=settings,
        client_ip=get_client_ip(request),
        request_id=get_request_id(request),
    )
    _clear_auth_cookies(response, settings)
    return MessageResponse(message="Signed out successfully.")


@router.post(
    "/verify-email",
    response_model=MessageResponse,
    dependencies=[Depends(rate_limit("auth_verify_email", max_requests=15, window_seconds=60))],
)
def verify_email(
    payload: VerifyEmailRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MessageResponse:
    auth_service.verify_email_token(
        db,
        raw_token=payload.token,
        settings=settings,
        client_ip=get_client_ip(request),
        request_id=get_request_id(request),
    )
    return MessageResponse(message="Email verified successfully.")


@router.post(
    "/resend-verification",
    response_model=MessageResponse,
    dependencies=[Depends(rate_limit("auth_resend_verify", max_requests=5, window_seconds=300))],
)
def resend_verification(
    payload: ResendVerificationRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    email_provider: EmailProvider = Depends(get_email_provider),
) -> MessageResponse:
    auth_service.resend_verification_email(
        db,
        email=payload.email,
        settings=settings,
        email_provider=email_provider,
        client_ip=get_client_ip(request),
    )
    return MessageResponse(
        message="If an unverified account matches that email, a verification link has been sent."
    )


@router.post(
    "/forgot-password",
    response_model=MessageResponse,
    dependencies=[Depends(rate_limit("auth_forgot_password", max_requests=5, window_seconds=300))],
)
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    email_provider: EmailProvider = Depends(get_email_provider),
) -> MessageResponse:
    auth_service.request_password_reset(
        db,
        email=payload.email,
        settings=settings,
        email_provider=email_provider,
        client_ip=get_client_ip(request),
        request_id=get_request_id(request),
    )
    return MessageResponse(
        message="If an account matches that email, a password reset link has been sent."
    )


@router.post(
    "/reset-password",
    response_model=MessageResponse,
    dependencies=[Depends(rate_limit("auth_reset_password", max_requests=10, window_seconds=300))],
)
def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MessageResponse:
    auth_service.reset_password(
        db,
        payload=payload,
        settings=settings,
        client_ip=get_client_ip(request),
        request_id=get_request_id(request),
    )
    return MessageResponse(message="Password has been reset. Please sign in with your new password.")


@router.get("/me", response_model=UserMeResponse)
def get_me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserMeResponse:
    return auth_service.build_user_me(db, current_user)


@router.post("/me/capabilities", response_model=UserMeResponse)
def activate_capability(
    payload: ActivateCapabilityRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> UserMeResponse:
    return auth_service.activate_capability(
        db,
        user=current_user,
        payload=payload,
        settings=settings,
        client_ip=get_client_ip(request),
        request_id=get_request_id(request),
    )


@router.post("/me/deletion-request", response_model=MessageResponse)
def request_account_deletion(
    payload: AccountDeletionRequest,
    request: Request,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> MessageResponse:
    auth_service.request_account_deletion(
        db,
        user=current_user,
        current_password=payload.current_password,
        settings=settings,
        client_ip=get_client_ip(request),
        request_id=get_request_id(request),
    )
    _clear_auth_cookies(response, settings)
    return MessageResponse(
        message="Account deactivated and deletion request recorded according to our retention policy."
    )
