import logging
from dataclasses import dataclass
from typing import Protocol

from app.core.config import Settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class EmailMessage:
    to: str
    subject: str
    text_body: str
    html_body: str | None = None


class EmailProvider(Protocol):
    """Interface for transactional email delivery."""

    def send(self, message: EmailMessage) -> None: ...


class ConsoleEmailProvider:
    """DEVELOPMENT-ONLY email adapter. Never permitted in staging or production."""

    def send(self, message: EmailMessage) -> None:
        logger.info(
            "[DEV EMAIL] to=%s subject=%s\n%s",
            message.to,
            message.subject,
            message.text_body,
        )


def build_email_provider(settings: Settings) -> EmailProvider:
    if settings.email_provider == "console":
        if settings.is_production_like:
            raise RuntimeError("ConsoleEmailProvider cannot be used in staging/production.")
        return ConsoleEmailProvider()
    raise NotImplementedError(
        f"Email provider '{settings.email_provider}' will be implemented before staging deploy."
    )
