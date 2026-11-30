"""Small contracts shared by trusted backend callers; no browser or HTTP API."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import hashlib
import json
import re
from typing import Protocol
from urllib.parse import urlsplit


class OtpError(Exception):
    """Fixed error codes only: never place secrets or upstream errors in text."""
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def normalize_origin(value: str) -> str:
    try:
        if not isinstance(value, str) or len(value) > 255 or any(c.isspace() for c in value):
            raise ValueError
        parsed = urlsplit(value)
        if (parsed.scheme != "https" or not parsed.hostname or parsed.username is not None
                or parsed.password is not None or parsed.path not in ("", "/") or parsed.query
                or parsed.fragment or parsed.port not in (None, 443)):
            raise ValueError
        host = parsed.hostname.encode("idna").decode("ascii").lower()
        if (len(host) > 253 or not all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
                                      for label in host.split("."))):
            raise ValueError
        return "https://" + host
    except (ValueError, TypeError, UnicodeError):
        raise OtpError("INVALID_ORIGIN") from None


@dataclass(frozen=True)
class AuthScope:
    provider: str
    account_ref: str
    origin: str

    def __post_init__(self):
        if not isinstance(self.provider, str) or not re.fullmatch(r"[a-z][a-z0-9-]{0,47}", self.provider):
            raise OtpError("INVALID_SCOPE")
        if (not isinstance(self.account_ref, str) or not 1 <= len(self.account_ref) <= 128
                or self.account_ref != self.account_ref.strip() or any(ord(c) < 32 for c in self.account_ref)):
            raise OtpError("INVALID_SCOPE")
        object.__setattr__(self, "origin", normalize_origin(self.origin))

    def as_dict(self) -> dict[str, str]:
        return {"provider": self.provider, "account_ref": self.account_ref, "origin": self.origin}

    @property
    def key(self) -> str:
        return hashlib.sha256(json.dumps(self.as_dict(), sort_keys=True, ensure_ascii=True).encode()).hexdigest()


class AuthStatus(str, Enum):
    READY = "READY"
    NOT_CONFIGURED = "NOT_CONFIGURED"
    NEEDS_USER_ACTION = "NEEDS_USER_ACTION"
    NETWORK_ERROR = "NETWORK_ERROR"
    PERMISSION_DENIED = "PERMISSION_DENIED"
    BUSY = "BUSY"
    CANCELLED = "CANCELLED"
    FAILED = "FAILED"


@dataclass(frozen=True)
class AuthResult:
    scope: AuthScope
    status: AuthStatus
    code: str


@dataclass(frozen=True)
class TotpChallenge:
    scope: AuthScope
    origin: str

    def __post_init__(self):
        object.__setattr__(self, "origin", normalize_origin(self.origin))


class AuthProvider(Protocol):
    """Providers own their thread/session and verify the expected account.

    Return None for any challenge that this TOTP prototype cannot handle.
    Implementations must only create a challenge after verifying its origin.
    """
    scope: AuthScope

    def probe(self) -> AuthResult: ...
    def challenge(self) -> TotpChallenge | None: ...
    def submit_otp(self, code: str) -> AuthResult: ...
