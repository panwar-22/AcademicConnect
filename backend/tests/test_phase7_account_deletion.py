import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.adapters.email import EmailMessage, EmailSendResult
from app.core.deps import get_email_provider
from app.core.rate_limit import rate_limiter
from app.database.session import get_session_factory
from app.main import app
from app.models.audit import AuditLog
from app.models.user import User


class NoOpEmail:
    def send(self, message: EmailMessage) -> EmailSendResult:
        return EmailSendResult(provider="noop", message_id="noop")


@pytest.fixture(autouse=True)
def _deps():
    app.dependency_overrides[get_email_provider] = lambda: NoOpEmail()
    rate_limiter.reset()
    yield
    app.dependency_overrides.pop(get_email_provider, None)


def test_account_deletion_request_requires_password_and_revokes_sessions() -> None:
    client = TestClient(app)
    email = f"p7_{uuid.uuid4().hex[:10]}@example.com"
    try:
        reg = client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Privacy Test User",
                "email": email,
                "password": "StrongPassword123",
                "initial_role": "EXPERT",
                "accept_terms": True,
                "accept_privacy_policy": True,
            },
        )
        assert reg.status_code == 201
        login = client.post("/api/v1/auth/login", json={"email": email, "password": "StrongPassword123"})
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        csrf = client.cookies.get("ac_csrf_token") or ""
        saved_refresh = client.cookies.get("ac_refresh_token") or ""

        # Missing confirmation rejected
        assert (
            client.post(
                "/api/v1/auth/me/deletion-request",
                headers=headers,
                json={"current_password": "StrongPassword123", "confirm_deletion": False},
            ).status_code
            == 422
        )

        # Wrong password rejected
        assert (
            client.post(
                "/api/v1/auth/me/deletion-request",
                headers=headers,
                json={"current_password": "WrongPassword1", "confirm_deletion": True},
            ).status_code
            == 401
        )

        # Valid deletion request succeeds, blocks /me & refresh, logs audit event
        ok = client.post(
            "/api/v1/auth/me/deletion-request",
            headers=headers,
            json={"current_password": "StrongPassword123", "confirm_deletion": True},
        )
        assert ok.status_code == 200
        assert client.get("/api/v1/auth/me", headers=headers).status_code == 401
        # Replay the previously captured refresh token — server-side DB row must be revoked (401).
        replay = TestClient(app)
        replay.cookies.set("ac_refresh_token", saved_refresh, path="/api/v1/auth")
        replay.cookies.set("ac_csrf_token", csrf, path="/")
        assert (
            replay.post(
                "/api/v1/auth/refresh",
                headers={"Origin": "http://localhost:5173", "X-CSRF-Token": csrf},
            ).status_code
            == 401
        )

        with get_session_factory()() as db:
            user = db.scalar(select(User).where(User.email == email))
            assert user is not None
            assert user.deletion_requested_at is not None
            assert user.is_active is False
            actions = set(
                db.scalars(select(AuditLog.action).where(AuditLog.actor_user_id == user.id)).all()
            )
            assert "ACCOUNT_DELETION_REQUESTED" in actions
    finally:
        with get_session_factory()() as db:
            user = db.scalar(select(User).where(User.email == email))
            if user is not None:
                db.execute(delete(AuditLog).where(AuditLog.actor_user_id == user.id))
                db.delete(user)
                db.commit()
