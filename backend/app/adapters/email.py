import logging
import smtplib
import ssl
import time
from dataclasses import dataclass
from email.message import EmailMessage as StdEmailMessage
from typing import Protocol

import httpx

from app.core.config import Settings

logger = logging.getLogger(__name__)


class EmailDeliveryError(RuntimeError):
    """Raised when a transactional email provider fails to deliver."""


class EmailDeliveryDisabledError(EmailDeliveryError):
    """Raised when email delivery is attempted while EMAIL_PROVIDER='disabled'."""


@dataclass(frozen=True)
class EmailMessage:
    to: str
    subject: str
    text_body: str
    html_body: str | None = None
    template_name: str = "generic"
    idempotency_key: str | None = None


@dataclass(frozen=True)
class EmailSendResult:
    provider: str
    message_id: str | None = None


def _recipient_domain(email: str) -> str:
    return email.rsplit("@", 1)[-1].lower() if "@" in email else "unknown"


class EmailProvider(Protocol):
    """Interface for transactional email delivery."""

    def send(self, message: EmailMessage) -> EmailSendResult: ...


class ConsoleEmailProvider:
    """DEVELOPMENT-ONLY email adapter. Never permitted in staging or production."""

    def send(self, message: EmailMessage) -> EmailSendResult:
        logger.info(
            "[DEV EMAIL] to=%s template=%s subject=%s\n%s",
            message.to,
            message.template_name,
            message.subject,
            message.text_body,
        )
        return EmailSendResult(provider="console", message_id="dev-console")


class ResendEmailProvider:
    """Production email adapter for Resend REST API (never logs message body or tokens)."""

    API_URL = "https://api.resend.com/emails"

    def __init__(
        self,
        *,
        api_key: str,
        from_email: str,
        from_name: str = "AcademicConnect",
        timeout_seconds: float = 10.0,
        max_retries: int = 2,
        http_client: httpx.Client | None = None,
    ) -> None:
        if not api_key:
            raise ValueError("Resend API key is required.")
        self._api_key = api_key
        self._from_header = f"{from_name} <{from_email}>" if from_name else from_email
        self._timeout = timeout_seconds
        self._max_retries = max_retries
        self._http_client = http_client

    def send(self, message: EmailMessage) -> EmailSendResult:
        payload: dict[str, object] = {
            "from": self._from_header,
            "to": [message.to],
            "subject": message.subject,
            "text": message.text_body,
        }
        if message.html_body:
            payload["html"] = message.html_body

        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        if message.idempotency_key:
            headers["Idempotency-Key"] = message.idempotency_key

        last_exc: Exception | None = None
        for attempt in range(self._max_retries + 1):
            try:
                if self._http_client is not None:
                    resp = self._http_client.post(
                        self.API_URL, json=payload, headers=headers, timeout=self._timeout
                    )
                else:
                    with httpx.Client(timeout=self._timeout) as client:
                        resp = client.post(self.API_URL, json=payload, headers=headers)

                if resp.status_code in (429, 500, 502, 503, 504) and attempt < self._max_retries:
                    logger.warning(
                        "Resend transient failure status=%s template=%s domain=%s attempt=%s",
                        resp.status_code,
                        message.template_name,
                        _recipient_domain(message.to),
                        attempt + 1,
                    )
                    time.sleep(0.2 * (2**attempt))
                    continue

                if resp.status_code >= 400:
                    raise EmailDeliveryError(
                        f"Resend rejected email (status={resp.status_code}, template={message.template_name})."
                    )

                body = resp.json() if resp.content else {}
                message_id = body.get("id") if isinstance(body, dict) else None
                logger.info(
                    "Email delivered provider=resend template=%s domain=%s message_id=%s",
                    message.template_name,
                    _recipient_domain(message.to),
                    message_id,
                )
                return EmailSendResult(provider="resend", message_id=message_id)
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_exc = exc
                if attempt < self._max_retries:
                    time.sleep(0.2 * (2**attempt))
                    continue
                raise EmailDeliveryError(
                    f"Resend transport error for template={message.template_name}: {type(exc).__name__}"
                ) from exc

        raise EmailDeliveryError(
            f"Resend delivery failed for template={message.template_name}: {type(last_exc).__name__}"
        )


class SMTPEmailProvider:
    """Alternative transactional email adapter using stdlib SMTP with TLS/STARTTLS."""

    def __init__(
        self,
        *,
        host: str,
        port: int,
        from_email: str,
        from_name: str = "AcademicConnect",
        username: str = "",
        password: str = "",
        use_tls: bool = True,
        use_ssl: bool = False,
        timeout_seconds: float = 10.0,
    ) -> None:
        if not host:
            raise ValueError("SMTP host is required.")
        self._host = host
        self._port = port
        self._from_header = f"{from_name} <{from_email}>" if from_name else from_email
        self._username = username
        self._password = password
        self._use_tls = use_tls
        self._use_ssl = use_ssl
        self._timeout = timeout_seconds

    def send(self, message: EmailMessage) -> EmailSendResult:
        msg = StdEmailMessage()
        msg["From"] = self._from_header
        msg["To"] = message.to
        msg["Subject"] = message.subject
        msg.set_content(message.text_body)
        if message.html_body:
            msg.add_alternative(message.html_body, subtype="html")

        try:
            context = ssl.create_default_context()
            if self._use_ssl:
                with smtplib.SMTP_SSL(
                    self._host, self._port, timeout=self._timeout, context=context
                ) as server:
                    if self._username:
                        server.login(self._username, self._password)
                    server.send_message(msg)
            else:
                with smtplib.SMTP(self._host, self._port, timeout=self._timeout) as server:
                    if self._use_tls:
                        server.starttls(context=context)
                    if self._username:
                        server.login(self._username, self._password)
                    server.send_message(msg)

            logger.info(
                "Email delivered provider=smtp template=%s domain=%s",
                message.template_name,
                _recipient_domain(message.to),
            )
            return EmailSendResult(provider="smtp", message_id=None)
        except (smtplib.SMTPException, OSError) as exc:
            raise EmailDeliveryError(
                f"SMTP delivery failed for template={message.template_name}: {type(exc).__name__}"
            ) from exc


class DisabledEmailProvider:
    """Staging-only disabled adapter. Never sends emails or logs tokens/bodies."""

    is_disabled = True

    def send(self, message: EmailMessage) -> EmailSendResult:
        raise EmailDeliveryDisabledError(
            "Email delivery is disabled in this environment."
        )


def build_email_provider(settings: Settings) -> EmailProvider:
    if settings.email_provider == "disabled":
        if settings.app_env == "production":
            raise RuntimeError("DisabledEmailProvider cannot be used in production.")
        return DisabledEmailProvider()
    if settings.email_provider == "console":
        if settings.is_production_like:
            raise RuntimeError("ConsoleEmailProvider cannot be used in staging/production.")
        return ConsoleEmailProvider()
    if settings.email_provider == "resend":
        return ResendEmailProvider(
            api_key=settings.resend_api_key,
            from_email=settings.email_from,
            from_name=settings.email_from_name,
            timeout_seconds=settings.resend_timeout_seconds,
        )
    if settings.email_provider == "smtp":
        return SMTPEmailProvider(
            host=settings.smtp_host,
            port=settings.smtp_port,
            from_email=settings.email_from,
            from_name=settings.email_from_name,
            username=settings.smtp_username,
            password=settings.smtp_password,
            use_tls=settings.smtp_use_tls,
            use_ssl=settings.smtp_use_ssl,
            timeout_seconds=settings.smtp_timeout_seconds,
        )
    raise ValueError(f"Unsupported EMAIL_PROVIDER: {settings.email_provider}")
