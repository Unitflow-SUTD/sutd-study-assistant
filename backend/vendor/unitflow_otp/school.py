"""Conservative eDimension identity probe and Google Authenticator form adapter.

The caller owns Playwright and its thread. The separate password helper handles
explicitly supplied existing credentials; enrollment and other MFA remain with
the user. This module never exports browser storage or saves secrets.
"""
from __future__ import annotations

import re
import json
import threading
import time
from urllib.parse import urlsplit

from .contracts import AuthResult, AuthScope, AuthStatus, OtpError, TotpChallenge

SCHOOL_ORIGIN = "https://edimension.sutd.edu.sg"
LOGIN_ORIGIN = "https://ease.sutd.edu.sg"
IDENTITY_URL = SCHOOL_ORIGIN + "/learn/api/public/v1/users/me"
_ANSWER_URL = LOGIN_ORIGIN + "/idp/idx/challenge/answer"


def _unique_json(data):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError
            result[key] = value
        return result
    return json.loads(data, object_pairs_hook=pairs)


def _terminal_otp_success(payload, scope):
    """Recognize public Okta IDX terminal response shapes, not generic HTTP 200.

    Source: okta/okta-signin-widget playground/mocks/data/idp/idx/success*.json
    and src/v3/src/mocks/response/idp/idx/challenge/answer/google-auth-verify-success.json.
    Unknown remediations need a human and cannot activate a pending key.
    """
    if not isinstance(payload, dict) or payload.get("version") != "1.0.0" or payload.get("intent") != "LOGIN":
        return False
    user_envelope = payload.get("user")
    user = user_envelope.get("value") if isinstance(user_envelope, dict) else None
    if (not isinstance(user, dict) or not isinstance(user.get("id"), str) or not user["id"]
            or not isinstance(user.get("identifier"), str)
            or user["identifier"].casefold() != scope.account_ref.casefold()):
        return False
    if payload.get("messages") or payload.get("errorCode") or payload.get("error"):
        return False
    remediation = payload.get("remediation", {})
    steps = remediation.get("value", []) if isinstance(remediation, dict) else None
    if not isinstance(steps, list):
        return False
    candidates = []
    if payload.get("success") is not None:
        candidates.append(payload["success"])
    if payload.get("successWithInteractionCode") is not None:
        candidates.append(payload["successWithInteractionCode"])
    candidates.extend(steps)
    if len(candidates) != 1 or not isinstance(candidates[0], dict):
        return False
    success = candidates[0]
    if _origin(success.get("href")) != LOGIN_ORIGIN:
        return False
    if success.get("name") == "success-redirect":
        return success.get("method", "GET") == "GET"
    if success.get("name") == "issue" and success.get("method") == "POST":
        values = success.get("value")
        return (isinstance(values, list) and
                sum(isinstance(item, dict) and item.get("name") == "grant_type"
                    and item.get("value") == "interaction_code" for item in values) == 1
                and sum(isinstance(item, dict) and item.get("name") == "interaction_code"
                        and isinstance(item.get("value"), str) and bool(item["value"])
                        for item in values) == 1)
    return False


class _OtpAcceptance:
    """Observe only our own bounded challenge request and its exact response.

    Request bodies and responses stay transient inside this process, are never
    exported, and are discarded when the submission attempt ends.
    """
    def __init__(self, page, scope, code):
        self.page, self.scope, self._code = page, scope, code
        self._request = None
        self._response = None
        self._complete = False
        self.accepted = False
        self._listening = []

    def start(self):
        try:
            for event, handler in (("request", self._on_request), ("response", self._on_response)):
                self.page.on(event, handler)
                self._listening.append((event, handler))
        except Exception:
            self.close()

    def close(self):
        for event, handler in self._listening:
            try:
                self.page.remove_listener(event, handler)
            except Exception:
                pass
        self._listening.clear()
        self._code = None
        self._request = None
        self._response = None

    def _on_request(self, request):
        body = payload = None
        try:
            if (self._complete or self._request is not None or request.url != _ANSWER_URL
                    or request.method != "POST" or request.frame != self.page.main_frame
                    or request.redirected_from is not None or request.resource_type not in {"xhr", "fetch"}):
                return
            body = request.post_data
            if not isinstance(body, str) or not 0 < len(body) <= 16384:
                return
            payload = _unique_json(body)
            if (isinstance(payload, dict) and isinstance(payload.get("credentials"), dict)
                    and payload["credentials"].get("passcode") == self._code):
                self._request = request
                self._code = None
        except Exception:
            pass
        finally:
            body = payload = None

    def _on_response(self, response):
        # Do no nested Playwright I/O inside its event callback: body() may yield
        # back to the caller before this callback finishes. Inspect explicitly
        # after the identity probe instead, while retaining only this response.
        try:
            if self._complete or self._request is None or response.request is not self._request:
                return
            self._complete = True
            self._response = response
        except Exception:
            self._complete = True

    def check(self):
        body = payload = None
        response = self._response
        self._response = None
        try:
            if response is None:
                return
            if response.url != _ANSWER_URL or response.status != 200:
                return
            media = response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
            if media not in {"application/json", "application/ion+json"}:
                return
            body = response.body()
            if not isinstance(body, bytes) or not 0 < len(body) <= 65536:
                return
            payload = _unique_json(body)
            self.accepted = _terminal_otp_success(payload, self.scope)
        except Exception:
            self.accepted = False
        finally:
            body = payload = response = None


def school_scope(username: str) -> AuthScope:
    if (not isinstance(username, str)
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._@-]{0,127}", username)
            or username.count("@") > 1
            or ("@" in username and username.split("@", 1)[1].lower()
                not in {"sutd.edu.sg", "mymail.sutd.edu.sg"})):
        raise OtpError("INVALID_SCOPE")
    return AuthScope("sutd-edimension", username.lower(), LOGIN_ORIGIN)


def _origin(url: str) -> str | None:
    try:
        parsed = urlsplit(url)
        if (parsed.scheme != "https" or parsed.username is not None
                or parsed.password is not None or parsed.port not in (None, 443)
                or not parsed.hostname):
            return None
        return "https://" + parsed.hostname.lower()
    except (ValueError, TypeError):
        return None


def classify_identity(scope, status, response_url, content_type, payload):
    """Only the exact school identity endpoint can prove the expected account."""
    result = lambda state, code: AuthResult(scope, state, code)
    try:
        parsed = urlsplit(response_url)
        exact = (_origin(response_url) == SCHOOL_ORIGIN
                 and parsed.path == "/learn/api/public/v1/users/me"
                 and not parsed.query and not parsed.fragment)
    except (ValueError, TypeError):
        exact = False
    if not exact or scope.provider != "sutd-edimension" or scope.origin != LOGIN_ORIGIN:
        return result(AuthStatus.PERMISSION_DENIED, "ORIGIN_MISMATCH")
    if status == 401 or status in {301, 302, 303, 307, 308}:
        return result(AuthStatus.NEEDS_USER_ACTION, "LOGIN_REQUIRED")
    if status == 403:
        return result(AuthStatus.PERMISSION_DENIED, "PERMISSION_DENIED")
    if status in {408, 429} or isinstance(status, int) and 500 <= status < 600:
        return result(AuthStatus.NETWORK_ERROR, "NETWORK_ERROR")
    if (status != 200 or not isinstance(content_type, str)
            or content_type.split(";", 1)[0].strip().lower() != "application/json"
            or not isinstance(payload, dict)
            or not isinstance(payload.get("id"), str) or not payload["id"].strip()
            or not isinstance(payload.get("userName"), str) or not payload["userName"].strip()):
        return result(AuthStatus.FAILED, "INVALID_IDENTITY_RESPONSE")
    if payload["userName"].casefold() != scope.account_ref.casefold():
        return result(AuthStatus.PERMISSION_DENIED, "ACCOUNT_MISMATCH")
    return result(AuthStatus.READY, "READY")


# Read a deliberately small subset of DOM metadata, never password/OTP values,
# hidden tokens, QR codes, scripts, cookies or whole-page HTML.
_FORM_STATE = r"""() => {
  const visible = e => !!(e && e.getClientRects().length &&
      getComputedStyle(e).visibility !== 'hidden');
  const forms = [...document.querySelectorAll('form')].filter(visible);
  const matches = [];
  for (const f of forms) {
    const headings = [...f.querySelectorAll('h1,h2,h3,[data-se="o-form-head"]')]
        .filter(visible).map(e => (e.textContent || '').trim()).join(' ');
    const google = /google\s*authenticator/i.test(headings);
    const enrollment = /set\s*up|enroll|scan|设置|設定|注册|註冊/i.test(headings);
    const inputs = [...f.querySelectorAll(
        'input[name="credentials.passcode"],input[name="passCode"],input[name="answer"]')]
        .filter(e => visible(e) && !e.disabled && !e.readOnly &&
          ['text','tel','number','password'].includes(e.type));
    const buttons = [...f.querySelectorAll('input[type="submit"],button[type="submit"]')]
        .filter(e => visible(e) && !e.disabled);
    if (google && !enrollment && inputs.length === 1 && buttons.length === 1) {
      matches.push({formIndex:[...document.querySelectorAll('form')].indexOf(f),
        field:inputs[0].name});
    }
  }
  const identity = [...document.querySelectorAll(
    '.identifier,[data-se="identifier"],[data-se="identifier-value"]')]
    .filter(visible).map(e => (e.textContent || '').trim()).filter(Boolean);
  const password = [...document.querySelectorAll('input[type="password"]')]
      .some(e => visible(e) && (e.autocomplete === 'current-password' ||
        !['answer','passCode','credentials.passcode'].includes(e.name)));
  return {matches,identity,password};
}"""

_SUBMIT = """({code, account, origin, expected}) => {
  const read = (""" + _FORM_STATE + """);
  const destinationOK = (form, button) => {
    try {
      const rawAction = button.hasAttribute('formaction') ? button.getAttribute('formaction') : form.action;
      const destination = new URL(rawAction || location.href, location.href);
      const target = (button.hasAttribute('formtarget') ? button.formTarget : form.target) || '_self';
      const method = (button.hasAttribute('formmethod') ? button.formMethod : form.method).toLowerCase();
      return destination.origin === origin && !destination.username && !destination.password &&
          ['', '_self'].includes(target.toLowerCase()) && method === 'post';
    } catch (_) { return false; }
  };
  const valid = () => {
    if (location.origin !== origin || window.top !== window) return false;
    const state = read();
    return !state.password && state.matches.length === 1 && state.identity.length > 0 &&
      state.identity.every(value => value.toLowerCase() === account) &&
      JSON.stringify(state.matches[0]) === JSON.stringify(expected);
  };
  if (!valid()) return false;
  const form = document.querySelectorAll('form')[expected.formIndex];
  const field = form.querySelector('input[name="' + expected.field + '"]');
  const visible = e => !!(e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden');
  const buttons = [...form.querySelectorAll('input[type="submit"],button[type="submit"]')]
      .filter(e => visible(e) && !e.disabled);
  const button = buttons[0];
  if (!button || !destinationOK(form, button)) return false;
  Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(field, code);
  field.dispatchEvent(new Event('input', {bubbles:true}));
  field.dispatchEvent(new Event('change', {bubbles:true}));
  if (!valid() || !field.isConnected || !button.isConnected || field.form !== form ||
      field.value !== code || button.form !== form || button.disabled ||
      !destinationOK(form, button)) return false;
  form.requestSubmit(button);
  return true;
}"""


class SchoolProvider:
    def __init__(self, scope, context, page, timeout_s=30):
        if school_scope(scope.account_ref) != scope:
            raise OtpError("INVALID_SCOPE")
        if type(timeout_s) not in (int, float) or not 1 <= timeout_s <= 60:
            raise OtpError("INVALID_CONFIG")
        self.scope, self.context, self.page = scope, context, page
        self.timeout_s = timeout_s
        self.auto_submitted = False
        self.otp_accepted = False
        self._otp_consumed = False
        self._owner = threading.get_ident()

    def _check_owner(self):
        if self._owner != threading.get_ident():
            raise OtpError("WRONG_BROWSER_THREAD")

    def probe(self):
        self._check_owner()
        response = None
        try:
            response = self.context.request.get(IDENTITY_URL, timeout=10000,
                max_redirects=0, fail_on_status_code=False)
            media = response.headers.get("content-type", "")
            payload = None
            # Bound parsing; HTML/redirect bodies never count as login proof.
            if (response.status == 200 and media.split(";", 1)[0].strip().lower() == "application/json"):
                body = response.body()
                if len(body) <= 65536:
                    import json
                    try:
                        payload = json.loads(body)
                    except (ValueError, UnicodeError):
                        pass
            return classify_identity(self.scope, response.status, response.url, media, payload)
        except Exception:
            return AuthResult(self.scope, AuthStatus.NETWORK_ERROR, "NETWORK_ERROR")
        finally:
            if response is not None:
                try:
                    response.dispose()
                except Exception:
                    pass

    def _state(self):
        self._check_owner()
        if self.page.is_closed():
            return {"stage": "BROWSER_CLOSED"}
        if self.page.url == "about:blank":
            return {"stage": "PAGE_LOADING"}
        origin = _origin(self.page.url)
        if origin not in {SCHOOL_ORIGIN, LOGIN_ORIGIN}:
            return {"stage": "UNRECOGNISED_ORIGIN"}
        if origin != LOGIN_ORIGIN:
            return {"stage": "SCHOOL_PAGE"}
        try:
            state = self.page.evaluate(_FORM_STATE)
        except Exception:
            return {"stage": "PAGE_LOADING"}
        identity = state.get("identity", [])
        # Account identity must be visible on the challenge itself. A value on a
        # previously visited password page does not authorize a different form.
        account_ok = bool(identity) and all(
            isinstance(item, str) and item.casefold() == self.scope.account_ref.casefold()
            for item in identity)
        matches = state.get("matches", [])
        if len(matches) == 1 and account_ok and not state.get("password"):
            return {"stage": "GOOGLE_TOTP", "match": matches[0]}
        if matches and not account_ok:
            return {"stage": "VERIFY_ACCOUNT_MANUALLY"}
        return {"stage": "PASSWORD_REQUIRED" if state.get("password") else "USER_ACTION_REQUIRED"}

    def observe(self):
        """Public fixed stage only; never expose account labels or page contents."""
        return {"stage": self._state()["stage"], "auto_submitted": self.auto_submitted}

    def challenge(self):
        if self._otp_consumed or self._state()["stage"] != "GOOGLE_TOTP":
            return None
        return TotpChallenge(self.scope, LOGIN_ORIGIN)

    def submit_otp(self, code):
        self._check_owner()
        result = lambda state, message: AuthResult(self.scope, state, message)
        if self._otp_consumed:
            return result(AuthStatus.NEEDS_USER_ACTION, "OTP_ALREADY_ATTEMPTED")
        if not isinstance(code, str) or not re.fullmatch(r"[0-9]{6}", code):
            return result(AuthStatus.NEEDS_USER_ACTION, "UNSUPPORTED_OTP_FORMAT")
        # Recheck after broker clock/window waits. One synchronous page task
        # prevents a navigation between the final origin check and code entry.
        state = self._state()
        if state["stage"] != "GOOGLE_TOTP":
            return result(AuthStatus.NEEDS_USER_ACTION, "USER_ACTION_REQUIRED")
        self._otp_consumed = True  # Consumed before any potentially ambiguous input.
        acceptance = _OtpAcceptance(self.page, self.scope, code)
        acceptance.start()
        try:
            try:
                sent = self.page.evaluate(_SUBMIT, {"code": code,
                    "account": self.scope.account_ref, "origin": LOGIN_ORIGIN,
                    "expected": state["match"]})
                if sent is not True:
                    return result(AuthStatus.NEEDS_USER_ACTION, "USER_ACTION_REQUIRED")
                self.auto_submitted = True
            except Exception:
                return result(AuthStatus.NEEDS_USER_ACTION, "USER_ACTION_REQUIRED")
            deadline = time.monotonic() + self.timeout_s
            while time.monotonic() < deadline:
                verified = self.probe()
                if verified.status == AuthStatus.READY or verified.status == AuthStatus.PERMISSION_DENIED:
                    return verified
                if self.page.is_closed():
                    return result(AuthStatus.NEEDS_USER_ACTION, "USER_ACTION_REQUIRED")
                self.page.wait_for_timeout(1000)
            return result(AuthStatus.NEEDS_USER_ACTION, "OTP_NOT_CONFIRMED")
        finally:
            acceptance.check()
            self.otp_accepted = self.auto_submitted and acceptance.accepted
            acceptance.close()
            code = None
