from functools import lru_cache
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

AppEnv = Literal["development", "staging", "production"]
EmailProviderKind = Literal["console", "resend", "smtp"]
StorageProviderKind = Literal["local_private", "s3", "cloudinary_private"]

_DEV_JWT_PLACEHOLDER = "dev-only-change-this-secret-before-staging-or-production-32chars"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_env: AppEnv = "development"
    app_name: str = "AcademicConnect API"
    app_version: str = "0.1.0"
    api_v1_prefix: str = "/api/v1"
    log_level: str = "INFO"

    database_url: str = (
        "postgresql+psycopg://academicconnect:academicconnect_dev_only"
        "@127.0.0.1:5432/academicconnect_dev"
    )

    jwt_secret_key: str = _DEV_JWT_PLACEHOLDER
    jwt_algorithm: str = "HS256"
    jwt_issuer: str = "academicconnect-api"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 14
    email_verify_expire_hours: int = 24
    password_reset_expire_minutes: int = 30
    policy_version: str = "2026-12"

    frontend_base_url: str = "http://localhost:5173"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    cookie_secure: bool = False
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    cookie_refresh_name: str = "ac_refresh_token"
    cookie_csrf_name: str = "ac_csrf_token"

    rate_limit_enabled: bool = True

    email_provider: EmailProviderKind = "console"
    email_from: str = "noreply@academicconnect.in"
    resend_api_key: str = ""

    storage_provider: StorageProviderKind = "local_private"
    local_private_storage_dir: str = "./storage/private"
    s3_bucket: str = ""
    s3_region: str = "ap-south-1"
    s3_endpoint_url: str = ""
    s3_access_key_id: str = ""
    s3_secret_access_key: str = ""
    signed_url_ttl_seconds: int = 300

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_production_like(self) -> bool:
        return self.app_env in ("staging", "production")

    @model_validator(mode="after")
    def validate_production_safety(self) -> "Settings":
        """Fail fast if development-only adapters or weak secrets are used in staging/prod."""
        if self.is_production_like:
            if self.email_provider == "console":
                raise ValueError(
                    "EMAIL_PROVIDER='console' is forbidden in staging/production. "
                    "Configure 'resend' or 'smtp'."
                )
            if self.storage_provider == "local_private":
                raise ValueError(
                    "STORAGE_PROVIDER='local_private' is forbidden in staging/production. "
                    "Configure 's3' or 'cloudinary_private'."
                )
            if self.jwt_secret_key == _DEV_JWT_PLACEHOLDER or len(self.jwt_secret_key) < 32:
                raise ValueError(
                    "JWT_SECRET_KEY must be a strong secret of at least 32 characters "
                    "in staging/production."
                )
            if not self.cookie_secure:
                raise ValueError("COOKIE_SECURE must be true in staging/production.")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
