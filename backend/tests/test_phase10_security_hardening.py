import json
import logging
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import delete, select

from app.adapters.email import EmailMessage, EmailSendResult
from app.adapters.storage import LocalPrivateStorageProvider
from app.core.client_ip import extract_trusted_client_ip
from app.core.config import Settings, get_settings
from app.core.deps import get_email_provider, get_storage_provider
from app.core.errors import register_exception_handlers
from app.core.logging import JsonLogFormatter, redact_sensitive
from app.core.rate_limit import rate_limiter
from app.database.session import get_session_factory
from app.main import app
from app.models.audit import AuditLog
from app.models.enums import DocumentScanStatus, UserRole
from app.models.organization import Organization
from app.models.user import User, UserRoleGrant
from app.models.verification import VerificationDocument

VALID_PDF = b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n%%EOF\n"
STRONG_SECRET = "A9kLm2Pq7Rs4Tv8Wx1Yz6Bc3Df5Gh0Jk"


class NoOpEmail:
    def send(self, message: EmailMessage) -> EmailSendResult:
        return EmailSendResult(provider="noop", message_id="noop")


def _valid_prod_kwargs(**overrides) -> dict:
    base = {
        "app_env": "production",
        "database_url": "postgresql+psycopg://prod_user:realpass@db.neon.tech:5432/ac_prod?sslmode=require",
        "jwt_secret_key": STRONG_SECRET,
        "frontend_base_url": "https://app.academicconnect.in",
        "api_public_url": "https://api.academicconnect.in",
        "cors_origins": "https://app.academicconnect.in",
        "cookie_secure": True,
        "cookie_samesite": "lax",
        "email_provider": "resend",
        "resend_api_key": "re_live_example_key",
        "storage_provider": "s3",
        "s3_bucket": "ac-private-prod",
        "s3_access_key_id": "AKIAREAL",
        "s3_secret_access_key": "SECRETREAL",
    }
    base.update(overrides)
    return base


def test_config_production_hardening_guards() -> None:
    # Valid same-site HTTPS config passes
    assert Settings(**_valid_prod_kwargs()).app_env == "production"

    # HTTP frontend rejected
    with pytest.raises(ValidationError):
        Settings(**_valid_prod_kwargs(frontend_base_url="http://app.academicconnect.in"))

    # HTTP or wildcard CORS rejected
    with pytest.raises(ValidationError):
        Settings(**_valid_prod_kwargs(cors_origins="https://app.academicconnect.in,*"))
    with pytest.raises(ValidationError):
        Settings(**_valid_prod_kwargs(cors_origins="http://app.academicconnect.in"))

    # Localhost / dev DB rejected
    with pytest.raises(ValidationError):
        Settings(**_valid_prod_kwargs(database_url="postgresql+psycopg://u:p@127.0.0.1:5432/prod"))

    # Low-entropy JWT secret rejected
    with pytest.raises(ValidationError):
        Settings(**_valid_prod_kwargs(jwt_secret_key="a" * 40))

    # Cross-site domains require SameSite=none
    with pytest.raises(ValidationError):
        Settings(
            **_valid_prod_kwargs(
                frontend_base_url="https://academicconnect.vercel.app",
                api_public_url="https://api.onrender.com",
                cors_origins="https://academicconnect.vercel.app",
                cookie_samesite="lax",
            )
        )
    # Cross-site with SameSite=none passes
    assert (
        Settings(
            **_valid_prod_kwargs(
                frontend_base_url="https://academicconnect.vercel.app",
                api_public_url="https://api.onrender.com",
                cors_origins="https://academicconnect.vercel.app",
                cookie_samesite="none",
            )
        ).cookie_samesite
        == "none"
    )

    # Unimplemented cloudinary_private storage rejected in staging & production
    for env_name in ("staging", "production"):
        with pytest.raises(ValidationError):
            Settings(**_valid_prod_kwargs(app_env=env_name, storage_provider="cloudinary_private"))

    # Plaintext SMTP, conflicting TLS+SSL flags, and incomplete SMTP auth rejected in prod/staging
    for env_name in ("staging", "production"):
        with pytest.raises(ValidationError):
            Settings(
                **_valid_prod_kwargs(
                    app_env=env_name,
                    email_provider="smtp",
                    smtp_host="smtp.example.com",
                    smtp_use_tls=False,
                    smtp_use_ssl=False,
                )
            )
    with pytest.raises(ValidationError):
        Settings(
            **_valid_prod_kwargs(
                email_provider="smtp",
                smtp_host="smtp.example.com",
                smtp_use_tls=True,
                smtp_use_ssl=True,
            )
        )
    with pytest.raises(ValidationError):
        Settings(
            **_valid_prod_kwargs(
                email_provider="smtp",
                smtp_host="smtp.example.com",
                smtp_use_tls=True,
                smtp_username="mailer",
                smtp_password="",
            )
        )
    # Secure SMTP (STARTTLS or SSL) passes in production
    assert (
        Settings(
            **_valid_prod_kwargs(
                email_provider="smtp",
                smtp_host="smtp.example.com",
                smtp_use_tls=True,
                smtp_use_ssl=False,
                smtp_username="mailer",
                smtp_password="app-password",
            )
        ).email_provider
        == "smtp"
    )
    assert (
        Settings(
            **_valid_prod_kwargs(
                email_provider="smtp",
                smtp_host="smtp.example.com",
                smtp_use_tls=False,
                smtp_use_ssl=True,
            )
        ).smtp_use_ssl
        is True
    )
    # Development mode continues allowing console, local_private, and plaintext SMTP
    dev = Settings(
        app_env="development",
        email_provider="console",
        storage_provider="local_private",
        smtp_use_tls=False,
        smtp_use_ssl=False,
    )
    assert dev.app_env == "development"


def test_outbox_error_redaction_and_cli_logging_format(monkeypatch: pytest.MonkeyPatch) -> None:
    from unittest.mock import MagicMock

    from app.adapters.email import EmailDeliveryError
    from app.cli import cleanup_orphan_documents, process_outbox
    from app.core.logging import configure_logging
    from app.models.outbox import EmailOutbox
    from app.services.email_outbox_service import dispatch_outbox_ids, enqueue_email, sanitize_outbox_error

    leaky = RuntimeError(
        "SMTP fail for victim@example.com via postgresql://admin:SuperPass@db.internal:5432/ac "
        "url=https://app.academicconnect.in/reset?token=RAWRESET "
        "Authorization: Bearer jwt.part.sig api_key=re_secret_123 password=pw999"
    )
    sanitized = sanitize_outbox_error(leaky)
    for forbidden in (
        "victim@example.com",
        "SuperPass",
        "db.internal",
        "RAWRESET",
        "jwt.part.sig",
        "re_secret_123",
        "pw999",
    ):
        assert forbidden not in sanitized
    assert sanitized.startswith("RuntimeError:")
    assert "[EMAIL]" in sanitized
    assert "[URI]" in sanitized

    # Concise diagnostic provider errors stay readable
    diag = sanitize_outbox_error(
        EmailDeliveryError("Resend rejected email (status=422, template=password_reset).")
    )
    assert diag == "EmailDeliveryError: Resend rejected email (status=422, template=password_reset)."

    # Verify dispatch_outbox_ids stores sanitized last_error in DB
    class LeakyEmailProvider:
        def send(self, message: EmailMessage) -> EmailSendResult:
            raise leaky

    with get_session_factory()() as db:
        row = enqueue_email(
            db,
            to="redaction_test@example.com",
            subject="Test",
            text_body="body",
            template_name="test_redact",
        )
        outbox_id = row.id
        db.commit()
        try:
            sent, failed = dispatch_outbox_ids(db, [outbox_id], LeakyEmailProvider())
            assert (sent, failed) == (0, 1)
            refreshed = db.get(EmailOutbox, outbox_id)
            assert refreshed is not None and refreshed.last_error is not None
            assert "SuperPass" not in refreshed.last_error
            assert "victim@example.com" not in refreshed.last_error
            assert "RAWRESET" not in refreshed.last_error
            assert "RuntimeError:" in refreshed.last_error
        finally:
            db.execute(delete(EmailOutbox).where(EmailOutbox.id == outbox_id))
            db.commit()

    # Verify CLI entry points pass settings.log_format to configure_logging
    fake_settings = Settings(log_level="WARNING", log_format="json")
    for mod, extra_patch in (
        (process_outbox, ("build_email_provider", lambda _s: NoOpEmail())),
        (cleanup_orphan_documents, ("build_storage_provider", lambda _s: MagicMock())),
    ):
        captured: list[tuple[str, str]] = []
        monkeypatch.setattr(mod, "get_settings", lambda: fake_settings)
        monkeypatch.setattr(
            mod,
            "configure_logging",
            lambda level, fmt="text", _c=captured: _c.append((level, fmt)),
        )
        monkeypatch.setattr(mod, extra_patch[0], extra_patch[1])
        if mod is process_outbox:
            monkeypatch.setattr(mod, "dispatch_due_outbox", lambda _db, _p: (0, 0))
        else:
            mock_db = MagicMock()
            mock_db.__enter__.return_value.scalars.return_value.all.return_value = []
            monkeypatch.setattr(mod, "get_session_factory", lambda: (lambda: mock_db))
        mod.main()
        assert captured == [("WARNING", "json")]

    # Confirm both text and json logging modes initialize cleanly
    configure_logging("INFO", "json")
    assert isinstance(logging.getLogger().handlers[0].formatter, JsonLogFormatter)
    configure_logging("INFO", "text")
    assert not isinstance(logging.getLogger().handlers[0].formatter, JsonLogFormatter)


def test_structured_logging_redaction_and_unhandled_500_logging(caplog: pytest.LogCaptureFixture) -> None:
    raw = "Authorization: Bearer abc.def.ghi token=SECRET123 password=myPass api_key=re_999"
    redacted = redact_sensitive(raw)
    assert "abc.def.ghi" not in redacted
    assert "SECRET123" not in redacted
    assert "myPass" not in redacted
    assert "re_999" not in redacted

    record = logging.LogRecord("app.test", logging.ERROR, __file__, 1, "Failed token=TOPSECRET", (), None)
    record.request_id = "req_test123"
    formatted = json.loads(JsonLogFormatter().format(record))
    assert formatted["request_id"] == "req_test123"
    assert "TOPSECRET" not in formatted["message"]

    mini = FastAPI()
    register_exception_handlers(mini)

    @mini.middleware("http")
    async def req_id(request, call_next):
        request.state.request_id = "req_boom"
        return await call_next(request)

    @mini.get("/boom")
    def boom():
        raise RuntimeError("secret_internal_db_string")

    with caplog.at_level(logging.ERROR):
        resp = TestClient(mini, raise_server_exceptions=False).get("/boom")
    assert resp.status_code == 500
    assert "secret_internal_db_string" not in resp.text
    assert resp.json()["error"]["request_id"] == "req_boom"
    assert "req_boom" in caplog.text


def test_trusted_proxy_ip_extraction_never_trusts_spoofed_headers() -> None:
    req = SimpleNamespace(
        client=SimpleNamespace(host="203.0.113.50"),
        headers={"X-Forwarded-For": "1.2.3.4"},
    )
    # Untrusted peer cannot spoof client IP
    assert extract_trusted_client_ip(req, Settings(trusted_proxy_ips="10.0.0.0/8")) == "203.0.113.50"

    # Trusted proxy yields real client IP walking right-to-left
    proxied = SimpleNamespace(
        client=SimpleNamespace(host="10.0.0.5"),
        headers={"X-Forwarded-For": "99.88.77.66, 198.51.100.20, 10.0.0.2"},
    )
    assert extract_trusted_client_ip(proxied, Settings(trusted_proxy_ips="10.0.0.0/8")) == "198.51.100.20"


def test_security_headers_present() -> None:
    resp = TestClient(app).get("/api/v1/health")
    assert resp.status_code == 200
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert resp.headers["X-Frame-Options"] == "DENY"
    assert resp.headers["Permissions-Policy"] == "camera=(), microphone=(), geolocation=()"
    assert "default-src 'none'" in resp.headers["Content-Security-Policy"]


def test_org_admin_claims_draft_preview_pending_scan_gate_and_jobs_summary(tmp_path: Path) -> None:
    storage = LocalPrivateStorageProvider(str(tmp_path / "private"))
    app.dependency_overrides[get_email_provider] = lambda: NoOpEmail()
    app.dependency_overrides[get_storage_provider] = lambda: storage
    rate_limiter.reset()

    client = TestClient(app)
    emails: list[str] = []
    try:
        def make_user(role: str, admin: bool = False):
            em = f"p10_{uuid.uuid4().hex[:10]}@example.com"
            emails.append(em)
            r = client.post(
                "/api/v1/auth/register",
                json={
                    "full_name": "Phase10 User",
                    "email": em,
                    "password": "StrongPassword123",
                    "initial_role": role,
                    "accept_terms": True,
                    "accept_privacy_policy": True,
                },
            )
            assert r.status_code == 201
            uid = uuid.UUID(r.json()["id"])
            with get_session_factory()() as db:
                u = db.get(User, uid)
                u.is_email_verified = True
                if admin:
                    db.add(UserRoleGrant(user_id=uid, role=UserRole.PLATFORM_ADMIN.value))
                db.commit()
            login = client.post("/api/v1/auth/login", json={"email": em, "password": "StrongPassword123"})
            return em, {"Authorization": f"Bearer {login.json()['access_token']}"}

        e_owner, h_owner = make_user("INSTITUTION")
        e_admin_m, h_admin_m = make_user("INSTITUTION")
        e_member, h_member = make_user("EXPERT")
        e_outsider, h_outsider = make_user("EXPERT")
        _, h_plat_admin = make_user("EXPERT", admin=True)

        # Create org & add ADMIN + MEMBER
        org = client.post(
            "/api/v1/organizations",
            headers=h_owner,
            json={
                "org_kind": "INSTITUTION",
                "org_type": "University",
                "name": "Hardening University",
                "city": "Bhopal",
                "state": "Madhya Pradesh",
            },
        ).json()
        client.post(
            f"/api/v1/organizations/{org['id']}/members",
            headers=h_owner,
            json={"email": e_admin_m, "member_role": "ADMIN"},
        )
        client.post(
            f"/api/v1/organizations/{org['id']}/members",
            headers=h_owner,
            json={"email": e_member, "member_role": "MEMBER"},
        )

        # Submit org verification claim
        doc = client.post(
            "/api/v1/documents",
            headers=h_owner,
            data={"purpose": "INSTITUTION_REG", "organization_id": org["id"]},
            files={"file": ("reg.pdf", VALID_PDF, "application/pdf")},
        ).json()
        claim = client.post(
            "/api/v1/verifications/claims",
            headers=h_owner,
            json={
                "claim_type": "INSTITUTION",
                "organization_id": org["id"],
                "document_ids": [doc["id"]],
            },
        ).json()

        # Org ADMIN CAN see org claim; MEMBER & outsider CANNOT
        admin_claims = client.get("/api/v1/verifications/me", headers=h_admin_m).json()
        assert any(c["id"] == claim["id"] for c in admin_claims)
        member_claims = client.get("/api/v1/verifications/me", headers=h_member).json()
        assert not any(c["id"] == claim["id"] for c in member_claims)
        outsider_claims = client.get("/api/v1/verifications/me", headers=h_outsider).json()
        assert not any(c["id"] == claim["id"] for c in outsider_claims)

        # Org OWNER & ADMIN can preview own DRAFT requirement; outsider/anon get 404
        cat_id = client.get("/api/v1/categories").json()[0]["id"]
        draft = client.post(
            "/api/v1/requirements",
            headers=h_owner,
            json={
                "organization_id": org["id"],
                "category_id": cat_id,
                "title": "Private Draft Workshop",
                "subject": "Security",
                "description": "Internal draft visible only to authorized org members.",
                "city": "Bhopal",
                "state": "Madhya Pradesh",
                "status": "DRAFT",
            },
        ).json()
        assert client.get(f"/api/v1/requirements/{draft['id']}", headers=h_owner).status_code == 200
        assert client.get(f"/api/v1/requirements/{draft['id']}", headers=h_admin_m).status_code == 200
        assert client.get(f"/api/v1/requirements/{draft['id']}", headers=h_outsider).status_code == 404
        assert client.get(f"/api/v1/requirements/{draft['id']}").status_code == 404

        # PENDING malware scan blocked when clean scan is enforced
        with get_session_factory()() as db:
            db_doc = db.get(VerificationDocument, uuid.UUID(doc["id"]))
            db_doc.scan_status = DocumentScanStatus.PENDING.value
            db.commit()

        strict_settings = Settings(require_clean_scan_for_downloads=True)
        app.dependency_overrides[get_settings] = lambda: strict_settings
        try:
            assert client.get(f"/api/v1/documents/{doc['id']}/download", headers=h_owner).status_code == 403
            assert (
                client.get(f"/api/v1/documents/{doc['id']}/download-url", headers=h_owner).status_code
                == 403
            )
            assert (
                client.post(
                    "/api/v1/verifications/claims",
                    headers=h_owner,
                    json={
                        "claim_type": "INSTITUTION",
                        "organization_id": org["id"],
                        "document_ids": [doc["id"]],
                    },
                ).status_code
                == 403
            )
        finally:
            app.dependency_overrides.pop(get_settings, None)

        # Admin job observability endpoint works & denies non-admins
        assert client.get("/api/v1/admin/jobs/summary", headers=h_outsider).status_code == 403
        summary = client.get("/api/v1/admin/jobs/summary", headers=h_plat_admin)
        assert summary.status_code == 200
        assert "email_outbox" in summary.json()
        assert "pending_orphan_deletes" in summary.json()
    finally:
        for dep in (get_email_provider, get_storage_provider, get_settings):
            app.dependency_overrides.pop(dep, None)
        with get_session_factory()() as db:
            for em in emails:
                u = db.scalar(select(User).where(User.email == em))
                if u is not None:
                    db.execute(delete(Organization).where(Organization.created_by_user_id == u.id))
                    db.execute(delete(AuditLog).where(AuditLog.actor_user_id == u.id))
                    db.delete(u)
            db.commit()
