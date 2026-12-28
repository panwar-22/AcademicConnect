import re
import uuid

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.adapters.email import EmailMessage, EmailSendResult
from app.core.deps import get_email_provider
from app.core.rate_limit import rate_limiter
from app.database.session import get_session_factory
from app.main import app
from app.models.audit import AuditLog
from app.models.auth import AuthToken, UserConsent
from app.models.enums import TokenType
from app.models.user import User
from app.core.security import hash_token


class CapturingEmailProvider:
    def __init__(self) -> None:
        self.messages: list[EmailMessage] = []

    def send(self, message: EmailMessage) -> EmailSendResult:
        self.messages.append(message)
        return EmailSendResult(provider="capture", message_id="cap_1")

    def extract_token(self, recipient: str) -> str:
        for message in reversed(self.messages):
            if message.to == recipient:
                match = re.search(r"token=([A-Za-z0-9\-_]+)", message.text_body)
                if match:
                    return match.group(1)
        raise AssertionError(f"No email token found for {recipient}")


@pytest.fixture()
def email_capture() -> CapturingEmailProvider:
    capture = CapturingEmailProvider()
    app.dependency_overrides[get_email_provider] = lambda: capture
    rate_limiter.reset()
    yield capture
    app.dependency_overrides.pop(get_email_provider, None)


@pytest.fixture()
def test_email() -> str:
    email = f"test_{uuid.uuid4().hex[:12]}@example.com"
    yield email
    session_factory = get_session_factory()
    with session_factory() as db:
        user = db.scalar(select(User).where(User.email == email))
        if user is not None:
            db.execute(delete(AuditLog).where(AuditLog.actor_user_id == user.id))
            db.delete(user)
            db.commit()


def _register_payload(email: str, role: str = "EXPERT") -> dict:
    return {
        "full_name": "Dr. Aarav Sharma",
        "email": email,
        "password": "StrongPassword123",
        "initial_role": role,
        "accept_terms": True,
        "accept_privacy_policy": True,
    }


def test_readiness_check_connected() -> None:
    client = TestClient(app)
    res = client.get("/api/v1/health/ready")
    assert res.status_code == 200
    assert res.json() == {"status": "ok", "database": "connected"}


def test_register_rejects_platform_admin_and_missing_consent(
    email_capture: CapturingEmailProvider, test_email: str
) -> None:
    client = TestClient(app)

    admin_res = client.post("/api/v1/auth/register", json=_register_payload(test_email, role="PLATFORM_ADMIN"))
    assert admin_res.status_code == 422

    bad_consent = _register_payload(test_email)
    bad_consent["accept_privacy_policy"] = False
    consent_res = client.post("/api/v1/auth/register", json=bad_consent)
    assert consent_res.status_code == 422


def test_full_auth_lifecycle_multi_capability_and_csrf(
    email_capture: CapturingEmailProvider, test_email: str
) -> None:
    client = TestClient(app)

    # 1. Register
    reg = client.post("/api/v1/auth/register", json=_register_payload(test_email, role="EXPERT"))
    assert reg.status_code == 201
    user_data = reg.json()
    assert user_data["roles"] == ["EXPERT"]
    assert user_data["is_email_verified"] is False
    assert user_data["verification_claims"] == [
        {"claim_type": "EMAIL", "status": "PENDING", "reviewed_at": None}
    ]

    # Duplicate email blocked
    dup = client.post("/api/v1/auth/register", json=_register_payload(test_email))
    assert dup.status_code == 409

    # Verify consents were stored
    with get_session_factory()() as db:
        consents = list(
            db.scalars(
                select(UserConsent).where(UserConsent.user_id == uuid.UUID(user_data["id"]))
            ).all()
        )
        assert {c.consent_type for c in consents} == {"TERMS", "PRIVACY_POLICY"}

    # 2. Verify email (single-use)
    verify_token = email_capture.extract_token(test_email)
    ver = client.post("/api/v1/auth/verify-email", json={"token": verify_token})
    assert ver.status_code == 200
    replay_ver = client.post("/api/v1/auth/verify-email", json={"token": verify_token})
    assert replay_ver.status_code == 400

    # 3. Login with wrong password fails
    bad_login = client.post("/api/v1/auth/login", json={"email": test_email, "password": "WrongPassword1"})
    assert bad_login.status_code == 401

    # 4. Login succeeds & sets HttpOnly refresh + readable CSRF cookies
    login = client.post("/api/v1/auth/login", json={"email": test_email, "password": "StrongPassword123"})
    assert login.status_code == 200
    access_token = login.json()["access_token"]
    assert login.json()["user"]["is_email_verified"] is True
    assert login.json()["user"]["verification_claims"][0]["status"] == "VERIFIED"

    csrf_token = client.cookies.get("ac_csrf_token")
    old_refresh = client.cookies.get("ac_refresh_token")
    assert csrf_token
    assert old_refresh

    headers = {"Authorization": f"Bearer {access_token}"}

    # 5. /me requires auth
    assert client.get("/api/v1/auth/me").status_code == 401
    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == test_email

    # 6. Multi-capability activation on same user account (professor adds INSTITUTION)
    cap_admin = client.post("/api/v1/auth/me/capabilities", json={"role": "PLATFORM_ADMIN"}, headers=headers)
    assert cap_admin.status_code == 422

    cap_inst = client.post("/api/v1/auth/me/capabilities", json={"role": "INSTITUTION"}, headers=headers)
    assert cap_inst.status_code == 200
    assert set(cap_inst.json()["roles"]) == {"EXPERT", "INSTITUTION"}

    # 7. Refresh requires CSRF header
    no_csrf = client.post("/api/v1/auth/refresh", headers={"Origin": "http://localhost:5173"})
    assert no_csrf.status_code == 403

    # Valid refresh rotates token
    refreshed = client.post(
        "/api/v1/auth/refresh",
        headers={"Origin": "http://localhost:5173", "X-CSRF-Token": csrf_token},
    )
    assert refreshed.status_code == 200
    new_csrf = client.cookies.get("ac_csrf_token")
    new_refresh = client.cookies.get("ac_refresh_token")
    assert new_refresh and new_refresh != old_refresh

    # 8. Immediate replay (<10s) hits the multi-tab grace window (409) without revoking family
    reuse_client = TestClient(app)
    reuse_client.cookies.set("ac_refresh_token", old_refresh, path="/api/v1/auth")
    reuse_client.cookies.set("ac_csrf_token", new_csrf, path="/")
    grace_reused = reuse_client.post(
        "/api/v1/auth/refresh",
        headers={"Origin": "http://localhost:5173", "X-CSRF-Token": new_csrf},
    )
    assert grace_reused.status_code == 409

    # Reuse AFTER the 10s grace window revokes the entire family
    with get_session_factory()() as db:
        old_tok_row = db.scalar(
            select(AuthToken).where(
                AuthToken.token_hash == hash_token(old_refresh),
                AuthToken.token_type == TokenType.REFRESH.value,
            )
        )
        assert old_tok_row is not None
        old_tok_row.consumed_at = datetime.now(timezone.utc) - timedelta(seconds=30)
        db.commit()

    reused = reuse_client.post(
        "/api/v1/auth/refresh",
        headers={"Origin": "http://localhost:5173", "X-CSRF-Token": new_csrf},
    )
    assert reused.status_code == 401

    # Even the newer token in the compromised family is now rejected
    after_reuse = client.post(
        "/api/v1/auth/refresh",
        headers={"Origin": "http://localhost:5173", "X-CSRF-Token": new_csrf},
    )
    assert after_reuse.status_code == 401

    # 9. Forgot & reset password revokes active sessions and changes password
    forgot = client.post("/api/v1/auth/forgot-password", json={"email": test_email})
    assert forgot.status_code == 200
    reset_token = email_capture.extract_token(test_email)

    reset = client.post(
        "/api/v1/auth/reset-password",
        json={"token": reset_token, "new_password": "NewStrongPassword456"},
    )
    assert reset.status_code == 200

    assert (
        client.post("/api/v1/auth/login", json={"email": test_email, "password": "StrongPassword123"}).status_code
        == 401
    )
    relogin = client.post(
        "/api/v1/auth/login", json={"email": test_email, "password": "NewStrongPassword456"}
    )
    assert relogin.status_code == 200

    # 10. Logout with CSRF clears cookies
    logout_csrf = client.cookies.get("ac_csrf_token")
    logout = client.post(
        "/api/v1/auth/logout",
        headers={"Origin": "http://localhost:5173", "X-CSRF-Token": logout_csrf},
    )
    assert logout.status_code == 200

    with get_session_factory()() as db:
        actions = set(
            db.scalars(
                select(AuditLog.action).where(AuditLog.actor_user_id == uuid.UUID(user_data["id"]))
            ).all()
        )
        assert {
            "USER_REGISTERED",
            "EMAIL_VERIFIED",
            "LOGIN_FAILED",
            "USER_LOGGED_IN",
            "CAPABILITY_ACTIVATED",
            "REFRESH_TOKEN_REUSE_DETECTED",
            "PASSWORD_RESET_REQUESTED",
            "PASSWORD_RESET_COMPLETED",
            "USER_LOGGED_OUT",
        }.issubset(actions)
