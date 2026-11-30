"""Entirely local demonstration using only a public RFC 6238 test seed."""
from __future__ import annotations

import hmac
import threading
import time

from .broker import AuthBroker
from .contracts import AuthResult, AuthScope, AuthStatus, OtpError, TotpChallenge
from .totp import TotpConfig, generate


DEMO_ORIGIN = "https://demo.unitflow.invalid"
# RFC 6238 Appendix B SHA1 test key, public and never suitable for a real account.
PUBLIC_DEMO_SECRET = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
_MODES = {"totp", "manual", "push", "cancelled"}


def demo_scopes() -> tuple[AuthScope, AuthScope]:
    """Independent synthetic callers use the same reusable broker boundary."""
    return (AuthScope("demo", "course-download", DEMO_ORIGIN),
            AuthScope("demo", "study-materials", DEMO_ORIGIN))


class DemoProvider:
    """Simulate an expired session and TOTP prompt without any I/O or browser.

    Manual and push prompts deliberately expose no supported TOTP challenge.
    ``cancelled`` is useful both directly and through ``run_demo``.
    """

    def __init__(self, scope: AuthScope, clock=time.time, mode="totp"):
        if scope.provider != "demo" or scope.origin != DEMO_ORIGIN:
            raise OtpError("INVALID_DEMO_SCOPE")
        if mode not in _MODES:
            raise OtpError("INVALID_DEMO_MODE")
        self.scope = scope
        self._clock = clock
        self._mode = mode
        self._authenticated = False
        self._submitted = False

    def probe(self) -> AuthResult:
        if self._mode == "cancelled":
            return AuthResult(self.scope, AuthStatus.CANCELLED, "CANCELLED")
        if self._authenticated:
            return AuthResult(self.scope, AuthStatus.READY, "READY")
        return AuthResult(self.scope, AuthStatus.NEEDS_USER_ACTION, "SESSION_EXPIRED")

    def challenge(self) -> TotpChallenge | None:
        if self._mode == "totp" and not self._authenticated:
            return TotpChallenge(self.scope, DEMO_ORIGIN)
        return None

    def submit_otp(self, code: str) -> AuthResult:
        if self._mode != "totp":
            return AuthResult(self.scope, AuthStatus.NEEDS_USER_ACTION, "USER_ACTION_REQUIRED")
        if self._submitted:
            return AuthResult(self.scope, AuthStatus.NEEDS_USER_ACTION, "OTP_REJECTED")
        self._submitted = True
        expected = generate(TotpConfig(PUBLIC_DEMO_SECRET), at=self._clock())
        if not isinstance(code, str) or not code.isascii() or not hmac.compare_digest(code, expected.value):
            return AuthResult(self.scope, AuthStatus.NEEDS_USER_ACTION, "OTP_REJECTED")
        self._authenticated = True
        return AuthResult(self.scope, AuthStatus.READY, "READY")


def run_demo(broker: AuthBroker, mode="totp", cancel=None,
             clock=time.time) -> tuple[AuthResult, AuthResult]:
    """Run two synthetic callers against a supplied, temporarily enrolled vault.

    The console owns creation and cleanup of its temporary DPAPI vault. This
    function returns only public authentication results and performs no writes.
    """
    if mode not in _MODES:
        raise OtpError("INVALID_DEMO_MODE")
    if mode == "cancelled":
        cancel = threading.Event()
        cancel.set()
    course_scope, study_scope = demo_scopes()
    course = broker.ensure_authenticated(
        course_scope, DemoProvider(course_scope, clock=clock, mode=mode), cancel=cancel)
    study = broker.ensure_authenticated(
        study_scope, DemoProvider(study_scope, clock=clock, mode=mode), cancel=cancel)
    return course, study
