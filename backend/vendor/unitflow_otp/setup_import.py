"""Trusted local import from a user-opened school authenticator setup page.

Never use this helper on a chat image. No QR, browser state, page HTML, logging,
network request, enrollment submission or verification-field entry is involved.
The caller must keep Playwright protocol logging and tracing disabled.
"""
from __future__ import annotations

from urllib.parse import urlsplit

from .contracts import OtpError
from .school import LOGIN_ORIGIN, _origin, school_scope
from .totp import TotpConfig


_SETUP_DOM = r"""({account, origin, action}) => {
  const visible = e => !!(e && e.getClientRects().length &&
    getComputedStyle(e).visibility !== 'hidden');
  const inspect = () => {
    if (window.top !== window || location.origin !== origin ||
        !location.pathname.startsWith('/idp/authenticators/setup/')) return null;
    const forms = [...document.querySelectorAll('form.oie-enroll-google-authenticator')].filter(visible);
    if (forms.length !== 1) return null;
    const form = forms[0];
    const headings = [...form.querySelectorAll('h1,h2,h3,[data-se="o-form-head"]')]
      .filter(visible).map(e => (e.textContent || '').trim()).join(' ');
    if (!/google\s*authenticator/i.test(headings) ||
        !/set\s*up|enroll|设置|設定/i.test(headings)) return null;
    const identities = [...document.querySelectorAll(
      '.identifier,[data-se="identifier"],[data-se="identifier-value"]')].filter(visible);
    if (identities.length !== 1 ||
        (identities[0].textContent || '').trim().toLowerCase() !== account) return null;
    return form;
  };
  const form = inspect();
  if (!form) return {stage:'UNAVAILABLE'};
  if (action === 'next') {
    const choices = [...form.querySelectorAll('.google-authenticator-next')].filter(visible);
    if (choices.length !== 1) return false;
    const next = choices[0];
    const safeButton = ['BUTTON','INPUT'].includes(next.tagName) && next.type === 'button';
    const safeLink = next.tagName === 'A' && next.getAttribute('href') === '#';
    if ((!safeButton && !safeLink) || next.disabled ||
        next.classList.contains('google-authenticator-verify') || inspect() !== form) return false;
    next.click();
    return true;
  }
  const keys = [...form.querySelectorAll('.shared-secret')].filter(visible);
  if (keys.length > 1) return {stage:'UNAVAILABLE'};
  if (keys.length === 1) {
    const node = keys[0];
    let secret;
    if (node.tagName === 'SPAN') secret = node.textContent;
    else if (node.tagName === 'INPUT' && node.type === 'text' && node.readOnly) secret = node.value;
    else return {stage:'UNAVAILABLE'};
    if (inspect() !== form) return {stage:'UNAVAILABLE'};
    return {stage:'READY', secret:(secret || '').trim()};
  }
  const links = [...form.querySelectorAll('a.cannot-scan-link')].filter(visible);
  if (links.length !== 1 || links[0].getAttribute('href') !== '#') return {stage:'WAITING'};
  if (action === 'reveal' && inspect() === form) {
    links[0].click();
    return {stage:'WAITING'};
  }
  return {stage:'NEEDS_REVEAL'};
}"""


def _check(page, scope):
    try:
        if school_scope(scope.account_ref) != scope:
            raise OtpError("SCOPE_MISMATCH")
    except (AttributeError, OtpError):
        raise OtpError("SCOPE_MISMATCH") from None
    try:
        if page.is_closed():
            raise OtpError("SETUP_KEY_UNAVAILABLE")
        if _origin(page.url) != LOGIN_ORIGIN:
            raise OtpError("ORIGIN_MISMATCH")
        if not urlsplit(page.url).path.startswith("/idp/authenticators/setup/"):
            raise OtpError("SETUP_KEY_UNAVAILABLE")
    except OtpError:
        raise
    except Exception:
        raise OtpError("SETUP_KEY_UNAVAILABLE") from None


def read_setup_config(page, scope, reveal=True) -> TotpConfig:
    """Read just the visible setup-key element into trusted process memory.

    ``reveal`` may activate the known local Can't scan view once. At most six
    500ms waits are used. This does not register or confirm the school factor.
    No secret or upstream exception text is included in an error.
    """
    _check(page, scope)
    revealed = False
    result = None
    try:
        for attempt in range(7):
            _check(page, scope)
            result = page.evaluate(_SETUP_DOM, {
                "account": scope.account_ref, "origin": LOGIN_ORIGIN, "action": "read"})
            if not isinstance(result, dict):
                break
            stage = result.get("stage")
            if stage == "READY" and set(result) == {"stage", "secret"}:
                try:
                    return TotpConfig(result["secret"])
                except OtpError:
                    raise OtpError("SETUP_KEY_UNAVAILABLE") from None
            if stage == "NEEDS_REVEAL":
                if not reveal or revealed:
                    break
                _check(page, scope)
                page.evaluate(_SETUP_DOM, {"account": scope.account_ref,
                    "origin": LOGIN_ORIGIN, "action": "reveal"})
                revealed = True
            elif stage != "WAITING":
                break
            if attempt < 6:
                page.wait_for_timeout(500)
        raise OtpError("SETUP_KEY_UNAVAILABLE")
    except OtpError:
        raise
    except Exception:
        raise OtpError("SETUP_KEY_UNAVAILABLE") from None
    finally:
        result = None


def advance_to_confirmation(page, scope) -> bool:
    """Open only the known local Next view; never fill or submit verification."""
    try:
        _check(page, scope)
        return page.evaluate(_SETUP_DOM, {"account": scope.account_ref,
            "origin": LOGIN_ORIGIN, "action": "next"}) is True
    except Exception:
        return False
