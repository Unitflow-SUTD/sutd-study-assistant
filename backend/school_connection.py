"""Connect the existing school-auth SDK to the course SDK's owned session."""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path
import re
import threading
import time

from playwright.sync_api import Error as BrowserError

from . import bootstrap  # noqa: F401
from .school_auth import GoogleFactorSelector, ScanLoginProvider, SchoolLoginProvider
from .school_profiles import active_profile
from unitflow.adapters.edimension import Settings, SyncClient
from unitflow.adapters.edimension.api import UltraApi
from unitflow.adapters.edimension.models import ConnectionState, ConnectionStatus, Progress, SyncError
from unitflow.adapters.edimension.session import SessionManager, failure
from unitflow_otp.bindings import BindingStore
from unitflow_otp.broker import AuthBroker
from unitflow_otp.contracts import AuthStatus
from unitflow_otp.password_login import PasswordLogin
from unitflow_otp.school import SchoolProvider, school_scope
from unitflow_otp.school_cli import _on_school_origin


class SchoolConnection:
    """All methods run on one worker; only the cancellation event crosses threads."""

    def __init__(self, application_root: Path, account: str, password: str | None = None,
                 auth_root: Path | None = None, cancel: threading.Event | None = None,
                 on_progress=None, *, password_provider=None, interactive=True):
        scope = school_scope(account.strip())
        root = Path(application_root).resolve()
        settings = Settings(application_dir=root,
                            data_dir=root / ".unitflow" / "accounts" / scope.key,
                            login_timeout_s=600, interactive=interactive)
        self._cancel = cancel if cancel is not None else threading.Event()
        self._notify = on_progress or (lambda event: None)
        self._scope, self._auth_root = scope, auth_root
        self._password_provider = password_provider
        self._create_client(settings, password)
        self._entered = False
        self._connected_for_scan = False

    def _create_client(self, settings, password=None, *, manual=False):
        if manual:
            self._session = ManualSchoolSession(settings, self._cancel, self._notify, self._scope, None, None)
        else:
            self._session = ScopedSession(settings, self._cancel, self._notify,
                                          self._scope, password, self._auth_root, self._password_provider)
        self._client = SyncClient(settings, on_progress=self._notify)
        # The frozen SDK has no session factory; keep this bridge in one place.
        self._client._session = self._session
        self._client._api = UltraApi(self._session)
        self._client._cancel_event = self._cancel

    def __enter__(self):
        if not self._entered:
            if self._client._used:
                self._create_client(self._client.settings)
            self._client.__enter__()
            self._entered = True
        return self

    def __exit__(self, *_):
        self.close()

    def connect(self):
        self.__enter__()
        try:
            courses = self._client.list_courses()
            self._connected_for_scan = True
            return courses
        finally:
            self._session.password = None

    def list_courses(self):
        return self.connect()

    def probe_saved_session(self) -> ConnectionStatus | None:
        """Check the saved account without starting a login or loading courses."""
        data_dir = self._client.settings.data_dir
        if not data_dir.is_dir():
            return None
        with self:
            if not active_profile(data_dir).is_dir():
                return None
            return self._session.probe()

    def scan(self, course_ids, output_dir: Path):
        return self._scan(course_ids, output_dir, manual=False)

    def scan_manual(self, course_ids, output_dir: Path):
        return self._scan(course_ids, output_dir, manual=True)

    def _scan(self, course_ids, output_dir, *, manual):
        reuse_session = self._connected_for_scan and not manual
        self._connected_for_scan = False
        settings = replace(self._client.settings, output_dir=Path(output_dir), interactive=manual)
        if reuse_session and not self._session._context_closed:
            # A school cookie can be valid only in the context that signed in.
            self._session.settings = self._client.settings = settings
            self._session._reauth_used = False
            self._session.scan_otp_retry_used = False
            self._client._courses = None
        else:
            self.close()
            self._create_client(settings, manual=manual)
            self.__enter__()
        return self._client.sync(course_ids, reconcile_courses=True)

    def close(self):
        self._connected_for_scan = False
        self._session.password = None
        if self._entered:
            try:
                self._client.__exit__(None, None, None)
            finally:
                self._entered = False


class ScopedSession(SessionManager):
    """Retain the downloader's context, adding exact-account authentication."""

    def __init__(self, settings, cancel, notify, scope, password, auth_root, password_provider=None):
        super().__init__(settings, cancel, notify)
        self.scope = scope
        self.password = password or None
        self.password_provider = password_provider
        self.auth_root = Path(auth_root).resolve() if auth_root else None
        self._provider = None
        self._visible = False
        self.scan_otp_retry_used = False

    def _launch(self, visible=False):
        # The frozen SDK fixes the profile basename. Redirect only this synchronous
        # launch; the existing lock, manifest and all other operations keep data_dir.
        settings = self.settings
        self.settings = replace(settings, data_dir=active_profile(settings.data_dir).parent)
        try:
            super()._launch(visible=visible)
            self._visible = visible
        finally:
            self.settings = settings

    def probe(self):
        self.check_owner()
        if self.context is None:
            self._launch()
            self.check_cancelled()
        if self._context_closed:
            raise failure(ConnectionState.NEEDS_LOGIN, "LOGIN_CLOSED", "学校登录窗口已关闭，请重新连接。")
        if self._provider is None or self._provider.context is not self.context:
            page = self.context.pages[0] if self.context.pages else self.context.new_page()
            self._provider = SchoolProvider(self.scope, self.context, page, timeout_s=15)
        result = self._provider.probe()
        self._valid = result.status == AuthStatus.READY
        return _connection_status(result)

    def ensure_authenticated(self):
        return self.login()

    def login(self):
        self.check_owner()
        status = self.probe()
        if status.state == ConnectionState.NEEDS_LOGIN and self._visible and not self.settings.interactive:
            # A first scan can inherit the window used for personal verification.
            # Keep a valid session there, but do automatic sign-in only in a hidden context.
            self._launch()
            status = self.probe()
        if status.state == ConnectionState.VALID:
            if not self.settings.interactive:
                self.on_progress(Progress("SCAN_AUTH", message="已复用学校登录会话"))
            return status
        if status.state != ConnectionState.NEEDS_LOGIN:
            raise SyncError(status)
        vault = None
        if self.auth_root is not None:
            store = BindingStore(self.auth_root)
            if store.has_active(self.scope):
                vault = store.active
        if self.settings.interactive:
            self._launch(visible=True)
        page = self.context.pages[0] if self.context.pages else self.context.new_page()
        provider = (SchoolLoginProvider(self.scope, self.context, page, timeout_s=15) if self.settings.interactive
                    else ScanLoginProvider(self.scope, self.context, page, self._otp_submitted))
        self._provider = provider
        try:
            result = authenticate_school(provider, vault, password=self.password,
                password_provider=self.password_provider, interactive=self.settings.interactive,
                cancel=self.cancel_event, on_progress=self.on_progress,
                timeout_s=self.settings.login_timeout_s)
            self._valid = result.status == AuthStatus.READY
            return _connection_status(result)
        except SyncError as error:
            pending = error.status.code == "NEEDS_USER_ACTION" or error.status.state == ConnectionState.NETWORK_ERROR
            if self.settings.interactive or not provider.auto_submitted or not pending:
                raise
            status = self._confirm_scan_login(provider, vault)
            self._valid = status.state == ConnectionState.VALID
            return status
        finally:
            self.password = None
            if not self.settings.interactive:
                if self._provider.otp_accepted:
                    note = "学校已接受 Unitflow 验证码"
                elif self._provider.auto_submitted:
                    note = "Unitflow 验证码已提交"
                else:
                    note = "本次重新登录未提交 Unitflow 验证码"
                note += "，学校已确认当前账号" if self._valid else "，尚未确认当前账号"
                self.on_progress(Progress("SCAN_AUTH", message=note))

    def _otp_submitted(self):
        self.on_progress(Progress("SCAN_CONFIRMING", message="验证码已提交，正在后台等待 eDimension 确认当前账号。"))

    def _confirm_scan_login(self, provider, vault):
        can_retry = vault is not None and not self.scan_otp_retry_used
        status = self._wait_for_school_return(provider, can_retry=can_retry)
        if status is not None:
            return status
        self.scan_otp_retry_used = True
        self.on_progress(Progress("SCAN_AUTH", message="学校提示验证码已过期或已用过，正在后台等待新一组验证码重试一次。"))
        retry = ScanLoginProvider(self.scope, self.context, provider.page, self._otp_submitted, retry_of=provider)
        result = AuthBroker(vault).ensure_authenticated(self.scope, retry, cancel=self.cancel_event,
                                                        otp_after=provider.submitted_at, recheck_after_wait=True)
        if retry.auto_submitted:
            self._provider = retry
        self.check_cancelled()
        if result.status == AuthStatus.READY:
            return _connection_status(result)
        if result.status not in {AuthStatus.NEEDS_USER_ACTION, AuthStatus.NETWORK_ERROR}:
            raise SyncError(_connection_status(result))
        return self._wait_for_school_return(self._provider, can_retry=False)

    def _wait_for_school_return(self, provider, *, can_retry):
        """Return the confirmed account, or None for an explicit, retryable rejection."""
        deadline = time.monotonic() + min(self.settings.login_timeout_s, 45)
        while True:
            self.check_cancelled()
            if self._context_closed or provider.page.is_closed():
                break
            status = _connection_status(provider.probe())
            self.check_cancelled()
            if self._context_closed or provider.page.is_closed():
                break
            if status.state == ConnectionState.VALID:
                return status
            if status.state not in {ConnectionState.NEEDS_LOGIN, ConnectionState.NETWORK_ERROR}:
                raise SyncError(status) from None
            if (can_retry and status.state == ConnectionState.NEEDS_LOGIN
                    and provider.submitted_at is not None and provider.otp_window_rejected()):
                return None
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                if status.state == ConnectionState.NETWORK_ERROR:
                    raise SyncError(status) from None
                break
            self.cancel_event.wait(min(2, remaining))
        raise failure(ConnectionState.NEEDS_LOGIN, "NEEDS_USER_ACTION",
                      "后台尚未确认当前学校账号，请在学校窗口完成验证。") from None

    def _save_verified(self):
        # Reuse only this application's Edge profile, never export auth snapshots.
        pass


class ManualSchoolSession(ScopedSession):
    def ensure_authenticated(self):
        self._launch(visible=True)
        page = self.context.pages[0] if self.context.pages else self.context.new_page()
        self.on_progress(Progress("WAITING_AUTH", message="请在学校窗口完成登录和验证。确认当前账号后将继续扫描。"))
        deadline = time.monotonic() + self.settings.login_timeout_s
        open_school(page)
        while time.monotonic() < deadline:
            self.check_cancelled()
            if self._context_closed or not self.context.pages:
                raise failure(ConnectionState.NEEDS_LOGIN, "LOGIN_CLOSED", "学校窗口已关闭，扫描已停止。")
            status = self.probe()
            if status.state == ConnectionState.VALID:
                self.on_progress(Progress("SCAN_AUTH", message="学校已确认当前账号，正在继续扫描。"))
                return status
            if status.state != ConnectionState.NEEDS_LOGIN:
                raise SyncError(status)
            self.cancel_event.wait(min(1, max(0, deadline - time.monotonic())))
        self.check_cancelled()
        raise failure(ConnectionState.NEEDS_LOGIN, "LOGIN_TIMEOUT", "等待本人完成学校验证超时，扫描已停止。", True)

    def login(self):
        # The SDK calls login again if the already verified session expires during a transfer.
        raise failure(ConnectionState.NEEDS_LOGIN, "SESSION_EXPIRED", "扫描期间学校会话已过期，请重新扫描。")


def open_school(page):
    from unitflow_otp.school import SCHOOL_ORIGIN
    try:
        page.goto(SCHOOL_ORIGIN, wait_until="domcontentloaded", timeout=45000)
    except Exception:
        pass  # School SSO can interrupt the initial navigation.


def advance_school_entry(page, *, terms_submitted=False):
    """Confirm the known first-visit notice, then advance the school entry."""
    if not _on_school_origin(page):
        return "OTHER"
    try:
        notice = page.get_by_text("Privacy, cookies and terms of use", exact=True)
        if notice.count() and notice.first.is_visible():
            accept = page.get_by_text("OK", exact=True)
            if not terms_submitted and accept.count() == 1 and accept.is_visible():
                accept.click(timeout=1500, no_wait_after=True)
                return "TERMS_CONFIRMED"
            return "TERMS_WAITING"
        for entry in (page.get_by_text("SUTD EASE ID", exact=True),
                      page.get_by_role("link", name="SSO Login", exact=True)):
            if entry.count() == 1 and entry.is_visible():
                entry.click(timeout=1500, no_wait_after=True)
                return "SSO_SELECTED"
    except BrowserError:
        pass  # A redirect may replace the entry while it is being inspected.
    return "WAITING"


def authenticate_school(provider, vault, *, password=None, password_provider=None,
                        interactive=True, cancel, on_progress, timeout_s=600, otp_after=None):
    """Authenticate in the caller's context; never open or close a browser here."""
    if not interactive and vault is None:
        raise failure(ConnectionState.NEEDS_LOGIN, "NEEDS_USER_ACTION", "尚未完成 Unitflow 验证器绑定，请先完成首次设置。")
    page, scope = provider.page, provider.scope
    selector = GoogleFactorSelector(scope) if vault is not None else None
    broker = AuthBroker(vault) if vault is not None else None
    password_login = None
    password_requested = attempted = entry_submitted = terms_submitted = False
    proof_retried = False
    waiting_for_okta = False
    last_stage = None
    try:
        open_school(page)
        deadline = time.monotonic() + (timeout_s if interactive else min(timeout_s, 45))
        while time.monotonic() < deadline:
            if cancel.is_set():
                raise failure(ConnectionState.UNKNOWN, "CANCELLED", "操作已取消。")
            if page.is_closed():
                raise failure(ConnectionState.NEEDS_LOGIN, "LOGIN_CLOSED", "学校登录窗口已关闭，请重新连接。")
            if not entry_submitted:
                entry = advance_school_entry(page, terms_submitted=terms_submitted)
                if entry in {"TERMS_CONFIRMED", "TERMS_WAITING"}:
                    if entry == "TERMS_CONFIRMED":
                        terms_submitted = True
                        on_progress(Progress("WAITING_AUTH", message="已确认 Blackboard 使用条款，正在继续学校登录。"))
                    page.wait_for_timeout(250)
                    continue
                if entry == "SSO_SELECTED":
                    entry_submitted = True
                    on_progress(Progress("WAITING_AUTH", message="已选择 SUTD EASE ID，正在进入学校登录。"))
                    page.wait_for_timeout(100)
                    continue
            result = provider.probe()
            if result.status == AuthStatus.READY:
                on_progress(Progress("SESSION", message="学校已确认账号，正在继续任务。"))
                return result
            if result.status != AuthStatus.NEEDS_USER_ACTION:
                raise SyncError(_connection_status(result))
            stage = provider.observe()["stage"]
            if interactive and stage in {"OKTA_VERIFY_CHOICE", "OKTA_VERIFY_CHALLENGE"}:
                waiting_for_okta = True
            if stage == "UNRECOGNISED_ORIGIN":
                raise failure(ConnectionState.PERMISSION_DENIED, "ORIGIN_MISMATCH", "学校登录页面网址不匹配，已停止连接。")
            if stage == "PASSWORD_REQUIRED":
                if password_login is not None and password_login.submitted and password_rejected(page):
                    raise failure(ConnectionState.NEEDS_LOGIN, "INVALID_CREDENTIALS",
                                  "账号或密码错误，请重新输入后再连接。")
                if not password_requested:
                    password_requested = True
                    if not password and password_provider is not None:
                        password = password_provider()
                    if password:
                        password_login = PasswordLogin(scope, password)
                    password = None
                password_step = None
                if password_login is not None and not password_login.attempted:
                    password_step = password_login.attempt(page)
                    if password_step == "SUBMITTED":
                        on_progress(Progress("WAITING_AUTH", message="账号密码已提交，正在完成学校验证。"))
                        page.wait_for_timeout(100)
                        continue
                if not interactive and (password_login is None or password_step == "NEEDS_USER_ACTION"):
                    raise failure(ConnectionState.NEEDS_LOGIN, "NEEDS_USER_ACTION", "学校需要本人输入或更新密码，请选择手动恢复。")
            if selector is not None and not selector.attempted:
                if selector.attempt(page, allow_switch_from_push=not waiting_for_okta) == "SELECTED":
                    on_progress(Progress("WAITING_AUTH", message="已选择验证器，正在完成验证。"))
                    page.wait_for_timeout(100)
                    continue
            otp_result = None
            if broker is not None and not attempted and provider.challenge() is not None:
                attempted = True
                def notify_code_wait():
                    on_progress(Progress("WAITING_AUTH", message="正在等下一组验证码。请保持学校窗口打开，换码后 Unitflow 会自动提交。"))

                otp_result = broker.ensure_authenticated(scope, provider, cancel=cancel, otp_after=otp_after,
                    on_wait=notify_code_wait if otp_after is not None else None)
            elif otp_after is not None and attempted and stage == "GOOGLE_TOTP" and provider.otp_window_rejected():
                if proof_retried or provider.submitted_at is None:
                    raise failure(ConnectionState.NEEDS_LOGIN, "OTP_WINDOW_REJECTED",
                                  "学校仍未通过验证码验证。绑定进度已保存，可点「继续验证连接」再试。", True)
                proof_retried = True
                on_progress(Progress("WAITING_AUTH", message="学校提示验证码已过期或已用过。请保持学校窗口打开，Unitflow 会等下一组验证码自动重试一次。"))
                otp_result = provider.retry_rejected_proof(broker, cancel)
            if otp_result is not None:
                if otp_result.status == AuthStatus.READY:
                    continue
                if otp_result.status != AuthStatus.NEEDS_USER_ACTION:
                    raise SyncError(_connection_status(otp_result))
                if otp_after is not None and otp_result.code == "OTP_WINDOW_UNAVAILABLE":
                    raise failure(ConnectionState.NEEDS_LOGIN, "OTP_WINDOW_REJECTED",
                                  "暂时无法取得有效期足够的新验证码。绑定进度已保存，请核对电脑时间后点「继续验证连接」。", True)
                if not interactive:
                    raise failure(ConnectionState.NEEDS_LOGIN, "NEEDS_USER_ACTION", "自动验证未完成，请选择手动恢复并在学校页面继续。")
            if not interactive and stage == "VERIFY_ACCOUNT_MANUALLY":
                raise failure(ConnectionState.NEEDS_LOGIN, "NEEDS_USER_ACTION", "学校验证页的账号尚未确认，请选择手动恢复。")
            if interactive and stage != last_stage:
                if stage == "OKTA_VERIFY_CHOICE" and waiting_for_okta:
                    on_progress(Progress("WAITING_OKTA_VERIFY", message="请在学校窗口选择 Okta Verify 的验证码或推送，完成本人验证。"))
                elif waiting_for_okta and stage in {"OKTA_VERIFY_CHALLENGE", "USER_ACTION_REQUIRED"}:
                    on_progress(Progress("WAITING_OKTA_VERIFY", message="请按学校窗口的提示完成 Okta Verify 验证。若已发出推送，请在手机上核对本次登录。"))
                elif otp_after is not None and provider.otp_accepted:
                    on_progress(Progress("WAITING_AUTH", message="学校已接受验证码，正在等待 eDimension 确认当前账号。"))
                elif otp_after is not None and provider.auto_submitted and stage == "GOOGLE_TOTP":
                    on_progress(Progress("WAITING_AUTH", message="验证码已提交，请保持学校验证窗口打开。"))
                else:
                    message = ("请在学校页面选择可用的验证方式，手动完成当前验证。"
                               if vault is None else "请在学校窗口完成当前验证，完成后任务会继续。")
                    on_progress(Progress("WAITING_AUTH", message=message))
                last_stage = stage
            page.wait_for_timeout(250)
        if waiting_for_okta:
            raise failure(ConnectionState.NEEDS_LOGIN, "LOGIN_TIMEOUT",
                          "等待学校确认本人登录超时。请从连接管理重试。", True)
        raise failure(ConnectionState.NEEDS_LOGIN, "LOGIN_TIMEOUT" if interactive else "NEEDS_USER_ACTION",
                      "等待学校登录超时，请在连接管理重新连接。" if interactive else
                      "后台自动登录未完成，请选择手动恢复后重试。", True)
    finally:
        password = None
        if password_login is not None:
            password_login.clear()


def password_rejected(page):
    # Okta i18n: E0000004, E0000207 and oie.password.incorrect.message (en / zh-CN).
    # Called only after our submission while the provider still observes the EASE password form.
    message = re.compile(r"^(?:Unable to sign in|Password is incorrect|"
                         r"The username and/or the password you entered is incorrect\. Please try again\.|"
                         r"无法登录|密码不正确|您输入的用户名和/或密码不正确。请重试。)$", re.IGNORECASE)
    try:
        errors = page.locator("form").get_by_text(message)
        return any(errors.nth(index).is_visible() for index in range(errors.count()))
    except BrowserError:
        return False


def _connection_status(result):
    state, message = {
        AuthStatus.READY: (ConnectionState.VALID, "学校账号已确认。"),
        AuthStatus.NOT_CONFIGURED: (ConnectionState.NEEDS_LOGIN, "尚未绑定验证器，请在学校窗口登录。"),
        AuthStatus.NEEDS_USER_ACTION: (ConnectionState.NEEDS_LOGIN, "请在学校窗口完成验证。"),
        AuthStatus.NETWORK_ERROR: (ConnectionState.NETWORK_ERROR, "无法连接学校，请检查网络后重试。"),
        AuthStatus.PERMISSION_DENIED: (ConnectionState.PERMISSION_DENIED, "学校账号或访问权限不匹配。"),
        AuthStatus.BUSY: (ConnectionState.UNKNOWN, "当前账号已有连接任务。"),
        AuthStatus.CANCELLED: (ConnectionState.UNKNOWN, "操作已取消。"),
        AuthStatus.FAILED: (ConnectionState.UNKNOWN, "学校连接未完成，请重新连接。"),
    }[result.status]
    return ConnectionStatus(state, result.code, message, result.status == AuthStatus.NETWORK_ERROR)
