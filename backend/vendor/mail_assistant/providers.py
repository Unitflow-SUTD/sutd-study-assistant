import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, urlencode, urlsplit

import httpx

from .auth import MicrosoftAuth


class ProviderError(Exception):
    pass


@dataclass
class MailBatch:
    messages: list[dict]
    removed_ids: list[str]
    cursor: str | None
    complete_snapshot: bool = True
    warnings: list[str] = field(default_factory=list)


class GraphProvider:
    root = "https://graph.microsoft.com/v1.0"
    select = ",".join([
        "id", "subject", "body", "receivedDateTime", "sentDateTime", "webLink",
        "from", "sender", "replyTo", "toRecipients", "ccRecipients",
        "hasAttachments", "conversationId",
    ])

    def __init__(self, settings, client=None, auth=None):
        self.settings, self.client, self.auth = settings, client, auth
        self.token = None

    async def account(self):
        # Reload persisted credentials each sync so signing in via the CLI needs no server restart.
        auth = self.auth or await asyncio.to_thread(MicrosoftAuth, self.settings)
        self.token, account = await asyncio.to_thread(auth.token_and_account)
        return "graph:" + account

    @staticmethod
    def valid_url(url):
        parsed = urlsplit(url)
        return (parsed.scheme == "https" and parsed.netloc == "graph.microsoft.com"
                and parsed.path.startswith("/v1.0/me/"))

    async def request(self, client, url):
        if not self.valid_url(url):
            raise ProviderError("invalid_graph_cursor")
        for attempt in range(3):
            try:
                response = await client.get(url, headers={
                    "Authorization": f"Bearer {self.token}",
                    "Prefer": 'IdType="ImmutableId", odata.maxpagesize=50',
                })
            except httpx.HTTPError:
                if attempt == 2:
                    raise ProviderError("graph_network_error") from None
                await asyncio.sleep(2 ** attempt)
                continue
            if response.status_code in {429, 500, 502, 503, 504} and attempt < 2:
                delay = response.headers.get("Retry-After", "")
                await asyncio.sleep(min(int(delay), 30) if delay.isdigit() else 2 ** attempt)
                continue
            if response.status_code == 410:
                raise ProviderError("graph_cursor_expired")
            if response.status_code == 404:
                return None
            if response.status_code in {401, 403}:
                raise ProviderError("graph_authorization_required")
            if response.status_code != 200:
                raise ProviderError("graph_http_error")
            try:
                return response.json()
            except ValueError:
                raise ProviderError("graph_invalid_response") from None
        raise ProviderError("graph_unavailable")

    async def fetch(self, cursor=None, baseline=None):
        baseline = baseline or (datetime.now(timezone.utc) - timedelta(days=self.settings.lookback_days)).isoformat()
        initial = self.root + "/me/mailFolders/inbox/messages/delta?" + urlencode({
            "$select": self.select, "$filter": f"receivedDateTime ge {baseline}", "$top": "50",
        })
        if self.client:
            return await self._fetch(self.client, cursor or initial)
        async with httpx.AsyncClient(timeout=45, follow_redirects=False) as client:
            return await self._fetch(client, cursor or initial)

    async def _fetch(self, client, url):
        changes, seen = {}, set()
        while True:
            if url in seen:
                raise ProviderError("graph_pagination_loop")
            seen.add(url)
            page = await self.request(client, url)
            if not isinstance(page, dict) or not isinstance(page.get("value"), list):
                raise ProviderError("graph_invalid_response")
            for entry in page["value"]:
                if not isinstance(entry, dict) or not entry.get("id"):
                    raise ProviderError("graph_invalid_message")
                changes[entry["id"]] = entry
            next_url = page.get("@odata.nextLink")
            if next_url:
                url = next_url
                continue
            delta = page.get("@odata.deltaLink")
            if not delta or not self.valid_url(delta):
                raise ProviderError("graph_delta_link_missing")
            break
        messages, removed = [], []
        for email_id, entry in changes.items():
            if "@removed" in entry:
                removed.append(email_id)
                continue
            # Delta may contain only changed properties (e.g. isRead).
            if not all(key in entry for key in ("body", "subject", "receivedDateTime")):
                entry = await self.request(client, self.root + "/me/messages/" + quote(email_id, safe="") +
                                           "?" + urlencode({"$select": self.select}))
                if entry is None:
                    removed.append(email_id)
                    continue
            messages.append(entry)
        return MailBatch(messages, removed, delta)
