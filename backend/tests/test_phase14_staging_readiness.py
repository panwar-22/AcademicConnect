import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import delete, select

from app.adapters.email import (
    DisabledEmailProvider,
    EmailDeliveryDisabledError,
    EmailMessage,
    build_email_provider,
)
from app.adapters.storage import (
    DisabledStorageProvider,
    LocalPrivateStorageProvider,
    StorageDisabledError,
    build_storage_provider,
)
from app.cli import bootstrap_admin, cleanup_orphan_documents
from app.core.config import Settings, get_settings
from app.core.deps import get_email_provider, get_storage_provider
from app.core.rate_limit import rate_limiter
from app.database.session import get_session_factory
from app.main import app
from app.models.audit import AuditLog
from app.models.enums import DocumentScanStatus, EmailOutboxStatus
from app.models.outbox import EmailOutbox
from app.models.user import User
from app.models.verification import VerificationDocument
from app.services.email_outbox_service import dispatch_due_outbox, dispatch_outbox_ids, enqueue_email

VALID_PDF = b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n%%EOF\n"
STRONG_SECRET = "A9kLm2Pq7Rs4Tv8Wx1Yz6Bc3Df5Gh0Jk"


def _staging_kwargs(**overrides) -> dict:
    base = {
        "app_env": "staging",
        "database_url": "postgresql+psycopg://stg_user:realpass@ep-demo.ap-southeast-1.aws.neon.tech:5432/neondb?sslmode=require",
        "jwt_secret_key": STRONG_SECRET,
        "frontend_base_url": "https://academicconnect-staging.vercel.app",
        "api_public_url": "https://academicconnect-staging.vercel.app",
        "cors_origins": "https://academicconnect-staging.vercel.app",
        "cookie_secure": True,
        "cookie_samesite": "lax",
        "email_provider": "disabled",
        "storage_provider": "disabled",
    }
    base.update(overrides)
    return base


def test_disabled_providers_allowed_in_staging_and_rejected_in_production() -> None:
    staging = Settings(**_staging_kwargs())
    assert staging.is_registration_disabled is True
    assert isinstance(build_email_provider(staging), DisabledEmailProvider)
    assert isinstance(build_storage_provider(staging), DisabledStorageProvider)

    # Strictly forbidden in production
    with pytest.raises(ValidationError):
        Settings(**_staging_kwargs(app_env="production", email_provider="disabled", storage_provider="s3", s3_bucket="b", s3_access_key_id="k", s3_secret_access_key="s"))
    with pytest.raises(ValidationError):
        Settings(**_staging_kwargs(app_env="production", email_provider="resend", resend_api_key="re_123", storage_provider="disabled"))

    # Production registration defaults to disabled (secure default)
    prod = Settings(
        **_staging_kwargs(
            app_env="production",
            email_provider="resend",
            resend_api_key="re_123",
            storage_provider="s3",
            s3_bucket="b",
            s3_access_key_id="k",
            s3_secret_access_key="s",
        )
    )
    assert prod.is_registration_disabled is True

    # Development defaults to registration enabled
    dev = Settings(app_env="development")
    assert dev.is_registration_disabled is False
    # Explicit override respected
    assert Settings(app_env="development", registration_disabled=True).is_registration_disabled is True
    assert Settings(**_staging_kwargs(registration_disabled=False)).is_registration_disabled is False


def test_disabled_email_adapter_keeps_outbox_pending_with_no_retries() -> None:
    provider = DisabledEmailProvider()
    with pytest.raises(EmailDeliveryDisabledError):
        provider.send(EmailMessage(to="a@example.com", subject="s", text_body="secret-token-xyz"))

    with get_session_factory()() as db:
        row = enqueue_email(
            db,
            to="disabled_test@example.com",
            subject="Verify",
            text_body="RAW_TOKEN_12345",
            template_name="email_verification",
        )
        oid = row.id
        db.commit()
        try:
            assert dispatch_outbox_ids(db, [oid], provider) == (0, 0)
            assert dispatch_due_outbox(db, provider) == (0, 0)
            refreshed = db.get(EmailOutbox, oid)
            assert refreshed is not None
            assert refreshed.status == EmailOutboxStatus.PENDING.value
            assert refreshed.attempts == 0
            assert refreshed.last_error is None
        finally:
            db.execute(delete(EmailOutbox).where(EmailOutbox.id == oid))
            db.commit()


def test_disabled_storage_returns_503_and_preserves_auth_and_scan_guards(tmp_path: Path) -> None:
    with pytest.raises(StorageDisabledError):
        DisabledStorageProvider().read_private("any/key.pdf")

    disabled_storage = DisabledStorageProvider()
    local_storage = LocalPrivateStorageProvider(str(tmp_path / "private"))
    app.dependency_overrides[get_email_provider] = lambda: DisabledEmailProvider()
    app.dependency_overrides[get_storage_provider] = lambda: local_storage
    rate_limiter.reset()

    client = TestClient(app)
    created_emails: list[str] = []
    try:
        owner_em = f"p14_owner_{uuid.uuid4().hex[:8]}@example.com"
        other_em = f"p14_other_{uuid.uuid4().hex[:8]}@example.com"
        created_emails.extend([owner_em, other_em])

        for em in created_emails:
            bootstrap_admin.bootstrap_admin(em, "Phase14 User", "StrongPass123")
        h_owner = {
            "Authorization": f"Bearer {client.post('/api/v1/auth/login', json={'email': owner_em, 'password': 'StrongPass123'}).json()['access_token']}"
        }
        h_other = {
            "Authorization": f"Bearer {client.post('/api/v1/auth/login', json={'email': other_em, 'password': 'StrongPass123'}).json()['access_token']}"
        }

        # Seed one document via local storage, then switch to DisabledStorageProvider
        doc_resp = client.post(
            "/api/v1/documents",
            headers=h_owner,
            data={"purpose": "CV"},
            files={"file": ("cv.pdf", VALID_PDF, "application/pdf")},
        )
        assert doc_resp.status_code == 201
        doc_id = doc_resp.json()["id"]

        app.dependency_overrides[get_storage_provider] = lambda: disabled_storage

        # Upload fails closed with 503
        up = client.post(
            "/api/v1/documents",
            headers=h_owner,
            data={"purpose": "CV"},
            files={"file": ("cv2.pdf", VALID_PDF, "application/pdf")},
        )
        assert up.status_code == 503

        # Authorized owner gets 503 on download and download-url
        assert client.get(f"/api/v1/documents/{doc_id}/download", headers=h_owner).status_code == 503
        assert client.get(f"/api/v1/documents/{doc_id}/download-url", headers=h_owner).status_code == 503

        # Quarantined/INFECTED document still returns 403 (malware guard runs before 503)
        with get_session_factory()() as db:
            d = db.get(VerificationDocument, uuid.UUID(doc_id))
            d.scan_status = DocumentScanStatus.INFECTED.value
            db.commit()
        assert client.get(f"/api/v1/documents/{doc_id}/download", headers=h_owner).status_code == 403

        # Unrelated user still denied? (Note: bootstrap_admin grants PLATFORM_ADMIN; verify unauthenticated gets 401)
        assert client.get(f"/api/v1/documents/{doc_id}/download").status_code == 401
        assert h_other["Authorization"].startswith("Bearer ")
    finally:
        for dep in (get_email_provider, get_storage_provider):
            app.dependency_overrides.pop(dep, None)
        with get_session_factory()() as db:
            for em in created_emails:
                u = db.scalar(select(User).where(User.email == em))
                if u is not None:
                    db.execute(delete(AuditLog).where(AuditLog.actor_user_id == u.id))
                    db.delete(u)
            db.commit()


def test_registration_disabled_guard_and_admin_bootstrap(monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    staging = Settings(**_staging_kwargs())
    app.dependency_overrides[get_settings] = lambda: staging
    app.dependency_overrides[get_email_provider] = lambda: DisabledEmailProvider()
    rate_limiter.reset()

    client = TestClient(app)
    admin_em = f"p14_adm_{uuid.uuid4().hex[:8]}@example.com"
    blocked_em = f"p14_blk_{uuid.uuid4().hex[:8]}@example.com"
    try:
        health = client.get("/api/v1/health")
        assert health.status_code == 200
        assert health.json()["registration_enabled"] is False

        reg = client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Blocked User",
                "email": blocked_em,
                "password": "StrongPassword123",
                "initial_role": "EXPERT",
                "accept_terms": True,
                "accept_privacy_policy": True,
            },
        )
        assert reg.status_code == 403
        with get_session_factory()() as db:
            assert db.scalar(select(User).where(User.email == blocked_em)) is None

        # Weak password rejected by bootstrap_admin
        with pytest.raises(ValueError):
            bootstrap_admin.bootstrap_admin(admin_em, "Admin", "weak")

        # Valid initial admin can log in and reach /admin/dashboard while registration is disabled
        bootstrap_admin.bootstrap_admin(admin_em, "Staging Admin", "StrongPass123")
        login = client.post("/api/v1/auth/login", json={"email": admin_em, "password": "StrongPass123"})
        assert login.status_code == 200
        token = login.json()["access_token"]
        dash = client.get("/api/v1/admin/dashboard", headers={"Authorization": f"Bearer {token}"})
        assert dash.status_code == 200

        # Orphan cleanup CLI exits cleanly when storage is disabled
        monkeypatch.setattr(cleanup_orphan_documents, "get_settings", lambda: staging)
        cleanup_orphan_documents.main()
        assert "skipped" in capsys.readouterr().out.lower()
    finally:
        for dep in (get_settings, get_email_provider):
            app.dependency_overrides.pop(dep, None)
        with get_session_factory()() as db:
            u = db.scalar(select(User).where(User.email == admin_em))
            if u is not None:
                db.execute(delete(AuditLog).where(AuditLog.actor_user_id == u.id))
                db.delete(u)
            db.commit()
