"""RFC 6238 using Python's HMAC primitives; never sends or stores credentials."""
from __future__ import annotations

import base64
import binascii
from dataclasses import dataclass, field
import hashlib
import hmac
import math
import re
import time
from urllib.parse import parse_qsl, unquote, urlsplit

from .contracts import OtpError


_HASHES = {"SHA1": hashlib.sha1, "SHA256": hashlib.sha256, "SHA512": hashlib.sha512}
# Import compatibility for issuer-provisioned 16-character Base32 keys. This
# client does not generate long-term keys or choose the issuer's key entropy.
_MIN_IMPORTED_KEY_BYTES = 10


def _decode(secret: str) -> tuple[str, bytes]:
    try:
        if not isinstance(secret, str) or not secret.isascii() or not 1 <= len(secret) <= 512:
            raise ValueError
        normalized = secret.replace(" ", "").upper()
        if not re.fullmatch(r"[A-Z2-7]+={0,6}", normalized):
            raise ValueError
        plain = normalized.rstrip("=")
        padded = plain + "=" * (-len(plain) % 8)
        if "=" in normalized and normalized != padded:
            raise ValueError
        raw = base64.b32decode(padded)
        if not _MIN_IMPORTED_KEY_BYTES <= len(raw) <= 128 or base64.b32encode(raw).decode().rstrip("=") != plain:
            raise ValueError
        return plain, raw
    except (ValueError, TypeError, binascii.Error):
        raise OtpError("INVALID_SECRET") from None


@dataclass(frozen=True)
class TotpConfig:
    secret: str = field(repr=False)
    algorithm: str = "SHA1"
    digits: int = 6
    period: int = 30

    def __post_init__(self):
        canonical, _ = _decode(self.secret)
        if not isinstance(self.algorithm, str) or not self.algorithm.isascii() or self.algorithm.upper() not in _HASHES:
            raise OtpError("INVALID_ALGORITHM")
        if type(self.digits) is not int or self.digits not in (6, 8):
            raise OtpError("INVALID_DIGITS")
        if type(self.period) is not int or not 15 <= self.period <= 120:
            raise OtpError("INVALID_PERIOD")
        object.__setattr__(self, "secret", canonical)
        object.__setattr__(self, "algorithm", self.algorithm.upper())


@dataclass(frozen=True)
class TotpCode:
    value: str = field(repr=False)
    valid_for: float
    period: int


def generate(config: TotpConfig, at: float | None = None) -> TotpCode:
    if not isinstance(config, TotpConfig):
        raise OtpError("INVALID_CONFIG")
    timestamp = time.time() if at is None else at
    try:
        if isinstance(timestamp, bool) or not isinstance(timestamp, (int, float)) or timestamp < 0 or not math.isfinite(timestamp):
            raise ValueError
        counter = int(timestamp // config.period)
        if not 0 <= counter < 2 ** 64:
            raise ValueError
    except (ValueError, OverflowError):
        raise OtpError("INVALID_TIME") from None
    _, secret = _decode(config.secret)
    digest = hmac.new(secret, counter.to_bytes(8, "big"), _HASHES[config.algorithm]).digest()
    offset = digest[-1] & 15
    truncated = int.from_bytes(digest[offset:offset + 4], "big") & 0x7fffffff
    value = str(truncated % 10 ** config.digits).zfill(config.digits)
    return TotpCode(value, config.period - timestamp % config.period, config.period)


def parse_uri(value: str) -> TotpConfig:
    """Parse supported provisioning parameters; do not dereference any URI."""
    try:
        if (not isinstance(value, str) or not 1 <= len(value) <= 4096
                or any(ord(c) < 32 for c in value) or re.search(r"%(?![0-9a-fA-F]{2})", value)):
            raise ValueError
        parsed = urlsplit(value)
        if (parsed.scheme != "otpauth" or parsed.netloc != "totp" or parsed.fragment
                or not parsed.path.startswith("/") or not parsed.path[1:]):
            raise ValueError
        label = unquote(parsed.path[1:], errors="strict")
        if any(ord(c) < 32 for c in label):
            raise ValueError
        pairs = parse_qsl(parsed.query, keep_blank_values=True, strict_parsing=True, errors="strict")
        parameters = dict(pairs)
        if len(parameters) != len(pairs) or set(parameters) - {"secret", "issuer", "algorithm", "digits", "period"}:
            raise ValueError
        if "secret" not in parameters:
            raise ValueError
        digits = parameters.get("digits", "6")
        period = parameters.get("period", "30")
        if not re.fullmatch(r"[0-9]{1,3}", digits) or not re.fullmatch(r"[0-9]{1,3}", period):
            raise ValueError
        return TotpConfig(parameters["secret"], parameters.get("algorithm", "SHA1"), int(digits), int(period))
    except (ValueError, TypeError, UnicodeError):
        raise OtpError("INVALID_URI") from None
