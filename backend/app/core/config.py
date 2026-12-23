from functools import lru_cache
from typing import Literal
from urllib.parse import urlparse

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

AppEnv = Literal["development", "staging", "production"]
EmailProviderKind = Literal["console", "resend", "smtp", "disabled"]
StorageProviderKind = Literal["local_private", "s3", "cloudinary_private", "disabled"]
MalwareScannerKind = Literal["noop_dev", "clamav"]
LogFormatKind = Literal["text", "json"]

_DEV_JWT_PLACEHOLDER = "dev-only-change-this-secret-before-staging-or-production-32chars"
_DEV_DB_DEFAULT = (
    "postgresql+psycopg://academicconnect:academicconnect_dev_only"
    "@127.0.0.1:5432/academicconnect_dev"
)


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
    log_format: LogFormatKind = "text"

    database_url: str = _DEV_DB_DEFAULT
    db_pool_size: int = 5
    db_max_overflow: int = 10
    db_pool_timeout_seconds: int = 30
    db_pool_recycle_seconds: int = 1800
    db_statement_timeout_ms: int = 15000

    jwt_secret_key: str = _DEV_JWT_PLACEHOLDER
    jwt_algorithm: str = "HS256"
    jwt_issuer: str = "academicconnect-api"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 14
    email_verify_expire_hours: int = 24
    password_reset_expire_minutes: int = 30
    policy_version: str = "2026-12"

    frontend_base_url: str = "http://localhost:5173"
    api_public_url: str = ""
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    trusted_proxy_ips: str = ""

    cookie_secure: bool = False
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    cookie_refresh_name: str = "ac_refresh_token"
    cookie_csrf_name: str = "ac_csrf_token"

    rate_limit_enabled: bool = True
    registration_disabled: bool | None = None
    email_verification_required_for_sensitive_actions: bool = True
    require_clean_scan_for_downloads: bool = False

    email_provider: EmailProviderKind = "console"
    email_from: str = "noreply@academicconnect.in"
    email_from_name: str = "AcademicConnect"
    resend_api_key: str = ""
    resend_timeout_seconds: float = 10.0
    email_outbox_max_attempts: int = 5
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_use_tls: bool = True
    smtp_use_ssl: bool = False
    smtp_timeout_seconds: float = 10.0

    storage_provider: StorageProviderKind = "local_private"
    local_private_storage_dir: str = "./storage/private"
    s3_bucket: str = ""
    s3_region: str = "ap-south-1"
    s3_endpoint_url: str = ""
    s3_access_key_id: str = ""
    s3_secret_access_key: str = ""
    s3_force_path_style: bool = False
    s3_use_acl_private: bool = False
    s3_sse_algorithm: str = ""
    signed_url_ttl_seconds: int = 300

    malware_scanner_provider: MalwareScannerKind = "noop_dev"
    clamav_host: str = ""
    clamav_port: int = 3310
    clamav_timeout_seconds: float = 15.0

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def trusted_proxy_ip_list(self) -> list[str]:
        return [ip.strip() for ip in self.trusted_proxy_ips.split(",") if ip.strip()]

    @property
    def is_production_like(self) -> bool:
        return self.app_env in ("staging", "production")

    @property
    def is_registration_disabled(self) -> bool:
        if self.registration_disabled is not None:
            return self.registration_disabled
        # Secure-by-default: disable public registration in staging and production
        # unless explicitly enabled (REGISTRATION_DISABLED=false).
        return self.app_env in ("staging", "production")

    @property
    def enforces_clean_scan(self) -> bool:
        return self.is_production_like or self.require_clean_scan_for_downloads

    @staticmethod
    def _registrable_site(url: str) -> str:
        host = (urlparse(url).hostname or "").lower()
        parts = host.split(".")
        return ".".join(parts[-2:]) if len(parts) >= 2 else host

    @model_validator(mode="after")
    def validate_production_safety(self) -> "Settings":
        """Fail fast if development-only adapters, weak secrets, or unsafe URLs are used in staging/prod."""
        if self.is_production_like:
            if self.app_env == "production":
                if self.email_provider == "disabled":
                    raise ValueError(
                        "EMAIL_PROVIDER='disabled' is forbidden in production. "
                        "Configure 'resend' or 'smtp'."
                    )
                if self.storage_provider == "disabled":
                    raise ValueError(
                        "STORAGE_PROVIDER='disabled' is forbidden in production. "
                        "Configure 's3' (AWS S3 / Cloudflare R2 / MinIO)."
                    )
            if self.email_provider == "console":
                raise ValueError(
                    "EMAIL_PROVIDER='console' is forbidden in staging/production. "
                    "Configure 'resend' or 'smtp'."
                )
            if self.storage_provider in ("local_private", "cloudinary_private"):
                raise ValueError(
                    f"STORAGE_PROVIDER='{self.storage_provider}' is not supported in staging/production. "
                    "Configure 's3' (AWS S3 / Cloudflare R2 / MinIO)."
                )
            if (
                self.jwt_secret_key == _DEV_JWT_PLACEHOLDER
                or len(self.jwt_secret_key) < 32
                or len(set(self.jwt_secret_key)) < 12
            ):
                raise ValueError(
                    "JWT_SECRET_KEY must be a cryptographically random secret of at least 32 characters "
                    "with sufficient entropy in staging/production."
                )
            if not self.cookie_secure:
                raise ValueError("COOKIE_SECURE must be true in staging/production.")

            # Database URL checks
            db_parsed = urlparse(self.database_url)
            if not db_parsed.scheme.startswith("postgresql"):
                raise ValueError("DATABASE_URL must use a PostgreSQL scheme in staging/production.")
            if (
                self.database_url == _DEV_DB_DEFAULT
                or "academicconnect_dev_only" in self.database_url
                or db_parsed.hostname in ("localhost", "127.0.0.1", None)
            ):
                raise ValueError(
                    "DATABASE_URL must point to a non-local managed PostgreSQL instance with real credentials."
                )

            # HTTPS & CORS checks
            fe_parsed = urlparse(self.frontend_base_url)
            if fe_parsed.scheme != "https" or not fe_parsed.netloc:
                raise ValueError("FRONTEND_BASE_URL must use HTTPS in staging/production.")
            origins = self.cors_origin_list
            if not origins:
                raise ValueError("CORS_ORIGINS must not be empty in staging/production.")
            for origin in origins:
                if "*" in origin:
                    raise ValueError("Wildcard CORS origins are forbidden in staging/production.")
                o_parsed = urlparse(origin)
                if o_parsed.scheme != "https" or not o_parsed.netloc:
                    raise ValueError(f"CORS origin '{origin}' must use HTTPS in staging/production.")

            # Cross-site cookie SameSite check
            if self.api_public_url.strip():
                api_parsed = urlparse(self.api_public_url)
                if api_parsed.scheme != "https" or not api_parsed.netloc:
                    raise ValueError("API_PUBLIC_URL must use HTTPS in staging/production.")
                if (
                    self._registrable_site(self.frontend_base_url)
                    != self._registrable_site(self.api_public_url)
                    and self.cookie_samesite != "none"
                ):
                    raise ValueError(
                        "COOKIE_SAMESITE must be 'none' (with COOKIE_SECURE=true) when FRONTEND_BASE_URL "
                        "and API_PUBLIC_URL are on different registrable domains."
                    )

            if self.email_provider == "resend" and not self.resend_api_key.strip():
                raise ValueError("RESEND_API_KEY is required when EMAIL_PROVIDER='resend'.")
            if self.email_provider == "smtp":
                if not self.smtp_host.strip():
                    raise ValueError("SMTP_HOST is required when EMAIL_PROVIDER='smtp'.")
                if self.smtp_use_tls and self.smtp_use_ssl:
                    raise ValueError(
                        "Configure either SMTP_USE_TLS or SMTP_USE_SSL, not both."
                    )
                if not (self.smtp_use_tls or self.smtp_use_ssl):
                    raise ValueError(
                        "Plaintext SMTP is forbidden in staging/production. "
                        "Enable SMTP_USE_TLS=true (STARTTLS) or SMTP_USE_SSL=true."
                    )
                if bool(self.smtp_username.strip()) != bool(self.smtp_password.strip()):
                    raise ValueError(
                        "Both SMTP_USERNAME and SMTP_PASSWORD must be provided together."
                    )
            if self.storage_provider == "s3":
                missing = [
                    name
                    for name, val in (
                        ("S3_BUCKET", self.s3_bucket),
                        ("S3_ACCESS_KEY_ID", self.s3_access_key_id),
                        ("S3_SECRET_ACCESS_KEY", self.s3_secret_access_key),
                    )
                    if not val.strip()
                ]
                if missing:
                    raise ValueError(
                        f"Missing required S3 configuration in {self.app_env}: {', '.join(missing)}."
                    )
            if self.signed_url_ttl_seconds < 30 or self.signed_url_ttl_seconds > 900:
                raise ValueError("SIGNED_URL_TTL_SECONDS must be between 30 and 900 seconds.")
        if self.malware_scanner_provider == "clamav" and not self.clamav_host.strip():
            raise ValueError("CLAMAV_HOST is required when MALWARE_SCANNER_PROVIDER='clamav'.")
        if self.db_pool_size < 1 or self.db_max_overflow < 0 or self.db_pool_recycle_seconds < 60:
            raise ValueError("Invalid database pool configuration values.")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
