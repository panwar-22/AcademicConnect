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
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Request-ID"].startswith("req_")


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
