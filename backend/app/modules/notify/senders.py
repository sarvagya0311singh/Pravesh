"""Ways to send an email (D-050). `ResendSender` when RESEND_API_KEY is set; otherwise
`OutboxFileSender` writes each email into the git-ignored outbox folder, so development and
tests never need an email account.

Resend (docs checked 2026-12-16): POST https://api.resend.com/emails with a Bearer key and a
User-Agent (required); `Idempotency-Key` (1-256 characters, kept 24 hours) makes a retry
return the first email instead of sending a second; inline images are attachments with a
`content_id` that the HTML references as `cid:<id>`. 429, 409 (the same key still in
progress) and 5xx are worth retrying; other 4xx are not. The API key is never logged.
"""

import base64
import logging
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from html import escape
from pathlib import Path
from typing import Protocol

import httpx

logger = logging.getLogger(__name__)

RESEND_URL = "https://api.resend.com/emails"
USER_AGENT = "pravesh/0.7"
TIMEOUT_SECONDS = 10.0


@dataclass(frozen=True)
class InlineImage:
    content_id: str  # referenced in the HTML as cid:<content_id>
    filename: str
    data: bytes
    content_type: str = "image/png"


@dataclass(frozen=True)
class EmailMessage:
    to: str
    subject: str
    html: str
    text: str
    images: list[InlineImage] = field(default_factory=list)
    tag: str = ""  # the notification kind, for filenames and Resend tags
    idempotency_key: str = ""


class EmailError(Exception):
    """Sending failed. `retryable` says whether trying again later could work."""

    def __init__(self, message: str, *, retryable: bool) -> None:
        super().__init__(message)
        self.retryable = retryable


class EmailSender(Protocol):
    async def send(self, message: EmailMessage) -> str:
        """Send it and return the provider's id (or a file path)."""
        ...


class ResendSender:
    def __init__(self, *, api_key: str, sender: str) -> None:
        self._api_key = api_key
        self._sender = sender

    async def send(self, message: EmailMessage) -> str:
        body: dict[str, object] = {
            "from": self._sender,
            "to": [message.to],
            "subject": message.subject,
            "html": message.html,
            "text": message.text,
        }
        if message.images:
            body["attachments"] = [
                {
                    "filename": image.filename,
                    "content": base64.b64encode(image.data).decode(),
                    "content_type": image.content_type,
                    "content_id": image.content_id,
                }
                for image in message.images
            ]
        if message.tag:
            body["tags"] = [{"name": "kind", "value": message.tag}]
        headers = {"Authorization": f"Bearer {self._api_key}", "User-Agent": USER_AGENT}
        if message.idempotency_key:
            headers["Idempotency-Key"] = message.idempotency_key
        try:
            async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS) as client:
                resp = await client.post(RESEND_URL, json=body, headers=headers)
        except httpx.HTTPError as exc:
            raise EmailError(
                f"couldn't reach Resend ({type(exc).__name__})", retryable=True
            ) from None
        if resp.status_code >= 300:
            retryable = resp.status_code in (409, 429) or resp.status_code >= 500
            raise EmailError(
                f"Resend answered {resp.status_code}: {_resend_reason(resp)}", retryable=retryable
            )
        email_id = str(resp.json().get("id", ""))
        logger.info("email %s sent through Resend (%s)", message.idempotency_key, email_id)
        return email_id


def _resend_reason(resp: httpx.Response) -> str:
    try:
        data = resp.json()
    except ValueError:
        return "no details"
    return f"{data.get('name', '')} {data.get('message', '')}".strip()[:200] or "no details"


class OutboxFileSender:
    """Development: each email becomes `<outbox>/<time>-<kind>-<key>.html` (inline images
    turned into data: URLs so it opens in any browser) plus a `.txt` with the plain text."""

    def __init__(self, folder: Path) -> None:
        self._folder = folder

    async def send(self, message: EmailMessage) -> str:
        self._folder.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
        key = re.sub(r"[^a-z0-9-]", "", message.idempotency_key.lower())[-12:] or "email"
        stem = f"{stamp}-{message.tag or 'email'}-{key}"
        html = message.html
        for image in message.images:
            data_url = f"data:{image.content_type};base64,{base64.b64encode(image.data).decode()}"
            html = html.replace(f"cid:{image.content_id}", data_url)
        header = (
            "<!-- Pravesh development outbox: this email was not sent. -->\n"
            '<div style="font:13px/1.5 monospace;background:#fff;color:#000;padding:8px 12px;'
            'border-bottom:1px solid #ccc">'
            f"<b>To:</b> {escape(message.to)}<br><b>Subject:</b> {escape(message.subject)}</div>\n"
        )
        html_path = self._folder / f"{stem}.html"
        html_path.write_text(header + html, encoding="utf-8")
        (self._folder / f"{stem}.txt").write_text(
            f"To: {message.to}\nSubject: {message.subject}\n\n{message.text}", encoding="utf-8"
        )
        logger.info("email written to %s (development outbox; not sent)", html_path)
        return str(html_path)
