"""One-shot, memory-only password entry for the verified EASE login form."""
from __future__ import annotations

import threading

from .contracts import OtpError
from .school import LOGIN_ORIGIN, SCHOOL_ORIGIN, _origin, school_scope


_PASSWORD_STATE = r"""({account, origin}) => {
  const visible = e => !!(e && e.getClientRects().length &&
      getComputedStyle(e).visibility !== 'hidden');
  const enabled = e => visible(e) && !e.disabled && !e.readOnly;
  if (window.top !== window || location.origin !== origin) return {kind:'blocked'};
  if (/reset|recover|enroll|change.?password/i.test(location.pathname)) return {kind:'blocked'};
  if ([...document.querySelectorAll('input[autocomplete="new-password"]')].some(visible))
    return {kind:'blocked'};
  const captcha = document.querySelector(
    '.g-recaptcha,.h-captcha,[data-sitekey],iframe[src*="recaptcha"],iframe[src*="hcaptcha"],input[name*="captcha" i]');
  if (captcha) return {kind:'blocked'};
  const passwords = [...document.querySelectorAll('input[type="password"]')].filter(visible);
  const matches = [];
  const forms = [...document.querySelectorAll('form')];
  for (const form of forms.filter(visible)) {
    const headings = [...form.querySelectorAll('h1,h2,h3,[data-se="o-form-head"]')]
      .filter(visible).map(e => (e.textContent || '').replace(/\s+/g, ' ').trim());
    const known = headings.some(text => text.toLowerCase() ===
      'ease (enhanced access & secure entry) login');
    if (!known || headings.some(text => /reset|recover|enroll|change|set up|设置|修改|重置/i.test(text))) continue;
    const users = [...form.querySelectorAll('input[name="identifier"][autocomplete="username"]')]
      .filter(e => enabled(e) && ['text','email'].includes(e.type));
    const secrets = [...form.querySelectorAll(
      'input[name="credentials.passcode"][type="password"][autocomplete="current-password"]')].filter(enabled);
    const submits = [...form.querySelectorAll('input[type="submit"],button[type="submit"]')]
      .filter(e => visible(e) && !e.disabled);
    if (users.length === 1 && secrets.length === 1 && submits.length === 1 && passwords.length === 1) {
      const identity = [...document.querySelectorAll(
        '.identifier,[data-se="identifier"],[data-se="identifier-value"]')]
        .filter(visible).map(e => (e.textContent || '').trim()).filter(Boolean);
      if (!identity.every(value => value.toLowerCase() === account)) return {kind:'blocked'};
      matches.push({kind:'ready', formIndex:forms.indexOf(form)});
    }
  }
  if (matches.length === 1) return matches[0];
  return {kind:passwords.length ? 'blocked' : 'waiting'};
}"""


_PASSWORD_SUBMIT = """({account, password, origin, expected}) => {
  const read = (""" + _PASSWORD_STATE + """);
  const sameState = () => {
    const state = read({account, origin});
    return state.kind === 'ready' && state.formIndex === expected.formIndex;
  };
  if (!sameState()) return false;
  const form = document.querySelectorAll('form')[expected.formIndex];
  const user = form.querySelector('input[name="identifier"][autocomplete="username"]');
  const secret = form.querySelector('input[name="credentials.passcode"][type="password"][autocomplete="current-password"]');
  const visible = e => !!(e && e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden');
  const button = [...form.querySelectorAll('input[type="submit"],button[type="submit"]')]
      .filter(e => visible(e) && !e.disabled)[0];
  const destinationOK = () => {
    try {
      const raw = button.hasAttribute('formaction') ? button.getAttribute('formaction') : form.action;
      const destination = new URL(raw || location.href, location.href);
      const target = (button.hasAttribute('formtarget') ? button.formTarget : form.target) || '_self';
      const method = (button.hasAttribute('formmethod') ? button.formMethod : form.method).toLowerCase();
      return destination.origin === origin && !destination.username && !destination.password &&
        target.toLowerCase() === '_self' && method === 'post';
    } catch (_) { return false; }
  };
  const refsOK = () => sameState() && form.isConnected && user.isConnected && secret.isConnected &&
    button.isConnected && document.querySelectorAll('form')[expected.formIndex] === form &&
    user.form === form && secret.form === form && button.form === form &&
    form.querySelector('input[name="identifier"][autocomplete="username"]') === user &&
    form.querySelector('input[name="credentials.passcode"][type="password"][autocomplete="current-password"]') === secret &&
    visible(user) && visible(secret) && visible(button) &&
    [...form.querySelectorAll('input[type="submit"],button[type="submit"]')]
      .filter(e => visible(e) && !e.disabled)[0] === button && !user.disabled && !user.readOnly &&
    !secret.disabled && !secret.readOnly && !button.disabled && destinationOK();
  const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
  const change = field => {
    field.dispatchEvent(new Event('input', {bubbles:true}));
    field.dispatchEvent(new Event('change', {bubbles:true}));
  };
  const discard = () => { try { setter.call(secret, ''); } catch (_) {} return false; };
  if (!refsOK()) return false;
  setter.call(user, account);
  change(user);
  // A username event may replace the form or change the credential destination.
  // Revalidate BEFORE the password reaches any page input.
  if (!refsOK() || user.value !== account) return false;
  setter.call(secret, password);
  change(secret);
  if (!refsOK() || user.value !== account || secret.value !== password) return discard();
  form.requestSubmit(button);
  return true;
}"""


class PasswordLogin:
    """Consume an existing password once; callers clear it in their finally block.

    The password is never saved, placed in a URL or returned in status metadata.
    Python cannot guarantee erasure of immutable strings from process memory.
    """

    def __init__(self, scope, password):
        if school_scope(scope.account_ref) != scope:
            raise OtpError("INVALID_SCOPE")
        if not isinstance(password, str) or not 1 <= len(password) <= 4096 or "\0" in password:
            raise OtpError("INVALID_PASSWORD")
        self.scope = scope
        self._password = password
        self._owner = threading.get_ident()
        self.attempted = False
        self.submitted = False

    def __repr__(self):
        return f"PasswordLogin(attempted={self.attempted}, submitted={self.submitted})"

    def clear(self):
        self._password = None

    def attempt(self, page):
        if threading.get_ident() != self._owner:
            return "NEEDS_USER_ACTION"
        if self.attempted:
            return "ALREADY_ATTEMPTED"
        if self._password is None:
            return "NEEDS_USER_ACTION"
        try:
            if school_scope(self.scope.account_ref) != self.scope or page.is_closed():
                self.clear()
                return "NEEDS_USER_ACTION"
            if page.url == "about:blank" or _origin(page.url) == SCHOOL_ORIGIN:
                return "NOT_READY"
            if _origin(page.url) != LOGIN_ORIGIN:
                self.clear()
                return "NEEDS_USER_ACTION"
            metadata = page.evaluate(_PASSWORD_STATE,
                {"account": self.scope.account_ref, "origin": LOGIN_ORIGIN})
            if not isinstance(metadata, dict) or metadata.get("kind") not in {"ready", "waiting"}:
                self.clear()
                return "NEEDS_USER_ACTION"
            if metadata["kind"] == "waiting":
                return "NOT_READY"
            index = metadata.get("formIndex")
            if type(index) is not int or not 0 <= index <= 100:
                self.clear()
                return "NEEDS_USER_ACTION"
            # Consume BEFORE a potentially ambiguous browser call, never retry.
            self.attempted = True
            try:
                sent = page.evaluate(_PASSWORD_SUBMIT, {"account": self.scope.account_ref,
                    "password": self._password, "origin": LOGIN_ORIGIN,
                    "expected": {"formIndex": index}})
                self.submitted = sent is True
                return "SUBMITTED" if self.submitted else "NEEDS_USER_ACTION"
            finally:
                self.clear()
        except Exception:
            self.clear()
            return "NEEDS_USER_ACTION"
