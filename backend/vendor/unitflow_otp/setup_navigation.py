"""Narrow EASE setup navigation without reading keys or confirming enrollment."""
from __future__ import annotations

from .school import LOGIN_ORIGIN, SCHOOL_ORIGIN, _origin, school_scope

SETTINGS_URL = LOGIN_ORIGIN + "/enduser/settings"
_RESULTS = frozenset({"SETTINGS_READY", "NEEDS_LOGIN", "NOT_READY", "BLOCKED"})
_ONBOARDING_RESULTS = _RESULTS | {"DASHBOARD_READY", "GOOGLE_SETUP"}
_START_RESULTS = frozenset({"SETUP_STARTED", "SETUP_UNCERTAIN", "ALREADY_BOUND", "NOT_READY", "BLOCKED"})


_SETTINGS_STATE = r"""({origin, account, scroll}) => {
  if (window.top !== window || location.origin !== origin) return 'BLOCKED';
  const visible = e => !!(e && e.getClientRects().length &&
    getComputedStyle(e).visibility !== 'hidden');
  const text = e => (e.textContent || '').replace(/\s+/g, ' ').trim();
  const headings = [...document.querySelectorAll('h1,h2,h3,h4,[role="heading"]')].filter(visible);
  if (account) {
    const identity = [...document.querySelectorAll(
      '.identifier,[data-se="identifier"],[data-se="identifier-value"]')]
      .filter(visible).map(text).filter(Boolean);
    if (!identity.every(value => value.toLowerCase() === account)) return 'BLOCKED';
  }
  const settingsPath = ['/enduser/settings', '/account-settings/home'].includes(
    location.pathname.replace(/\/$/, ''));
  if (settingsPath) {
    const security = headings.filter(e => /^(security methods|安全验证方式|安全驗證方式|安全方法|安全验证方法)$/i.test(text(e)));
    const labels = [...document.querySelectorAll('span,label,p,div,h3,h4,td')]
      .filter(e => visible(e) && /^google\s+authenticator$/i.test(text(e)) &&
        ![...e.children].some(child => /^google\s+authenticator$/i.test(text(child))));
    if (security.length === 1 && labels.length === 1) {
      // Require a shared settings container below body, without selecting any
      // Set up/Remove button, reading a QR, or touching a settings form.
      let container = security[0].parentElement;
      while (container && container !== document.body && !container.contains(labels[0]))
        container = container.parentElement;
      if (container && container !== document.body) {
        if (scroll) {
          if (window.top !== window || location.origin !== origin) return 'BLOCKED';
          labels[0].scrollIntoView({block:'center', behavior:'instant'});
        }
        return 'SETTINGS_READY';
      }
    }
  }
  if ([...document.querySelectorAll('input[type="password"][autocomplete="current-password"]')].some(visible) ||
      headings.some(e => /ease.*login|verify it.s you with a security method|使用.*安全.*验证|验证.*身份/i.test(text(e))))
    return 'NEEDS_LOGIN';
  return 'NOT_READY';
}"""


_ONBOARDING_STATE = """({origin, account, action, accountVerified}) => {
  const settings = (""" + _SETTINGS_STATE + r""");
  const visible = e => !!(e && e.getClientRects().length &&
    getComputedStyle(e).visibility !== 'hidden');
  const text = e => (e.textContent || '').replace(/\s+/g, ' ').trim();
  if (window.top !== window || location.origin !== origin) return 'BLOCKED';
  const identities = [...document.querySelectorAll(
    '.identifier,[data-se="identifier"],[data-se="identifier-value"]')]
    .filter(visible).map(text).filter(Boolean);
  if (!identities.every(value => value.toLowerCase() === account)) return 'BLOCKED';
  const accountMatched = identities.length === 1 && identities[0].toLowerCase() === account;
  const forms = [...document.querySelectorAll('form.oie-enroll-google-authenticator')].filter(visible);
  if (action === 'inspect' && location.pathname.startsWith('/idp/authenticators/setup/') &&
      forms.length === 1 && accountMatched) {
    const headings = [...forms[0].querySelectorAll('h1,h2,h3,[data-se="o-form-head"]')]
      .filter(visible).map(text).join(' ');
    if (/google\s*authenticator/i.test(headings) && /set\s*up|enroll|设置|設定/i.test(headings))
      return 'GOOGLE_SETUP';
  }
  const current = settings({origin, account, scroll:false});
  if (action === 'inspect') {
    if (current !== 'NOT_READY') return current;
    // Positive dashboard controls distinguish a completed sign-in from an
    // in-progress authentication redirect. Do not inspect page HTML or secrets.
    const dashboardPath = ['/', '/app/UserHome', '/enduser/dashboard'].includes(
      location.pathname.replace(/\/$/, '') || '/');
    const myApps = [...document.querySelectorAll('a,h1,h2,[role="heading"]')]
      .some(e => visible(e) && /^(my apps|我的应用|我的應用)$/i.test(text(e)));
    const search = [...document.querySelectorAll('input[placeholder],input[aria-label]')]
      .some(e => visible(e) && /^(search your apps|搜索.*应用|搜尋.*應用)$/i.test(
        e.getAttribute('placeholder') || e.getAttribute('aria-label') || ''));
    const accountControl = accountMatched || [...document.querySelectorAll('a[href]')].some(e => {
      try {
        const url = new URL(e.getAttribute('href'), location.href);
        return url.origin === origin && !url.username && !url.password &&
          ['/enduser/settings', '/login/signout'].includes(url.pathname.replace(/\/$/, ''));
      } catch (_) { return false; }
    });
    return dashboardPath && myApps && search && accountControl ? 'DASHBOARD_READY' : 'NOT_READY';
  }
  if (action !== 'start' || current !== 'SETTINGS_READY')
    return current === 'BLOCKED' ? 'BLOCKED' : 'NOT_READY';
  // A stored browser profile is not proof of which account is signed in.
  // The caller may supply an already verified current EASE identity instead of a
  // visible identifier, which the school's settings header does not always show.
  if (!accountMatched && accountVerified !== true) return 'NOT_READY';
  const headings = [...document.querySelectorAll('h1,h2,h3,h4,[role="heading"]')].filter(visible);
  const security = headings.filter(e => /^(security methods|安全验证方式|安全驗證方式|安全方法|安全验证方法)$/i.test(text(e)));
  const labels = [...document.querySelectorAll('span,label,p,div,h3,h4,td')]
    .filter(e => visible(e) && /^google\s+authenticator$/i.test(text(e)) &&
      ![...e.children].some(child => /^google\s+authenticator$/i.test(text(child))));
  if (security.length !== 1 || labels.length !== 1) return 'NOT_READY';
  let container = security[0].parentElement;
  while (container && container !== document.body && !container.contains(labels[0]))
    container = container.parentElement;
  if (!container || container === document.body) return 'NOT_READY';
  let row = labels[0].parentElement;
  while (row && row !== container) {
    const controls = [...row.querySelectorAll('a,button,input[type="button"],input[type="submit"]')].filter(visible);
    if (controls.length) {
      // Stop at the first control-bearing ancestor. Never expand into another
      // factor's row or infer that a Remove/reset control means "Set up".
      if (controls.some(e => /^(remove|删除|移除)$/i.test(text(e) || e.value || '')))
        return 'ALREADY_BOUND';
      if (controls.length !== 1) return 'NOT_READY';
      const control = controls[0];
      if (!/^(set\s+up|设置|設定)$/i.test(text(control) || control.value || '') ||
          control.disabled || control.getAttribute('aria-disabled') === 'true') return 'NOT_READY';
      let safe = ['BUTTON','INPUT'].includes(control.tagName) && control.type === 'button';
      if (control.tagName === 'A') {
        const raw = control.getAttribute('href');
        try {
          const destination = new URL(raw, location.href);
          safe = raw === '#' || (destination.origin === origin && !destination.username &&
            !destination.password && destination.pathname.startsWith('/idp/authenticators/setup/'));
        } catch (_) { safe = false; }
        if (control.target && control.target.toLowerCase() !== '_self') safe = false;
        if (control.hasAttribute('download')) safe = false;
      }
      if (!safe || !control.isConnected || window.top !== window || location.origin !== origin ||
          settings({origin, account, scroll:false}) !== 'SETTINGS_READY') return 'NOT_READY';
      control.click();
      return 'SETUP_STARTED';
    }
    row = row.parentElement;
  }
  return 'NOT_READY';
}"""


def _account(scope):
    if scope is None:
        return None
    if school_scope(scope.account_ref) != scope:
        raise ValueError
    return scope.account_ref


def _inspect(page, *, scope=None, scroll=False) -> str:
    try:
        if page.is_closed() or _origin(page.url) != LOGIN_ORIGIN:
            return "BLOCKED"
        result = page.evaluate(_SETTINGS_STATE,
            {"origin": LOGIN_ORIGIN, "account": _account(scope), "scroll": bool(scroll)})
        return result if isinstance(result, str) and result in _RESULTS else "BLOCKED"
    except Exception:
        return "NOT_READY"


def navigate_settings(page, *, scope=None) -> str:
    """Open only the observed school settings URL; never activate a factor."""
    try:
        _account(scope)
        if page.is_closed() or (page.url != "about:blank" and
                _origin(page.url) not in {LOGIN_ORIGIN, SCHOOL_ORIGIN}):
            return "BLOCKED"
        try:
            page.goto(SETTINGS_URL, wait_until="domcontentloaded", timeout=30000)
        except Exception:
            # A legitimate SSO redirect can interrupt navigation. Inspect only
            # the resulting trusted page, not exception text or redirect data.
            pass
        return _inspect(page, scope=scope, scroll=True)
    except Exception:
        return "BLOCKED"


def locate_google_setup(page, *, scope=None) -> bool:
    """Scroll to the known Google entry without clicking its setup control."""
    return _inspect(page, scope=scope, scroll=True) == "SETTINGS_READY"


def _onboarding(page, scope, *, action, account_verified=False):
    try:
        account = _account(scope)
    except Exception:
        return "BLOCKED"
    try:
        if not account or page.is_closed() or _origin(page.url) != LOGIN_ORIGIN:
            return "BLOCKED"
        result = page.evaluate(_ONBOARDING_STATE, {"origin": LOGIN_ORIGIN,
            "account": account, "action": action, "accountVerified": account_verified is True})
        allowed = _ONBOARDING_RESULTS if action == "inspect" else _START_RESULTS
        return result if isinstance(result, str) and result in allowed else "BLOCKED"
    except Exception:
        # A click may have succeeded before navigation destroyed the execution
        # context. Its outcome is ambiguous; the caller must not click again.
        return "SETUP_UNCERTAIN" if action == "start" else "NOT_READY"


def inspect_setup_page(page, *, scope):
    """Return fixed onboarding states without reading setup keys or page bodies."""
    return _onboarding(page, scope, action="inspect")


def start_google_setup(page, *, scope, account_verified=False):
    """Open the exact Google Set up entry once per caller-owned flow.

    ``account_verified`` requires proof of the current expected EASE account,
    never a stored profile or an eDimension session, which may be a different
    signed-in account. Production callers without EASE proof must leave it False.
    SETUP_UNCERTAIN consumes the attempt: continue observing without clicking again.
    Reauthentication and final enrollment confirmation remain user-operated.
    """
    return _onboarding(page, scope, action="start", account_verified=account_verified)
