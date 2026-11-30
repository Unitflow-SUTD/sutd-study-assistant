"""Preserve the automatic OTP proof before the school redirects the browser."""
from __future__ import annotations

import re
import time
from types import SimpleNamespace

from playwright.sync_api import Error

from . import bootstrap  # noqa: F401
from unitflow_otp.contracts import AuthResult, AuthStatus
from unitflow_otp.factor_selection import GoogleFactorSelector as UpstreamGoogleFactorSelector
from unitflow_otp.factor_selection import _SELECTION_STATE as _UPSTREAM_SELECTION_STATE, _SELECT_FACTOR as _UPSTREAM_SELECT_FACTOR
from unitflow_otp.school import SchoolProvider as UpstreamSchoolProvider, _ANSWER_URL, _FORM_STATE, _OtpAcceptance


def bilingual_factor_script(script):
    # Okta login_zh_CN.properties: oie.select.authenticators.verify.title / oie.verify.authenticator.button.text.
    # https://github.com/okta/okta-signin-widget/blob/master/packages/@okta/i18n/src/properties/login_zh_CN.properties
    replacements = {
        r"/^verify it['’]s you with a security method$/i":
            r"/^(?:verify it['’]s you with a security method|使用安全方法验证您的身份)$/i",
        r"/^select$/i": r"/^(?:select|选择)$/i",
    }
    for source, adapted in replacements.items():
        if script.count(source) != 1:
            raise ValueError("The upstream factor selector changed; review the label adapter.")
        script = script.replace(source, adapted)
    return script


_SELECTION_STATE = bilingual_factor_script(_UPSTREAM_SELECTION_STATE)
_SELECT_FACTOR = bilingual_factor_script(_UPSTREAM_SELECT_FACTOR)
_LOCALIZED_FACTOR_SCRIPTS = {
    _UPSTREAM_SELECTION_STATE: _SELECTION_STATE,
    _UPSTREAM_SELECT_FACTOR: _SELECT_FACTOR,
}


# The Chinese switch label is oie.verification.switch.authenticator from the same resource.
_SWITCH_FROM_PUSH = r"""({account, origin, click}) => {
  if (window.top !== window || location.origin !== origin ||
      /enroll|setup|set-up|reset|recover|unlock|enduser\/settings/i.test(location.pathname)) return false;
  const visible = node => !!(node && node.getClientRects().length &&
      getComputedStyle(node).visibility !== 'hidden');
  if (![...document.querySelectorAll('.okta-verify-push-challenge')].some(visible)) return false;
  const identities = [...document.querySelectorAll(
    '.identifier,[data-se="identifier"],[data-se="identifier-value"]')].filter(visible);
  if (!identities.length || !identities.every(node => node.textContent.trim().toLowerCase() === account)) return false;
  const links = [...document.querySelectorAll('a.js-switchAuthenticator[data-se="switchAuthenticator"]')]
    .filter(visible);
  if (links.length !== 1) return false;
  const link = links[0];
  if (link.getAttribute('href') !== '#' || !['', '_self'].includes(link.target.toLowerCase()) ||
      link.getAttribute('aria-disabled') === 'true' ||
      !/^(?:verify with something else|用其他方式验证)$/i.test(link.textContent.trim())) return false;
  if (click) link.click();
  return true;
}"""


class _LocalizedFactorPage:
    """Localize the DOM scripts while retaining every upstream selector guard."""
    def __init__(self, page):
        self.page = page

    def __getattr__(self, name):
        return getattr(self.page, name)

    def evaluate(self, script, options):
        return self.page.evaluate(_LOCALIZED_FACTOR_SCRIPTS.get(script, script), options)


class GoogleFactorSelector(UpstreamGoogleFactorSelector):
    """Return from Okta's default push page, then use the existing Google selector."""
    def __init__(self, scope):
        super().__init__(scope)
        self.switch_attempted = False

    def attempt(self, page, *, allow_switch_from_push=True):
        result = super().attempt(_LocalizedFactorPage(page))
        if result != "NOT_READY" or self.switch_attempted or not allow_switch_from_push:
            return result
        options = {"account": self.scope.account_ref, "origin": self.scope.origin, "click": False}
        try:
            if page.evaluate(_SWITCH_FROM_PUSH, options):
                self.switch_attempted = True
                page.evaluate(_SWITCH_FROM_PUSH, {**options, "click": True})
        except Error:
            return "NOT_READY"
        return result


class SchoolLoginProvider(UpstreamSchoolProvider):
    def __init__(self, scope, context, page, timeout_s=30, *, on_submitted=None, retry_of=None):
        super().__init__(scope, context, page, timeout_s=timeout_s)
        self.on_submitted = on_submitted
        self.submitted_at = None
        self.retry_of = retry_of

    def probe(self):
        # The SDK first probes here immediately after submitting the school form.
        if self.auto_submitted and self.submitted_at is None:
            self.submitted_at = time.time()
            if self.on_submitted is not None:
                self.on_submitted()
        return super().probe()

    def submit_otp(self, code):
        if self.retry_of is not None and not self.retry_of.otp_window_rejected():
            return AuthResult(self.scope, AuthStatus.NEEDS_USER_ACTION, "USER_ACTION_REQUIRED")
        return super().submit_otp(code)

    def otp_window_rejected(self):
        if not self.auto_submitted or self.otp_accepted:
            return False
        try:
            return self.page.evaluate(_OTP_WINDOW_REJECTED,
                                      {"origin": self.scope.origin, "account": self.scope.account_ref})
        except Error:
            return False

    def observe(self):
        state = super().observe()
        if state["stage"] != "USER_ACTION_REQUIRED":
            return state
        # Read visible labels only. The identity probe still decides whether the session is usable.
        try:
            challenge = self.page.locator("form.okta-verify-push-challenge:visible, form.okta-verify-totp-challenge:visible")
            okta_heading = self.page.get_by_role("heading", name="Verify with Okta Verify", exact=True)
            if challenge.count() or okta_heading.count():
                state["stage"] = "OKTA_VERIFY_CHALLENGE"
                return state
            title = re.compile(r"^(?:Verify it['’]s you with a security method|使用安全方法验证您的身份)$", re.I)
            chooser = self.page.locator("form:visible").filter(has=self.page.get_by_text(title).filter(visible=True))
            if (chooser.count() == 1 and chooser.get_by_text("Okta Verify", exact=True).filter(visible=True).count()
                    and not chooser.get_by_text("Google Authenticator", exact=True).filter(visible=True).count()):
                state["stage"] = "OKTA_VERIFY_CHOICE"
        except Error:
            pass  # The school can navigate between these read-only observations.
        return state


# Use the same Google form and account checks as the submission itself.
_OTP_WINDOW_REJECTED = r"""({origin, account}) => {
  if (window.top !== window || location.origin !== origin) return false;
  const state = (""" + _FORM_STATE + r""")();
  if (state.password || state.matches.length !== 1 || !state.identity.length ||
      !state.identity.every(value => value.toLowerCase() === account)) return false;
  const form = document.forms[state.matches[0].formIndex];
  const errors = form.querySelectorAll(
    '.okta-form-input-error, .o-form-input-error, .o-form-error-container, [role="alert"], [data-se="o-form-input-error"]');
  const staleMessages = [
    'each code can only be used once. please wait for a new code and try again.',
    'the code has expired. please try again.', 'the code has expired.', 'code expired.',
    'your verification code has expired. please enter a new code.',
    '验证码已过期。请重试。', '验证码已过期，请重试。',
    '每个验证码只能使用一次。请等待新的验证码，然后重试。'
  ];
  return [...errors].some(node => node.getClientRects().length && getComputedStyle(node).visibility !== 'hidden' &&
    staleMessages.includes(node.innerText.replace(/\s+/g, ' ').trim().toLowerCase()));
}"""


class ScanLoginProvider(SchoolLoginProvider):
    def __init__(self, scope, context, page, on_submitted, *, retry_of=None):
        # Keep the SDK's immediate receipt check short. The scan owns the longer,
        # cancellable wait for eDimension in this same browser.
        super().__init__(scope, context, page, timeout_s=2, on_submitted=on_submitted, retry_of=retry_of)


class SchoolProvider(SchoolLoginProvider):
    def retry_rejected_proof(self, broker, cancel):
        retry = SchoolProvider(self.scope, self.context, self.page, timeout_s=self.timeout_s,
                               on_submitted=self.on_submitted, retry_of=self)
        result = broker.ensure_authenticated(self.scope, retry, cancel=cancel,
                                             otp_after=self.submitted_at, recheck_after_wait=True)
        # Onboarding promotes the pending key only with a receipt for its own submission.
        self.otp_accepted = retry.auto_submitted and retry.otp_accepted
        return result

    def submit_otp(self, code):
        acceptance = _OtpAcceptance(self.page, self.scope, code)
        finished = False

        def capture(route):
            nonlocal finished
            request = route.request
            acceptance._on_request(request)
            if acceptance._request is not request:
                route.fallback()
                return
            response = None
            try:
                response = route.fetch(max_redirects=0, timeout=self.timeout_s * 1000)
                acceptance._on_response(SimpleNamespace(request=request, url=response.url,
                    status=response.status, headers=response.headers, body=response.body))
                # Read before fulfill: navigation can discard Chromium's response resource.
                acceptance.check()
                route.fulfill(response=response)
            except Error:
                acceptance.accepted = False
                route.abort()
            finally:
                if response is not None:
                    response.dispose()
                finished = True

        self.page.route(_ANSWER_URL, capture)
        try:
            result = super().submit_otp(code)
            # Synchronous Playwright callbacks can yield while the caller resumes.
            deadline = time.monotonic() + self.timeout_s
            while acceptance._request is not None and not finished and time.monotonic() < deadline:
                if self.page.is_closed():
                    break
                self.page.wait_for_timeout(25)
            self.otp_accepted = self.auto_submitted and finished and acceptance.accepted
            return result
        finally:
            self.page.unroute(_ANSWER_URL, capture)
            acceptance.close()
            code = None
