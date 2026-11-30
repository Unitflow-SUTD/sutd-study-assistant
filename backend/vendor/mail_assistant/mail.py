import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.parse import unquote, urlsplit


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def normalize(text):
    return " ".join(text.split())


class BodyParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.links = set()
        self.images = False
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in {"script", "style"}:
            self.hidden += 1
        if tag == "img":
            self.images = True
        if tag in {"p", "br", "div", "tr", "li"}:
            self.parts.append("\n")
        href = attrs.get("href", "")
        if href.startswith(("https://", "http://")):
            self.links.add(href)
            self.parts.append(" " + href + " ")
        elif href.lower().startswith("mailto:"):
            # An explicit mailto address is source evidence, even when the link displays a name.
            targets = unquote(href[7:].split("?", 1)[0])
            for target in re.findall(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", targets):
                self.parts.append(" <" + target + "> ")

    def handle_endtag(self, tag):
        if tag in {"script", "style"}:
            self.hidden = max(0, self.hidden - 1)

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def addresses(message):
    entries = [message.get("from"), message.get("sender")]
    for key in ("replyTo", "toRecipients", "ccRecipients"):
        entries.extend(message.get(key) or [])
    return [e["emailAddress"] for e in entries if e and e.get("emailAddress", {}).get("address")]


@dataclass
class Mail:
    id: str
    subject: str
    body: str
    received_at: str
    sent_at: str
    sender: str
    conversation_id: str
    source_url: str | None
    header_contacts: list[dict]
    unprocessed: dict
    content_hash: str
    source_type: str = "graph"
    capture_warnings: list[str] = field(default_factory=list)

    @classmethod
    def from_graph(cls, raw, max_chars=32000):
        body = raw.get("body") or {}
        content = body.get("content") or ""
        parser = BodyParser()
        if body.get("contentType", "text").lower() == "html":
            parser.feed(content)
            text = "".join(parser.parts).strip()
        else:
            text = content
        links = parser.links | set(re.findall(r'https?://[^\s<>"\)]+', text))
        sender_data = ((raw.get("from") or {}).get("emailAddress") or {})
        sender = sender_data.get("address") or ("display:" + normalize(sender_data.get("name", "")))
        source_url = raw.get("webLink")
        if source_url and (urlsplit(source_url).scheme != "https" or
                           urlsplit(source_url).hostname not in {
                               "outlook.office.com", "outlook.office365.com", "outlook.live.com", "outlook.cloud.microsoft"}):
            source_url = None
        headers = addresses(raw)
        stable = {"subject": raw.get("subject", ""), "body": text,
                  "sent": raw.get("sentDateTime"), "contacts": headers,
                  "sender": sender,
                  "attachments": bool(raw.get("hasAttachments"))}
        fingerprint = hashlib.sha256(json.dumps(stable, sort_keys=True).encode()).hexdigest()
        return cls(
            id=raw["id"], subject=raw.get("subject") or "(No subject)", body=text[:max_chars],
            received_at=raw["receivedDateTime"], sent_at=raw.get("sentDateTime") or raw["receivedDateTime"],
            sender=sender.lower(), conversation_id=raw.get("conversationId") or raw["id"],
            source_url=source_url, header_contacts=headers,
            unprocessed={"attachments": bool(raw.get("hasAttachments")),
                         "inline_images": parser.images,
                         "external_links": sorted(links),
                         "body_truncated": len(text) > max_chars or bool(raw.get("_body_truncated"))},
            content_hash=fingerprint,
            source_type=raw.get("_source_type", "graph"),
            capture_warnings=raw.get("_capture_warnings", []),
        )

    def evidence_text(self):
        header_text = "\n".join(f'{c.get("name", "")} <{c["address"]}>' for c in self.header_contacts)
        return self.subject + "\n" + self.body + "\n" + header_text

    def metadata(self):
        # Full bodies and Graph responses are deliberately not persisted.
        return {k: v for k, v in self.__dict__.items() if k not in {"body", "header_contacts"}}
