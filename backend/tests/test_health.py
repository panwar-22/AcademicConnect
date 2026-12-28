import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings
from app.main import app


def test_health_check() -> None:
    client = TestClient(app)
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["environment"] == "development"
    assert body["registration_enabled"] is True
    assert body["email_enabled"] is True
    assert body["storage_enabled"] is True
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Request-ID"].startswith("req_")


def test_unmatched_route_and_method_not_allowed_use_error_envelope() -> None:
    client = TestClient(app)

    not_found = client.get("/api/v1/does-not-exist-probe")
    assert not_found.status_code == 404
    nf_body = not_found.json()
    assert nf_body["error"]["code"] == "HTTP_404"
    assert nf_body["error"]["message"] == "Not Found"
    assert nf_body["error"]["request_id"].startswith("req_")

    method_not_allowed = client.delete("/api/v1/health")
    assert method_not_allowed.status_code == 405
    mna_body = method_not_allowed.json()
    assert mna_body["error"]["code"] == "HTTP_405"
    assert mna_body["error"]["message"] == "Method Not Allowed"
    assert mna_body["error"]["request_id"].startswith("req_")
    assert "GET" in method_not_allowed.headers.get("allow", "")


def test_production_rejects_console_email_and_local_storage() -> None:
    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            email_provider="console",
            storage_provider="s3",
            jwt_secret_key="x" * 40,
            cookie_secure=True,
        )

    with pytest.raises(ValidationError):
        Settings(
            app_env="staging",
            email_provider="resend",
            storage_provider="local_private",
            jwt_secret_key="x" * 40,
            cookie_secure=True,
        )
