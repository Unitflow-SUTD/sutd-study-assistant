"""Observe school enrollment status and handle the known confirmation form."""
import time
from urllib.parse import urljoin, urlsplit

from playwright.sync_api import Error as BrowserError

from unitflow_otp.school import LOGIN_ORIGIN, _origin


_CONFIRMATION_DOM = r"""({origin, account, code}) => {
  const visible = e => !!(e && e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden');
  if (window.top !== window || location.origin !== origin ||
      !location.pathname.startsWith('/idp/authenticators/setup/')) return 'WAITING';
  const identities = [...document.querySelectorAll('.identifier,[data-se="identifier"],[data-se="identifier-value"]')]
    .filter(visible).map(e => (e.textContent || '').trim().toLowerCase());
  if (identities.length !== 1 || identities[0] !== account) return 'WAITING';
  const forms = [...document.querySelectorAll('form.oie-enroll-google-authenticator')].filter(visible);
  if (forms.length !== 1) return 'WAITING';
  const form = forms[0];
  const headings = [...form.querySelectorAll('h1,h2,h3,[data-se="o-form-head"]')]
    .filter(visible).map(e => e.textContent || '').join(' ');
  if (!/google\s*authenticator/i.test(headings) || !/set\s*up|enroll|设置|設定/i.test(headings)) return 'WAITING';
  if ([...form.querySelectorAll('.o-form-error-container')]
      .some(e => visible(e) && (e.textContent || '').trim())) return 'REJECTED';
  const inputs = [...form.querySelectorAll('input[name="credentials.passcode"]')].filter(visible);
  const controls = [...form.querySelectorAll('.google-authenticator-verify')].filter(visible);
  if (inputs.length !== 1) return 'WAITING';
  const input = inputs[0], control = controls.length === 1 ? controls[0] : null;
  const destination = new URL(form.action || location.href, location.href);
  if (destination.origin !== origin || destination.username || destination.password ||
      (form.target && form.target !== '_self')) return 'WAITING';
  const post = form.method.toLowerCase() === 'post';
  const ready = post && !input.disabled && !input.readOnly && ['text','tel'].includes(input.type) &&
    control && !control.disabled && control.getAttribute('aria-disabled') !== 'true';
  if (!code) return {state: ready ? 'READY' : 'WAITING', document:location.href, action:post ? destination.href : null};
  if (!ready) return 'WAITING';
  const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
  setter.call(input, code);
  input.dispatchEvent(new Event('input', {bubbles:true}));
  input.dispatchEvent(new Event('change', {bubbles:true}));
  control.click();
  return 'SUBMITTED';
}"""


_REGISTERED_ON_SETTINGS = r"""({origin, account, path, afterSubmission}) => {
  if (window.top !== window || location.origin !== origin || location.pathname.replace(/\/$/, '') !== path)
    return false;
  const visible = e => e.getClientRects().length > 0 && getComputedStyle(e).visibility === 'visible';
  const text = e => (e.textContent || '').replace(/\s+/g, ' ').trim();
  const named = (selector, name) => {
    const matches = [...document.querySelectorAll(selector)].filter(e => visible(e) && name.test(text(e)));
    return matches.filter(e => !matches.some(other => other !== e && e.contains(other)));
  };

  const fields = 'dt,dd,th,td,div,span,p,label,strong,b,h1,h2,h3,h4,h5,h6,[role="heading"]';
  const identities = [...document.querySelectorAll('.identifier,[data-se="identifier"],[data-se="identifier-value"]')]
    .filter(visible).map(text).filter(Boolean);
  // The account settings screen often identifies its owner in the Personal Information panel.
  for (const label of named(fields, /^Okta username$/i)) {
    let field = label;
    while (!field.nextElementSibling && field.parentElement && text(field.parentElement) === text(label))
      field = field.parentElement;
    const value = field.nextElementSibling;
    if (value && visible(value)) {
      const login = value.matches('input') ? value.value : text(value);
      if (login) identities.push(login.trim());
    }
  }
  if (!identities.every(value => value.toLowerCase() === account)) return false;
  const securityTitle = /^(?:[✓✔]\s*)?(?:security methods|安全验证方式|安全驗證方式|安全方法|安全验证方法)$/i;
  const sections = named('h1,h2,h3,h4,h5,h6,[role="heading"],header,legend,div,span', securityTitle);
  const controlSelector = 'button,a,[role="button"],input[type="button"],input[type="submit"]';
  const factors = named(fields, /^Google Authenticator$/i).filter(e => !e.closest(controlSelector));
  const controls = row => [...row.querySelectorAll(controlSelector)].filter(visible);
  function methodControl(factor, panel) {
    const term = factor.closest('dt');
    if (term) {
      const value = term.nextElementSibling;
      if (term.previousElementSibling?.tagName === 'DT' || value?.tagName !== 'DD') return null;
      const actions = controls(value);
      return actions.length === 1 ? actions[0] : null;
    }
    const rowBoundary = factor.closest('tr,li,[role="row"],[role="listitem"]');
    const isTitle = node => node?.contains(factor) && text(node) === text(factor);
    const isTitleNote = node => node?.matches('small') && isTitle(node.previousElementSibling);
    const labelColumn = column => {
      if (isTitle(column) || isTitleNote(column)) return true;
      if (!column.contains(factor)) return false;
      const note = column.lastElementChild;
      if (isTitleNote(note) && text(column).replace(/\s+/g, '') === (text(factor) + text(note)).replace(/\s+/g, ''))
        return true;
      // A plain row may append its enrollment date to the factor name.
      const lines = column.innerText.trim().split(/\n+/).map(line => line.trim());
      return lines.length === 2 && lines[0] === text(factor) && /^(Added|Enrolled|Registered|Last used)\s+/i.test(lines[1]);
    };
    for (let row = factor.parentElement; row && row !== panel; row = row.parentElement) {
      if (row.matches('dl,ul,ol,tbody,table,[role="list"],[role="rowgroup"]')) return null;
      const actions = controls(row);
      if (!actions.length) {
        if (row === rowBoundary) return null;
        continue;
      }
      if (actions.length !== 1) return null;
      const action = actions[0];
      // The only control in a group can belong to a neighboring factor.
      let branch = action;
      while (branch.parentElement !== row) branch = branch.parentElement;
      if (branch.contains(factor) || text(branch) !== text(action)) return null;
      if (row === rowBoundary || (factor.id && row.getAttribute('aria-labelledby') === factor.id)) return action;
      return [...row.children].every(child => child === branch || !visible(child) || !text(child) || labelColumn(child))
        ? action : null;
    }
    return null;
  }
  let registered = false;
  const actionLabel = action => text(action) || action.value || action.getAttribute('aria-label') || '';
  const setupGoogle = /^(?:Set\s*up|设置|設定)\s+Google Authenticator$/i;
  const pageControls = controls(document);
  if (pageControls.some(action => setupGoogle.test(actionLabel(action)) || setupGoogle.test(action.getAttribute('aria-label') || '')))
    return false;
  for (const factor of factors) {
    let panel = sections.length === 1 ? sections[0].parentElement : null;
    while (panel && panel !== document.body && !panel.contains(factor)) panel = panel.parentElement;
    const action = methodControl(factor, panel || document.body);
    if (!action) continue;
    const label = actionLabel(action);
    if (/^(Set\s*up|设置|設定)(\s+Google Authenticator)?$/i.test(label)) return false;
    registered = factors.length === 1 && panel && panel !== document.body &&
      /^(Remove|移除|删除)(\s+Google Authenticator)?$/i.test(label);
  }
  if (registered) return identities.length ? 'REGISTERED' : 'CHECK_REGISTERED';
  if (!afterSubmission) return false;
  // Once this form has submitted, a populated methods page can trigger a fresh
  // login test even when the school's layout cannot identify the Google row.
  const rendered = document.body?.innerText || '';
  const methodAction = /^(?:Remove|Set\s*up)\b|^(?:移除|删除|设置|設定)/i;
  if ((sections.length || rendered.split(/\n/).some(line => securityTitle.test(line.trim()))) &&
      /Google\s+Authenticator|Okta\s+Verify/i.test(rendered) &&
      (pageControls.some(action => methodAction.test(actionLabel(action))) ||
       rendered.split(/\n/).some(line => methodAction.test(line.trim())))) {
    return identities.length ? 'TEST_LOGIN' : 'CHECK_TEST';
  }
  return false;
}"""

# Some settings pages show only a display name. Ask the same school's signed-in
# user endpoint and return only a match flag to Unitflow.
_SETTINGS_ACCOUNT_MATCHES = r"""async ({origin, account, path}) => {
  const onSettings = () => window.top === window && location.origin === origin &&
    location.pathname.replace(/\/$/, '') === path;
  if (!onSettings()) return null;
  try {
    const response = await fetch('/api/v1/users/me', {credentials:'same-origin', mode:'same-origin',
      redirect:'error', cache:'no-store', headers:{Accept:'application/json'}, signal:AbortSignal.timeout(2500)});
    if (!response.ok) return null;
    const login = (await response.json())?.profile?.login;
    if (!onSettings() || typeof login !== 'string' || !login.trim()) return null;
    return login.trim().toLowerCase() === account;
  } catch { return null; }
}"""


class GoogleEnrollmentConfirmation:
    def __init__(self, page, scope):
        self.page, self.scope = page, scope
        self.attempted = False
        self.submission_received = False
        self._form = self._request = None
        self._next_account_check = 0
        self._settings_account_conflict = False

    def observe(self):
        result = self._run(None)
        self._form = result if isinstance(result, dict) else None
        return self._form['state'] if self._form else result

    def __enter__(self):
        self.page.on('request', self._on_request)
        self.page.on('response', self._on_response)
        return self

    def __exit__(self, *_):
        self.page.remove_listener('request', self._on_request)
        self.page.remove_listener('response', self._on_response)
        self._form = self._request = None

    def _on_request(self, request):
        # Associate the submission with the previously matched account and Google enrollment form.
        # Okta's widget posts its passcode via IDX even when the HTML form has a different action.
        if (not self._form or request.method != 'POST' or request.redirected_from is not None
                or request.url not in (self._form['action'], LOGIN_ORIGIN + '/idp/idx/challenge/answer')
                or request.resource_type not in ('fetch', 'xhr', 'document')):
            return
        try:
            if request.frame == self.page.main_frame and request.frame.url == self._form['document']:
                self._request = request
                self.submission_received = False
        except BrowserError:
            pass

    def _on_response(self, response):
        if self._request is None or response.request is not self._request:
            return
        self._request = None
        self.submission_received = 200 <= response.status < 300
        if response.request.resource_type == 'document' and response.status in (302, 303):
            target = urljoin(response.url, response.header_value('location') or '')
            self.submission_received = _origin(target) == LOGIN_ORIGIN and urlsplit(target).path.rstrip('/') in (
                '/enduser/settings', '/account-settings/home', '/app/UserHome', '/enduser/dashboard')

    def settings_status(self, *, after_submission=False):
        """REGISTERED requires account and method evidence. TEST_LOGIN only starts independent proof."""
        url = self.page.url
        if _origin(url) != LOGIN_ORIGIN:
            return None
        path = urlsplit(url).path.rstrip("/")
        if path not in ("/enduser/settings", "/account-settings/home"):
            return None
        expected = {'origin': LOGIN_ORIGIN, 'account': self.scope.account_ref, 'path': path,
                    'afterSubmission': after_submission}
        try:
            status = self.page.evaluate(_REGISTERED_ON_SETTINGS, expected)
            if not status:
                return 'SETTINGS'
            if status in ('REGISTERED', 'TEST_LOGIN') and not self._settings_account_conflict:
                return status
            if time.monotonic() >= self._next_account_check:
                self._next_account_check = time.monotonic() + 10
                matches = self.page.evaluate(_SETTINGS_ACCOUNT_MATCHES, expected)
                if matches is not None:
                    self._settings_account_conflict = not matches
                if matches:
                    return 'REGISTERED' if status in ('REGISTERED', 'CHECK_REGISTERED') else 'TEST_LOGIN'
        except BrowserError:
            # A redirect or partially rendered settings page may be replaced on the next poll.
            return None
        return 'TEST_LOGIN' if after_submission and not self._settings_account_conflict else 'SETTINGS'

    def submit(self, code):
        if self.attempted or self._request is not None or self.submission_received:
            return False
        # Navigation can interrupt the click result; do not submit a second code.
        self.attempted = True
        return self._run(code) == 'SUBMITTED'

    def _run(self, code):
        if self.page.is_closed() or _origin(self.page.url) != LOGIN_ORIGIN:
            return 'WAITING'
        try:
            return self.page.evaluate(_CONFIRMATION_DOM,
                {'origin': LOGIN_ORIGIN, 'account': self.scope.account_ref, 'code': code})
        except BrowserError:
            return 'WAITING'
