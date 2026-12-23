"""CLI worker to retry pending/failed emails in email_outbox."""

from app.adapters.email import build_email_provider
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.database.session import get_session_factory
from app.services.email_outbox_service import dispatch_due_outbox


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_format)
    provider = build_email_provider(settings)
    with get_session_factory()() as db:
        sent, failed = dispatch_due_outbox(db, provider)
        print(f"Outbox dispatch complete: sent={sent} failed={failed}")


if __name__ == "__main__":
    main()
