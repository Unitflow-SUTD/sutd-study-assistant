"""Offline-first authentication prototype; importing never reads credentials."""

__version__ = "0.2.0a4"

from .contracts import AuthResult, AuthScope, AuthStatus, OtpError, TotpChallenge
from .totp import TotpCode, TotpConfig, generate, parse_uri
from .vault import Vault
from .broker import AuthBroker

__all__ = ["AuthBroker", "AuthResult", "AuthScope", "AuthStatus", "OtpError", "TotpChallenge",
           "TotpCode", "TotpConfig", "Vault", "generate", "parse_uri"]
