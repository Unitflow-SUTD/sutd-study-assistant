"""One-shot selection of the enrolled Google factor on the verified EASE page.

DOM contract: Okta Sign-In Widget v2 AuthenticatorVerifyOptions.js and
SelectAuthenticatorVerifyView.js. This helper selects a challenge only; it
never reads a password, a setup key, an OTP, or a browser/session token.
"""
from __future__ import annotations

import threading

from .contracts import OtpError
from .school import LOGIN_ORIGIN, SCHOOL_ORIGIN, _origin, school_scope


_SELECTION_STATE = r"""({account, origin}) => {
  const visible = e => {
    if (!e || !e.getClientRects().length) return false;
    if (e.closest('[inert]')) return false;
    for (let node = e; node; node = node.parentElement) {
      const s = getComputedStyle(node);
      if (s.visibility === 'hidden' || s.opacity === '0') return false;
    }
    return true;
  };
  const text = e => (e.textContent || '').replace(/\s+/g, ' ').trim();
  if (window.top !== window || location.origin !== origin) return {kind:'blocked'};
  if (/enroll|setup|set-up|reset|recover|unlock|enduser\/settings|account-settings/i.test(location.pathname))
    return {kind:'blocked'};
  const forms = [...document.querySelectorAll('form')];
  const verifyHeading = value => /^verify it['’]s you with a security method$/i.test(value);
  const matches = forms.filter(visible).filter(form => {
    const titles = [...form.querySelectorAll('h1,h2,h3,[data-se="o-form-head"]')]
      .filter(visible).map(text);
    return titles.filter(verifyHeading).length === 1 &&
      !titles.some(value => /set\s*up|enroll|reset|recover|unlock|设置|重置|恢复|注册/i.test(value));
  });
  if (!matches.length) return {kind:'waiting'};
  if (matches.length !== 1) return {kind:'blocked'};
  const identity = [...document.querySelectorAll(
    '.identifier,[data-se="identifier"],[data-se="identifier-value"]')]
    .filter(visible).map(text).filter(Boolean);
  if (!identity.length || !identity.every(value => value.toLowerCase() === account))
    return {kind:'blocked'};
  if ([...document.querySelectorAll('input[type="password"],input[name="credentials.passcode"],input[name="passCode"],input[name="answer"]')]
      .some(visible)) return {kind:'blocked'};
  const form = matches[0];
  const lists = [...form.querySelectorAll('.authenticator-verify-list')].filter(visible);
  if (lists.length !== 1 || form.querySelector('.authenticator-enroll-list')) return {kind:'blocked'};
  const rows = [...lists[0].querySelectorAll('.authenticator-row')];
  const google = rows.filter(visible).filter(row => {
    const labels = [...row.querySelectorAll('.authenticator-label')].filter(visible);
    return labels.length === 1 && /^google\s+authenticator$/i.test(text(labels[0]));
  });
  if (!google.length) return {kind:'waiting'};
  if (google.length !== 1) return {kind:'blocked'};
  const row = google[0];
  const controls = [...row.querySelectorAll('.authenticator-button .select-factor')].filter(visible);
  if (controls.length !== 1) return {kind:'blocked'};
  const control = controls[0];
  if (!/^select$/i.test(text(control)) || control.disabled ||
      control.getAttribute('aria-disabled') === 'true' || control.closest('.disabled,[aria-disabled="true"]'))
    return {kind:'blocked'};
  let safe = control.tagName === 'BUTTON' && control.type === 'button';
  if (control.tagName === 'A') {
    const href = control.getAttribute('href');
    safe = href === '#' && (!control.target || control.target.toLowerCase() === '_self') &&
      !control.hasAttribute('download');
  }
  if (!safe || !control.isConnected || !form.contains(control)) return {kind:'blocked'};
  return {kind:'ready', formIndex:forms.indexOf(form), rowIndex:rows.indexOf(row)};
}"""


_SELECT_FACTOR = """({account, origin, expected}) => {
  const inspect = (""" + _SELECTION_STATE + """);
  const visible = e => {
    if (!e || !e.getClientRects().length || e.closest('[inert]')) return false;
    for (let node = e; node; node = node.parentElement) {
      const s = getComputedStyle(node);
      if (s.visibility === 'hidden' || s.opacity === '0') return false;
    }
    return true;
  };
  const valid = () => {
    const state = inspect({account, origin});
    return state.kind === 'ready' && state.formIndex === expected.formIndex &&
      state.rowIndex === expected.rowIndex;
  };
  if (!valid()) return false;
  const form = document.querySelectorAll('form')[expected.formIndex];
  const list = [...form.querySelectorAll('.authenticator-verify-list')]
    .find(visible);
  const row = list.querySelectorAll('.authenticator-row')[expected.rowIndex];
  const control = [...row.querySelectorAll('.authenticator-button .select-factor')]
    .find(visible);
  if (!valid() || !control || !control.isConnected || !row.contains(control)) return false;
  control.click();
  return true;
}"""


class GoogleFactorSelector:
    """Choose once per browser phase; a local credential must exist at the caller.

    A successful click is only navigation, never evidence that an OTP was
    accepted. Submission and identity verification remain the provider's job.
    """

    def __init__(self, scope):
        if school_scope(scope.account_ref) != scope:
            raise OtpError("INVALID_SCOPE")
        self.scope = scope
        self._owner = threading.get_ident()
        self.attempted = False
        self.selected = False

    def __repr__(self):
        return f"GoogleFactorSelector(attempted={self.attempted}, selected={self.selected})"

    def attempt(self, page):
        if threading.get_ident() != self._owner:
            return "NEEDS_USER_ACTION"
        if self.attempted:
            return "ALREADY_ATTEMPTED"
        try:
            if school_scope(self.scope.account_ref) != self.scope or page.is_closed():
                return "NEEDS_USER_ACTION"
            if page.url == "about:blank" or _origin(page.url) == SCHOOL_ORIGIN:
                return "NOT_READY"
            if _origin(page.url) != LOGIN_ORIGIN:
                return "NEEDS_USER_ACTION"
            state = page.evaluate(_SELECTION_STATE,
                {"account": self.scope.account_ref, "origin": LOGIN_ORIGIN})
        except Exception:
            # Navigation can invalidate a read before any click is attempted.
            return "NOT_READY"
        if isinstance(state, dict) and state == {"kind": "waiting"}:
            return "NOT_READY"
        if (not isinstance(state, dict) or set(state) != {"kind", "formIndex", "rowIndex"}
                or state.get("kind") != "ready"
                or any(type(state[key]) is not int or not 0 <= state[key] <= 100
                       for key in ("formIndex", "rowIndex"))):
            return "NEEDS_USER_ACTION"
        # Consume before evaluating a click: a navigation error may arrive after
        # the school's handler has already sent its selection request.
        self.attempted = True
        try:
            self.selected = page.evaluate(_SELECT_FACTOR, {"account": self.scope.account_ref,
                "origin": LOGIN_ORIGIN, "expected": state}) is True
        except Exception:
            self.selected = False
        return "SELECTED" if self.selected else "NEEDS_USER_ACTION"
