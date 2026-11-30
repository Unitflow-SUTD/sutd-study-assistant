"""Validated ingestion from the local Outlook DOM collector; no browser cookies or passwords."""
import hashlib
import re
from datetime import datetime, timezone
from urllib.parse import unquote, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, field_validator, model_validator

from .models import StrictModel
from .providers import MailBatch, ProviderError


OUTLOOK_HOSTS = {"outlook.office365.com", "outlook.office.com", "outlook.live.com", "outlook.cloud.microsoft"}


class BrowserMessage(StrictModel):
    subject: str = Field(min_length=1, max_length=1000)
    body_html: str = Field(max_length=250000)
    sent_at: datetime
    source_url: str = Field(max_length=5000)
    conversation_id: str = Field(default="", max_length=3000)
    sender_name: str = Field(default="", max_length=300)
    sender_email: str = Field(default="", max_length=320)
    has_attachments: bool = False
    body_truncated: bool = False

    @field_validator("sent_at")
    @classmethod
    def aware(cls, value):
        if value.utcoffset() is None:
            raise ValueError("sent_at needs an explicit UTC offset")
        return value

    @field_validator("sender_email")
    @classmethod
    def email(cls, value):
        if value and not re.fullmatch(r"[^\s<>@]+@[^\s<>@]+\.[^\s<>@]+", value):
            raise ValueError("Invalid sender email; leave empty when not displayed")
        return value

    @field_validator("source_url")
    @classmethod
    def message_url(cls, value):
        parsed = urlsplit(value)
        if (parsed.scheme != "https" or parsed.netloc not in OUTLOOK_HOSTS
                or not re.fullmatch(r"/mail/(?:\d+/)?(?:[^/]+/)?id/[^/]+/?", parsed.path)):
            raise ValueError("Expected an Outlook individual-message URL")
        if parsed.query or parsed.fragment:
            raise ValueError("Use the canonical message URL without query or fragment")
        return value

    def to_graph(self, mailbox):
        message_key = unquote(urlsplit(self.source_url).path.split("/id/", 1)[1].rstrip("/"))
        identity = f"{mailbox.casefold()}|{message_key}|{self.sent_at.astimezone(timezone.utc).isoformat()}"
        email_id = "web:" + hashlib.sha256(identity.encode()).hexdigest()
        return {
            "id": email_id, "subject": self.subject,
            "body": {"contentType": "html", "content": self.body_html},
            "receivedDateTime": self.sent_at.isoformat(), "sentDateTime": self.sent_at.isoformat(),
            "from": {"emailAddress": {"name": self.sender_name, "address": self.sender_email}},
            "conversationId": self.conversation_id or message_key,
            "hasAttachments": self.has_attachments, "webLink": self.source_url,
            "_source_type": "browser", "_body_truncated": self.body_truncated,
            "_capture_warnings": ["timestamp_from_outlook_displayed_header",
                                  "sender_address_unavailable"] if not self.sender_email else
                                 ["timestamp_from_outlook_displayed_header"],
        }


class BrowserImport(StrictModel):
    mailbox: str = Field(min_length=3, max_length=320)
    display_timezone: str = "Asia/Singapore"
    messages: list[BrowserMessage] = Field(default_factory=list, max_length=10)
    warnings: list[str] = Field(default_factory=list, max_length=30)

    @field_validator("mailbox")
    @classmethod
    def mailbox_email(cls, value):
        if not re.fullmatch(r"[^\s<>@]+@[^\s<>@]+\.[^\s<>@]+", value):
            raise ValueError("The signed-in mailbox email is required")
        return value.casefold()

    @field_validator("warnings")
    @classmethod
    def warning_codes(cls, values):
        if any(not re.fullmatch(r"[a-z_]+(?::\d+)?", value) for value in values):
            raise ValueError("Warnings must be codes, never email content")
        return values

    @model_validator(mode="after")
    def timezone_matches(self):
        try:
            zone = ZoneInfo(self.display_timezone)
        except ZoneInfoNotFoundError:
            raise ValueError("Unknown display_timezone") from None
        for message in self.messages:
            if message.sent_at.astimezone(zone).utcoffset() != message.sent_at.utcoffset():
                raise ValueError("Displayed timestamp offset does not match display_timezone")
        return self


class BrowserProvider:
    def __init__(self, capture=None):
        self.capture = capture

    async def account(self):
        if self.capture is None:
            raise ProviderError("browser_capture_required")
        return "browser:" + hashlib.sha256(self.capture.mailbox.encode()).hexdigest()

    async def fetch(self, cursor=None, baseline=None):
        if self.capture is None:
            raise ProviderError("browser_capture_required")
        # DOM absence is never authoritative evidence that a message was deleted or moved.
        return MailBatch([m.to_graph(self.capture.mailbox) for m in self.capture.messages], [], None,
                         complete_snapshot=False, warnings=self.capture.warnings)
