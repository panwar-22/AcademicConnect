import io
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import delete, select

from app.adapters.email import (
    EmailDeliveryError,
    EmailMessage,
    EmailSendResult,
    ResendEmailProvider,
    SMTPEmailProvider,
)
from app.adapters.email_templates import render_email_verification
from app.adapters.malware import ClamAVScanner, DevNoOpMalwareScanner, MalwareScanResult
from app.adapters.storage import LocalPrivateStorageProvider, S3PrivateStorageProvider
from app.core.config import Settings
from app.core.deps import get_email_provider, get_malware_scanner, get_storage_provider
from app.core.rate_limit import rate_limiter
from app.database.session import get_session_factory
from app.main import app
from app.models.audit import AuditLog
from app.models.enums import DocumentScanStatus, EmailOutboxStatus, UserRole
from app.models.expert import ExpertProfile
from app.models.organization import Organization
from app.models.outbox import EmailOutbox
from app.models.user import User, UserRoleGrant
from app.models.verification import VerificationClaim, VerificationDocument
from app.services.email_outbox_service import dispatch_due_outbox

VALID_PDF = b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\n%%EOF\n"


class FailingEmailProvider:
    def send(self, message: EmailMessage) -> EmailSendResult:
        raise EmailDeliveryError("Simulated provider outage")


class SucceedingEmailProvider:
    def __init__(self) -> None:
        self.sent: list[EmailMessage] = []

    def send(self, message: EmailMessage) -> EmailSendResult:
        self.sent.append(message)
        return EmailSendResult(provider="mock", message_id="msg_123")


class InfectedScanner:
    is_operational = True

    def scan_bytes(self, data: bytes, filename: str) -> MalwareScanResult:
        return MalwareScanResult(
            status=DocumentScanStatus.INFECTED.value,
            engine="mock_av",
            signature="Eicar-Test-Signature",
            detail="Detected test virus.",
        )


def test_config_requires_provider_secrets_in_production() -> None:
    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            email_provider="resend",
            resend_api_key="",
            storage_provider="s3",
            s3_bucket="b",
            s3_access_key_id="k",
            s3_secret_access_key="s",
            jwt_secret_key="x" * 40,
            cookie_secure=True,
        )
    with pytest.raises(ValidationError):
        Settings(
            app_env="staging",
            email_provider="smtp",
            smtp_host="",
            storage_provider="s3",
            s3_bucket="b",
            s3_access_key_id="k",
            s3_secret_access_key="s",
            jwt_secret_key="x" * 40,
            cookie_secure=True,
        )
    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            email_provider="resend",
            resend_api_key="re_123",
            storage_provider="s3",
            s3_bucket="",
            s3_access_key_id="k",
            s3_secret_access_key="s",
            jwt_secret_key="x" * 40,
            cookie_secure=True,
        )


def test_resend_adapter_retry_success_and_no_token_leak(caplog: pytest.LogCaptureFixture) -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        assert request.headers["Authorization"] == "Bearer re_test_key"
        assert request.headers["Idempotency-Key"] == "outbox-1"
        if calls == 1:
            return httpx.Response(503, json={"message": "temporary"})
        return httpx.Response(200, json={"id": "re_msg_abc"})

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = ResendEmailProvider(
        api_key="re_test_key",
        from_email="noreply@academicconnect.in",
        http_client=http_client,
    )
    secret_token = "SUPER_SECRET_VERIFY_TOKEN_987654"
    subject, text_body, html_body = render_email_verification(
        "<script>alert(1)</script>",
        f"https://academicconnect.in/verify-email?token={secret_token}",
        24,
    )
    assert "<script>" not in html_body
    assert "&lt;script&gt;" in html_body

    with caplog.at_level(logging.INFO):
        res = provider.send(
            EmailMessage(
                to="user@example.com",
                subject=subject,
                text_body=text_body,
                html_body=html_body,
                template_name="email_verification",
                idempotency_key="outbox-1",
            )
        )
    assert calls == 2
    assert res.message_id == "re_msg_abc"
    assert secret_token not in caplog.text


def test_smtp_adapter_starttls_mocked() -> None:
    with patch("app.adapters.email.smtplib.SMTP") as mock_smtp:
        server = MagicMock()
        mock_smtp.return_value.__enter__.return_value = server
        provider = SMTPEmailProvider(
            host="smtp.example.com",
            port=587,
            from_email="noreply@academicconnect.in",
            username="u",
            password="p",
            use_tls=True,
        )
        res = provider.send(
            EmailMessage(
                to="dest@example.com",
                subject="Hello",
                text_body="Plain body",
                html_body="<p>HTML body</p>",
                template_name="test",
            )
        )
        assert res.provider == "smtp"
        server.starttls.assert_called_once()
        server.login.assert_called_once_with("u", "p")
        server.send_message.assert_called_once()


def test_s3_private_storage_adapter_mocked() -> None:
    fake_s3 = MagicMock()
    fake_s3.get_object.return_value = {"Body": io.BytesIO(VALID_PDF)}
    fake_s3.generate_presigned_url.return_value = "https://r2.example/signed?sig=abc"

    storage = S3PrivateStorageProvider(
        bucket="ac-private-docs",
        region="auto",
        endpoint_url="https://account.r2.cloudflarestorage.com",
        sse_algorithm="AES256",
        s3_client=fake_s3,
    )
    stored = storage.put_private("cv/test123.pdf", VALID_PDF, "application/pdf")
    assert stored.provider == "s3"
    assert stored.size_bytes == len(VALID_PDF)
    put_kwargs = fake_s3.put_object.call_args.kwargs
    assert put_kwargs["Bucket"] == "ac-private-docs"
    assert "ACL" not in put_kwargs  # R2-safe by default
    assert put_kwargs["ServerSideEncryption"] == "AES256"

    url = storage.generate_signed_download_url("cv/test123.pdf", 99999, 'my"file.pdf')
    assert url.startswith("https://")
    presign_kwargs = fake_s3.generate_presigned_url.call_args.kwargs
    assert presign_kwargs["ExpiresIn"] == 900  # capped safely at 15 min
    assert 'attachment; filename="myfile.pdf"' == presign_kwargs["Params"]["ResponseContentDisposition"]

    assert storage.read_private("cv/test123.pdf") == VALID_PDF
    storage.delete("cv/test123.pdf")
    fake_s3.delete_object.assert_called_once_with(Bucket="ac-private-docs", Key="cv/test123.pdf")

    with pytest.raises(ValueError):
        storage.put_private("../evil.pdf", VALID_PDF, "application/pdf")


def test_malware_scanners_never_falsely_mark_clean() -> None:
    noop = DevNoOpMalwareScanner()
    assert noop.is_operational is False
    assert noop.scan_bytes(VALID_PDF, "a.pdf").status == DocumentScanStatus.SKIPPED_DEV.value

    scanner = ClamAVScanner(host="127.0.0.1", port=3310)
    with patch("app.adapters.malware.socket.create_connection") as mock_conn:
        sock = MagicMock()
        sock.recv.side_effect = [b"stream: OK\0", b""]
        mock_conn.return_value.__enter__.return_value = sock
        assert scanner.scan_bytes(VALID_PDF, "a.pdf").status == DocumentScanStatus.CLEAN.value

    with patch("app.adapters.malware.socket.create_connection") as mock_conn:
        sock = MagicMock()
        sock.recv.side_effect = [b"stream: Eicar-Test-Signature FOUND\0", b""]
        mock_conn.return_value.__enter__.return_value = sock
        res = scanner.scan_bytes(VALID_PDF, "eicar.pdf")
        assert res.status == DocumentScanStatus.INFECTED.value
        assert res.signature == "Eicar-Test-Signature"

    with patch("app.adapters.malware.socket.create_connection", side_effect=OSError("refused")):
        err_res = scanner.scan_bytes(VALID_PDF, "a.pdf")
        assert err_res.status == DocumentScanStatus.ERROR.value


def test_outbox_email_failure_does_not_rollback_and_retries(tmp_path: Path) -> None:
    rate_limiter.reset()
    app.dependency_overrides[get_email_provider] = lambda: FailingEmailProvider()
    email = f"outbox_{uuid.uuid4().hex[:10]}@example.com"
    try:
        client = TestClient(app)
        reg = client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Resilient User",
                "email": email,
                "password": "StrongPassword123",
                "initial_role": "EXPERT",
                "accept_terms": True,
                "accept_privacy_policy": True,
            },
        )
        # Registration MUST succeed even though email provider failed!
        assert reg.status_code == 201

        with get_session_factory()() as db:
            row = db.scalar(select(EmailOutbox).where(EmailOutbox.recipient_email == email))
            assert row is not None
            assert row.status == EmailOutboxStatus.FAILED.value
            assert row.attempts == 1
            # Force due now for retry test
            row.next_attempt_at = datetime.now(timezone.utc)
            db.commit()

            good = SucceedingEmailProvider()
            sent, failed = dispatch_due_outbox(db, good)
            assert sent >= 1 and failed == 0
            db.refresh(row)
            assert row.status == EmailOutboxStatus.SENT.value
            assert row.provider_message_id == "msg_123"
    finally:
        app.dependency_overrides.pop(get_email_provider, None)
        with get_session_factory()() as db:
            db.execute(delete(EmailOutbox).where(EmailOutbox.recipient_email == email))
            user = db.scalar(select(User).where(User.email == email))
            if user is not None:
                db.execute(delete(AuditLog).where(AuditLog.actor_user_id == user.id))
                db.delete(user)
            db.commit()


def test_email_verification_gate_admin_docs_malware_block_and_orphan_cleanup(tmp_path: Path) -> None:
    rate_limiter.reset()
    storage = LocalPrivateStorageProvider(str(tmp_path / "private"))
    app.dependency_overrides[get_email_provider] = lambda: SucceedingEmailProvider()
    app.dependency_overrides[get_storage_provider] = lambda: storage
    app.dependency_overrides[get_malware_scanner] = lambda: DevNoOpMalwareScanner()

    client = TestClient(app)
    emails: list[str] = []
    try:
        def make_user(role: str, verified: bool, admin: bool = False):
            em = f"p9_{uuid.uuid4().hex[:10]}@example.com"
            emails.append(em)
            r = client.post(
                "/api/v1/auth/register",
                json={
                    "full_name": "Phase9 User",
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
                if verified:
                    u = db.get(User, uid)
                    u.is_email_verified = True
                if admin:
                    db.add(UserRoleGrant(user_id=uid, role=UserRole.PLATFORM_ADMIN.value))
                db.commit()
            login = client.post("/api/v1/auth/login", json={"email": em, "password": "StrongPassword123"})
            return {"Authorization": f"Bearer {login.json()['access_token']}"}

        h_unverified = make_user("EXPERT", verified=False)
        h_verified = make_user("EXPERT", verified=True)
        h_admin = make_user("EXPERT", verified=True, admin=True)

        # 1. Unverified user CAN log in & hit /me, CANNOT upload docs / apply / invite / claim
        assert client.get("/api/v1/auth/me", headers=h_unverified).status_code == 200
        assert (
            client.post(
                "/api/v1/documents",
                headers=h_unverified,
                data={"purpose": "CV"},
                files={"file": ("cv.pdf", VALID_PDF, "application/pdf")},
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/api/v1/requirements/" + str(uuid.uuid4()) + "/applications",
                headers=h_unverified,
                json={"proposal": "Testing unverified apply blocked."},
            ).status_code
            == 403
        )

        # 2. Verified user uploads CV -> dev scanner marks SKIPPED_DEV (never CLEAN)
        exp = client.post(
            "/api/v1/experts/profile",
            headers=h_verified,
            json={
                "headline": "AI Trainer",
                "qualification": "M.Tech",
                "city": "Indore",
                "state": "Madhya Pradesh",
            },
        ).json()
        up = client.post(
            "/api/v1/documents",
            headers=h_verified,
            data={"purpose": "CV", "expert_profile_id": exp["id"]},
            files={"file": ("cv.pdf", VALID_PDF, "application/pdf")},
        )
        assert up.status_code == 201
        doc_id = up.json()["id"]
        assert up.json()["scan_status"] == DocumentScanStatus.SKIPPED_DEV.value

        # 3. Malware scanner rejects INFECTED uploads
        app.dependency_overrides[get_malware_scanner] = lambda: InfectedScanner()
        bad_up = client.post(
            "/api/v1/documents",
            headers=h_verified,
            data={"purpose": "CV", "expert_profile_id": exp["id"]},
            files={"file": ("infected.pdf", VALID_PDF, "application/pdf")},
        )
        assert bad_up.status_code == 400
        app.dependency_overrides[get_malware_scanner] = lambda: DevNoOpMalwareScanner()

        # 4. Submit claim & verify admin can inspect linked documents + download-url
        claim = client.post(
            "/api/v1/verifications/claims",
            headers=h_verified,
            json={
                "claim_type": "QUALIFICATION",
                "expert_profile_id": exp["id"],
                "document_ids": [doc_id],
            },
        ).json()

        assert (
            client.get(
                f"/api/v1/admin/verifications/{claim['id']}/documents",
                headers=h_verified,
            ).status_code
            == 403
        )
        admin_docs = client.get(
            f"/api/v1/admin/verifications/{claim['id']}/documents",
            headers=h_admin,
        )
        assert admin_docs.status_code == 200
        assert admin_docs.json()[0]["id"] == doc_id

        dl_info = client.get(f"/api/v1/documents/{doc_id}/download-url", headers=h_admin)
        assert dl_info.status_code == 200
        assert dl_info.json()["mode"] == "proxy_stream"

        # 5. Safe orphan cleanup clears profile CV pointer & deletes storage object
        del_res = client.delete(f"/api/v1/documents/{doc_id}", headers=h_verified)
        assert del_res.status_code == 200
        with get_session_factory()() as db:
            db_doc = db.get(VerificationDocument, uuid.UUID(doc_id))
            db_exp = db.get(ExpertProfile, uuid.UUID(exp["id"]))
            assert db_doc is not None and db_doc.deleted_at is not None
            assert db_doc.storage_deleted_at is not None
            assert db_exp is not None and db_exp.cv_document_id is None
    finally:
        for dep in (get_email_provider, get_storage_provider, get_malware_scanner):
            app.dependency_overrides.pop(dep, None)
        with get_session_factory()() as db:
            for em in emails:
                db.execute(delete(EmailOutbox).where(EmailOutbox.recipient_email == em))
                u = db.scalar(select(User).where(User.email == em))
                if u is not None:
                    db.execute(delete(AuditLog).where(AuditLog.actor_user_id == u.id))
                    db.delete(u)
            db.commit()
