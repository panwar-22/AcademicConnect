import hashlib
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from botocore.config import Config as BotoConfig
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import Settings

logger = logging.getLogger(__name__)


class StorageError(RuntimeError):
    """Raised when private object storage fails an operation."""


class StorageDisabledError(StorageError):
    """Raised when private storage is disabled in this environment (HTTP 503)."""


@dataclass(frozen=True)
class StoredObject:
    storage_key: str
    provider: str
    size_bytes: int
    sha256_checksum: str


def _validate_storage_key(storage_key: str) -> str:
    if (
        not storage_key
        or storage_key.startswith("/")
        or "\\" in storage_key
        or ".." in storage_key.split("/")
    ):
        raise ValueError("Invalid storage key.")
    return storage_key


class StorageProvider(Protocol):
    """Interface for private object storage (CVs, credentials, verification docs)."""

    def put_private(self, storage_key: str, data: bytes, content_type: str) -> StoredObject: ...

    def read_private(self, storage_key: str) -> bytes: ...

    def delete(self, storage_key: str) -> None: ...

    def generate_signed_download_url(
        self, storage_key: str, ttl_seconds: int, download_filename: str | None = None
    ) -> str: ...


class LocalPrivateStorageProvider:
    """DEVELOPMENT-ONLY local disk storage outside public static directories."""

    def __init__(self, base_dir: str) -> None:
        self.base_path = Path(base_dir).resolve()
        self.base_path.mkdir(parents=True, exist_ok=True)

    def _resolve_safe(self, storage_key: str) -> Path:
        _validate_storage_key(storage_key)
        target = (self.base_path / storage_key).resolve()
        if not target.is_relative_to(self.base_path):
            raise ValueError("Invalid storage key path traversal detected.")
        return target

    def put_private(self, storage_key: str, data: bytes, content_type: str) -> StoredObject:
        target = self._resolve_safe(storage_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        checksum = hashlib.sha256(data).hexdigest()
        return StoredObject(
            storage_key=storage_key,
            provider="local_private",
            size_bytes=len(data),
            sha256_checksum=checksum,
        )

    def read_private(self, storage_key: str) -> bytes:
        target = self._resolve_safe(storage_key)
        if not target.exists():
            raise FileNotFoundError("Stored document not found.")
        return target.read_bytes()

    def delete(self, storage_key: str) -> None:
        target = self._resolve_safe(storage_key)
        if target.exists():
            target.unlink()

    def generate_signed_download_url(
        self, storage_key: str, ttl_seconds: int, download_filename: str | None = None
    ) -> str:
        raise NotImplementedError(
            "LocalPrivateStorageProvider uses authenticated backend streaming, not public URLs."
        )


class S3PrivateStorageProvider:
    """Private S3-compatible storage adapter supporting AWS S3, Cloudflare R2, and MinIO."""

    def __init__(
        self,
        *,
        bucket: str,
        region: str = "ap-south-1",
        endpoint_url: str = "",
        access_key_id: str = "",
        secret_access_key: str = "",
        force_path_style: bool = False,
        use_acl_private: bool = False,
        sse_algorithm: str = "",
        s3_client: Any = None,
    ) -> None:
        if not bucket:
            raise ValueError("S3 bucket name is required.")
        self._bucket = bucket
        self._use_acl_private = use_acl_private
        self._sse_algorithm = sse_algorithm

        if s3_client is not None:
            self._client = s3_client
        else:
            import boto3

            boto_cfg = BotoConfig(
                signature_version="s3v4",
                s3={"addressing_style": "path" if force_path_style else "auto"},
            )
            kwargs: dict[str, Any] = {
                "service_name": "s3",
                "region_name": region,
                "config": boto_cfg,
            }
            if endpoint_url:
                kwargs["endpoint_url"] = endpoint_url
            if access_key_id:
                kwargs["aws_access_key_id"] = access_key_id
            if secret_access_key:
                kwargs["aws_secret_access_key"] = secret_access_key
            self._client = boto3.client(**kwargs)

    def put_private(self, storage_key: str, data: bytes, content_type: str) -> StoredObject:
        key = _validate_storage_key(storage_key)
        checksum = hashlib.sha256(data).hexdigest()
        params: dict[str, Any] = {
            "Bucket": self._bucket,
            "Key": key,
            "Body": data,
            "ContentType": content_type,
            "Metadata": {"sha256": checksum},
        }
        if self._use_acl_private:
            params["ACL"] = "private"
        if self._sse_algorithm:
            params["ServerSideEncryption"] = self._sse_algorithm
        try:
            self._client.put_object(**params)
        except (BotoCoreError, ClientError) as exc:
            logger.error("S3 upload failed key=%s error=%s", key, type(exc).__name__)
            raise StorageError("Failed to store document in private cloud storage.") from exc

        return StoredObject(
            storage_key=key,
            provider="s3",
            size_bytes=len(data),
            sha256_checksum=checksum,
        )

    def read_private(self, storage_key: str) -> bytes:
        key = _validate_storage_key(storage_key)
        try:
            resp = self._client.get_object(Bucket=self._bucket, Key=key)
            return resp["Body"].read()
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            if code in ("NoSuchKey", "404"):
                raise FileNotFoundError("Stored document not found.") from exc
            raise StorageError("Failed to read document from private cloud storage.") from exc
        except BotoCoreError as exc:
            raise StorageError("Failed to read document from private cloud storage.") from exc

    def delete(self, storage_key: str) -> None:
        key = _validate_storage_key(storage_key)
        try:
            self._client.delete_object(Bucket=self._bucket, Key=key)
        except (BotoCoreError, ClientError) as exc:
            logger.error("S3 delete failed key=%s error=%s", key, type(exc).__name__)
            raise StorageError("Failed to delete document from private cloud storage.") from exc

    def generate_signed_download_url(
        self, storage_key: str, ttl_seconds: int, download_filename: str | None = None
    ) -> str:
        key = _validate_storage_key(storage_key)
        bounded_ttl = max(30, min(int(ttl_seconds), 900))
        params: dict[str, Any] = {
            "Bucket": self._bucket,
            "Key": key,
        }
        if download_filename:
            safe_disp = download_filename.replace('"', "").replace("\r", "").replace("\n", "")
            params["ResponseContentDisposition"] = f'attachment; filename="{safe_disp}"'
        try:
            return self._client.generate_presigned_url(
                "get_object", Params=params, ExpiresIn=bounded_ttl
            )
        except (BotoCoreError, ClientError) as exc:
            logger.error("S3 presign failed key=%s error=%s", key, type(exc).__name__)
            raise StorageError("Failed to generate signed download URL.") from exc


class DisabledStorageProvider:
    """Staging-only disabled storage adapter. Always fails closed without touching disk."""

    is_disabled = True

    def put_private(self, storage_key: str, data: bytes, content_type: str) -> StoredObject:
        raise StorageDisabledError("Private document storage is disabled in this environment.")

    def read_private(self, storage_key: str) -> bytes:
        raise StorageDisabledError("Private document storage is disabled in this environment.")

    def delete(self, storage_key: str) -> None:
        raise StorageDisabledError("Private document storage is disabled in this environment.")

    def generate_signed_download_url(
        self, storage_key: str, ttl_seconds: int, download_filename: str | None = None
    ) -> str:
        raise StorageDisabledError("Private document storage is disabled in this environment.")


def build_storage_provider(settings: Settings) -> StorageProvider:
    if settings.storage_provider == "disabled":
        if settings.app_env == "production":
            raise RuntimeError("DisabledStorageProvider cannot be used in production.")
        return DisabledStorageProvider()
    if settings.storage_provider == "local_private":
        if settings.is_production_like:
            raise RuntimeError("LocalPrivateStorageProvider cannot be used in staging/production.")
        return LocalPrivateStorageProvider(settings.local_private_storage_dir)
    if settings.storage_provider == "s3":
        return S3PrivateStorageProvider(
            bucket=settings.s3_bucket,
            region=settings.s3_region,
            endpoint_url=settings.s3_endpoint_url,
            access_key_id=settings.s3_access_key_id,
            secret_access_key=settings.s3_secret_access_key,
            force_path_style=settings.s3_force_path_style,
            use_acl_private=settings.s3_use_acl_private,
            sse_algorithm=settings.s3_sse_algorithm,
        )
    raise NotImplementedError(
        f"Storage provider '{settings.storage_provider}' is not implemented in this build. "
        "Use 's3' (AWS S3 / Cloudflare R2 / MinIO) for staging/production."
    )
