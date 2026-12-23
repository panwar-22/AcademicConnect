"""CLI job to purge soft-deleted documents from private object storage safely."""

from datetime import datetime, timezone

from sqlalchemy import select

from app.adapters.storage import StorageError, build_storage_provider
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.database.session import get_session_factory
from app.models.verification import VerificationDocument


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_format)
    storage = build_storage_provider(settings)
    if getattr(storage, "is_disabled", False):
        print("Orphan cleanup skipped: storage provider is disabled.")
        return
    now = datetime.now(timezone.utc)
    purged = 0
    failed = 0
    with get_session_factory()() as db:
        docs = list(
            db.scalars(
                select(VerificationDocument)
                .where(
                    VerificationDocument.deleted_at.is_not(None),
                    VerificationDocument.storage_deleted_at.is_(None),
                )
                .limit(100)
            ).all()
        )
        for doc in docs:
            try:
                storage.delete(doc.storage_key)
                doc.storage_deleted_at = now
                db.commit()
                purged += 1
            except StorageError:
                db.rollback()
                failed += 1
    print(f"Orphan cleanup complete: purged={purged} failed={failed}")


if __name__ == "__main__":
    main()
