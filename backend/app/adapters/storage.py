import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from app.core.config import Settings


@dataclass(frozen=True)
class StoredObject:
    storage_key: str
    provider: str
    size_bytes: int
    sha256_checksum: str


class StorageProvider(Protocol):
    """Interface for private object storage (CVs, credentials, verification docs)."""

    def put_private(self, storage_key: str, data: bytes, content_type: str) -> StoredObject: ...

    def read_private(self, storage_key: str) -> bytes: ...

    def delete(self, storage_key: str) -> None: ...

    def generate_signed_download_url(self, storage_key: str, ttl_seconds: int) -> str: ...


class LocalPrivateStorageProvider:
    """DEVELOPMENT-ONLY local disk storage outside public static directories."""

    def __init__(self, base_dir: str) -> None:
        self.base_path = Path(base_dir).resolve()
        self.base_path.mkdir(parents=True, exist_ok=True)

    def _resolve_safe(self, storage_key: str) -> Path:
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

    def generate_signed_download_url(self, storage_key: str, ttl_seconds: int) -> str:
        # In dev, authenticated backend endpoint streams the file directly.
        raise NotImplementedError(
            "LocalPrivateStorageProvider uses authenticated backend streaming, not public URLs."
        )


def build_storage_provider(settings: Settings) -> StorageProvider:
    if settings.storage_provider == "local_private":
        if settings.is_production_like:
            raise RuntimeError("LocalPrivateStorageProvider cannot be used in staging/production.")
        return LocalPrivateStorageProvider(settings.local_private_storage_dir)
    raise NotImplementedError(
        f"Storage provider '{settings.storage_provider}' will be implemented before staging deploy."
    )
