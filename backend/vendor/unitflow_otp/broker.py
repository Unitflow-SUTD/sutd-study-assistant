"""Scoped authentication orchestration for trusted in-process callers."""
from __future__ import annotations

import threading
import time
import math
from typing import TYPE_CHECKING, Callable

from .contracts import AuthProvider, AuthResult, AuthScope, AuthStatus, OtpError, TotpChallenge

if TYPE_CHECKING:
    from .vault import Vault


_STATUS_CODES = {status: status.value for status in AuthStatus}
_USER_CODES = {"SESSION_EXPIRED", "LOGIN_REQUIRED", "OTP_REJECTED", "USER_ACTION_REQUIRED"}


class AuthBroker:
    """Probe a provider, submit at most one scoped OTP, then verify identity.

    ``cancel`` is a threading.Event-compatible signal. A supplied ``wait``
    takes ``(seconds, cancel)``; the default wait wakes on cancellation.
    Each broker has its own in-flight guard and owns no browser or session.
    """

    def __init__(self, vault: Vault, clock: Callable[[], float] = time.time,
                 wait=None):
        self._vault = vault
        self._clock = clock
        self._wait = wait or self._default_wait
        self._guard = threading.Lock()
        self._inflight: set[AuthScope] = set()

    @staticmethod
    def _default_wait(seconds, cancel):
        if cancel is None:
            time.sleep(seconds)
        else:
            cancel.wait(seconds)

    @staticmethod
    def _cancelled(cancel):
        return cancel is not None and cancel.is_set()

    @staticmethod
    def _result(scope, status, code):
        return AuthResult(scope, status, code)

    @staticmethod
    def _checked_result(scope, provider, result):
        if not isinstance(result, AuthResult) or not isinstance(result.status, AuthStatus):
            raise OtpError("INVALID_PROVIDER_RESULT")
        if provider.scope != scope or result.scope != scope:
            raise OtpError("SCOPE_MISMATCH")
        code = _STATUS_CODES[result.status]
        if result.status == AuthStatus.NEEDS_USER_ACTION:
            code = result.code if result.code in _USER_CODES else "USER_ACTION_REQUIRED"
        return AuthResult(scope, result.status, code)

    def _probe_before_code(self, scope, provider, cancel):
        if self._cancelled(cancel):
            return self._result(scope, AuthStatus.CANCELLED, "CANCELLED")
        if provider.scope != scope:
            raise OtpError("SCOPE_MISMATCH")
        result = self._checked_result(scope, provider, provider.probe())
        if self._cancelled(cancel):
            return self._result(scope, AuthStatus.CANCELLED, "CANCELLED")
        if result.status == AuthStatus.NEEDS_USER_ACTION and result.code in {"SESSION_EXPIRED", "LOGIN_REQUIRED"}:
            return None
        return result

    def ensure_authenticated(self, scope: AuthScope, provider: AuthProvider, cancel=None, *,
                             otp_after: float | None = None, on_wait=None, recheck_after_wait=False) -> AuthResult:
        """Use a step later than otp_after. Optionally recheck identity before reading the new code after a wait."""
        entered = False
        try:
            if self._cancelled(cancel):
                return self._result(scope, AuthStatus.CANCELLED, "CANCELLED")
            if provider.scope != scope:
                raise OtpError("SCOPE_MISMATCH")
            with self._guard:
                if scope in self._inflight:
                    return self._result(scope, AuthStatus.BUSY, "BUSY")
                self._inflight.add(scope)
                entered = True
            result = self._probe_before_code(scope, provider, cancel)
            if result is not None:
                return result
            if self._cancelled(cancel):
                return self._result(scope, AuthStatus.CANCELLED, "CANCELLED")
            challenge = provider.challenge()
            if not isinstance(challenge, TotpChallenge):
                return self._result(scope, AuthStatus.NEEDS_USER_ACTION, "UNSUPPORTED_CHALLENGE")
            if (provider.scope != scope or challenge.scope != scope
                    or challenge.origin != scope.origin):
                raise OtpError("SCOPE_MISMATCH")
            for attempt in range(2):
                if self._cancelled(cancel):
                    return self._result(scope, AuthStatus.CANCELLED, "CANCELLED")
                if provider.scope != scope:
                    raise OtpError("SCOPE_MISMATCH")
                issued_at = self._clock()
                code = self._vault.get_code(scope, challenge.origin, at=issued_at)
                if self._cancelled(cancel):
                    return self._result(scope, AuthStatus.CANCELLED, "CANCELLED")
                now = self._clock()
                if (not math.isfinite(issued_at) or not math.isfinite(now) or now < issued_at
                        or not math.isfinite(code.valid_for) or code.valid_for <= 0
                        or (otp_after is not None and issued_at < otp_after)):
                    return self._result(scope, AuthStatus.NEEDS_USER_ACTION, "OTP_WINDOW_UNAVAILABLE")
                remaining = issued_at + code.valid_for - now
                if remaining <= 0:
                    if otp_after is not None and attempt == 0:
                        continue
                    return self._result(scope, AuthStatus.NEEDS_USER_ACTION, "OTP_WINDOW_UNAVAILABLE")
                fresh_step = otp_after is None or issued_at // code.period > otp_after // code.period
                if fresh_step and remaining >= 5:
                    break
                if attempt:
                    return self._result(scope, AuthStatus.NEEDS_USER_ACTION, "OTP_WINDOW_UNAVAILABLE")
                if on_wait is not None:
                    on_wait()
                self._wait(remaining, cancel)
                if recheck_after_wait:
                    result = self._probe_before_code(scope, provider, cancel)
                    if result is not None:
                        return result
            if self._cancelled(cancel):
                return self._result(scope, AuthStatus.CANCELLED, "CANCELLED")
            if provider.scope != scope:
                raise OtpError("SCOPE_MISMATCH")
            submitted = self._checked_result(scope, provider, provider.submit_otp(code.value))
            if self._cancelled(cancel):
                return self._result(scope, AuthStatus.CANCELLED, "CANCELLED")
            if submitted.status != AuthStatus.READY:
                return submitted
            verified = self._checked_result(scope, provider, provider.probe())
            if self._cancelled(cancel):
                return self._result(scope, AuthStatus.CANCELLED, "CANCELLED")
            return verified
        except OtpError as exc:
            if not isinstance(exc.code, str):
                return self._result(scope, AuthStatus.FAILED, "INTERNAL_ERROR")
            if exc.code == "NOT_CONFIGURED":
                return self._result(scope, AuthStatus.NOT_CONFIGURED, "NOT_CONFIGURED")
            if exc.code in {"SCOPE_MISMATCH", "ORIGIN_MISMATCH", "UNSAFE_VAULT_PATH"}:
                return self._result(scope, AuthStatus.PERMISSION_DENIED, exc.code)
            if exc.code == "INVALID_PROVIDER_RESULT":
                return self._result(scope, AuthStatus.FAILED, "INVALID_PROVIDER_RESULT")
            return self._result(scope, AuthStatus.FAILED, "INTERNAL_ERROR")
        except Exception:
            return self._result(scope, AuthStatus.FAILED, "INTERNAL_ERROR")
        finally:
            if entered:
                with self._guard:
                    self._inflight.discard(scope)
