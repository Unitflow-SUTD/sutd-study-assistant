"""Guided school login, binding inspection, staged key, then fresh OTP proof."""
from __future__ import annotations

from contextlib import contextmanager
import math
from pathlib import Path
import threading
import time

from .school_connection import ScopedSession, authenticate_school
from .school_auth import SchoolProvider
from .school_enrollment import GoogleEnrollmentConfirmation
from .school_profiles import active_profile, fresh_profile
from unitflow.adapters.edimension import Settings
from unitflow.adapters.edimension.api import UltraApi
from unitflow.adapters.edimension.models import ConnectionState
from unitflow.adapters.edimension.session import DirectoryLock, failure
from unitflow_otp.bindings import BindingStore
from unitflow_otp.contracts import AuthResult, AuthStatus, OtpError
from unitflow_otp.school import school_scope
from unitflow_otp.setup_import import advance_to_confirmation, read_setup_config
from unitflow_otp.setup_navigation import inspect_setup_page, navigate_settings, start_google_setup


class SchoolOnboarding:
    def __init__(self, root: Path, account: str, password: str | None = None, *,
                 cancel: threading.Event | None = None, on_event=None,
                 confirm: threading.Event | None = None, resume_verification: bool = False):
        self.root = Path(root).resolve()
        self.scope = school_scope(account.strip())
        self.password = password or None
        self.cancel = cancel if cancel is not None else threading.Event()
        self.confirm = confirm if confirm is not None else threading.Event()
        self.resume_verification = resume_verification
        self.manual_session = False
        self.on_event = on_event or (lambda event: None)
        self.data_dir = self.root / ".unitflow" / "accounts" / self.scope.key
        self.timeout_s = 600

    def run(self):
        from playwright.sync_api import sync_playwright

        self._check()
        store = BindingStore(self.root / ".unitflow" / "auth")
        try:
            with store.lock(self.scope), DirectoryLock(self.data_dir), sync_playwright() as playwright:
                if self.resume_verification:
                    if not store.has_pending(self.scope):
                        raise OtpError("BINDING_NOT_CONFIGURED")
                else:
                    self.confirm.clear()
                    with self._browser(playwright, fresh=False, visible=True) as context:
                        page = context.pages[0] if context.pages else context.new_page()
                        provider = SchoolProvider(self.scope, context, page)
                        self.on_event({"step": "login", "message": "正在打开学校登录，已填写的账号密码会自动提交一次；手机验证请本人完成。"})
                        authenticate_school(provider, None, password=self.password, interactive=True,
                            cancel=self.cancel, timeout_s=self.timeout_s,
                            on_progress=lambda event: self.on_event({"step": "login", "message": event.message}))
                        self.on_event({"step": "checking", "message": "登录已完成，正在打开学校安全设置并检查 Google Authenticator 绑定。若学校再次要求验证，请本人完成。"})
                        if navigate_settings(page, scope=self.scope) == "BLOCKED":
                            raise OtpError("ORIGIN_MISMATCH")
                        already_bound = self._stage_from_page(page, store)
                        if already_bound:
                            self._wait_for_finish("REGISTERED")
                        else:
                            with GoogleEnrollmentConfirmation(page, self.scope) as enrollment:
                                self._wait_confirmation(store.pending, enrollment)
                revision = store.pending_revision(self.scope)
                self._check()
                # Manual enrollment can consume the same code as automatic enrollment.
                # Let login proceed immediately, but reserve a later time step for its proof.
                proof_started_at = time.time()
                self.on_event({"step": "verify", "message": "正在学校窗口验证自动登录。若学校要求本人确认，请在该窗口完成；Google 验证码由 Unitflow 自动填写。"})
                okta_offered = False

                def report_verification(event):
                    nonlocal okta_offered
                    needs_user = event.phase == "WAITING_OKTA_VERIFY"
                    okta_offered = okta_offered or needs_user
                    self.on_event({"step": "verify", "message": event.message, "needsUserAction": needs_user})

                def report_submission():
                    self.on_event({"step": "verify", "message": "验证码已提交，正在等待学校验证并确认 eDimension 当前账号。"})

                with fresh_profile(self.data_dir) as profile:
                    self._verification_profile = profile.path
                    with self._browser(playwright, fresh=True, visible=True) as context:
                        page = context.pages[0] if context.pages else context.new_page()
                        provider = SchoolProvider(self.scope, context, page, timeout_s=15, on_submitted=report_submission)
                        result = authenticate_school(provider, store.pending, password=self.password,
                            interactive=True, cancel=self.cancel,
                            on_progress=report_verification,
                            timeout_s=self.timeout_s, otp_after=proof_started_at)
                        automatic = provider.auto_submitted and provider.otp_accepted
                        manual = okta_offered and not provider.auto_submitted
                        if result.status != AuthStatus.READY or not (automatic or manual):
                            raise OtpError("BINDING_NOT_VERIFIED")
                        courses = self._courses(context, provider)
                    self._check()
                    if automatic:
                        verified = AuthResult(self.scope, AuthStatus.READY, "AUTOMATIC_OTP_VERIFIED")
                        store.promote(self.scope, revision, verified, automatic_submitted=True)
                    try:
                        profile.activate()
                    except OSError:
                        message = ("验证器已验证并保留，但学校浏览器会话保存失败。请重试连接，无需重新绑定。"
                                   if automatic else "本次学校登录会话未能保存。绑定进度已保留，请重试连接。")
                        raise failure(ConnectionState.UNKNOWN, "PROFILE_SAVE_FAILED",
                                      message, True) from None
                    self.manual_session = manual
                    if automatic:
                        self.on_event({"step": "done", "message": "Unitflow 验证器已完成绑定，并通过新会话自动登录验证。"})
                    return courses
        finally:
            self.password = None

    def _stage_from_page(self, page, store):
        deadline = time.monotonic() + self.timeout_s
        attempted = routed = False
        existing_reported = setup_reported = False
        pending = store.has_pending(self.scope)
        enrollment = GoogleEnrollmentConfirmation(page, self.scope) if pending else None
        while time.monotonic() < deadline:
            self._check(page)
            state = inspect_setup_page(page, scope=self.scope)
            if state == "BLOCKED":
                raise OtpError("ORIGIN_MISMATCH")
            if enrollment and not attempted and enrollment.settings_status() == "REGISTERED":
                return True
            if state == "GOOGLE_SETUP":
                if not setup_reported:
                    setup_reported = True
                    self.on_event({"step": "setup", "message": "学校已进入 Google Authenticator 设置，Unitflow 正在读取本机验证器绑定。请保持学校页面打开。"})
                config = None
                try:
                    config = read_setup_config(page, self.scope)
                    store.stage(self.scope, config, replace=pending)
                except OtpError as error:
                    if error.code != "SETUP_KEY_UNAVAILABLE":
                        raise
                else:
                    advance_to_confirmation(page, self.scope)
                    return
                finally:
                    config = None
            elif state == "SETTINGS_READY" and not attempted:
                result = start_google_setup(page, scope=self.scope)
                if result == "BLOCKED":
                    raise OtpError("ORIGIN_MISMATCH")
                if result == "ALREADY_BOUND":
                    if not pending and not existing_reported:
                        existing_reported = True
                        self.on_event({"step": "existing", "message": "检测到已有 Google Authenticator 绑定。请按教学在学校页面本人移除旧绑定；看到 Set up 后，Unitflow 会自动继续新绑定。"})
                elif result in {"SETUP_STARTED", "SETUP_UNCERTAIN"}:
                    attempted = setup_reported = True
                    self.on_event({"step": "setup", "message": "正在进入 Google Authenticator 绑定。若学校要求再次验证，请本人完成；若未自动打开，请点击该项的 Set up。"})
            elif state == "DASHBOARD_READY" and not routed:
                routed = True
                if navigate_settings(page, scope=self.scope) == "BLOCKED":
                    raise OtpError("ORIGIN_MISMATCH")
            page.wait_for_timeout(250)
        raise failure(ConnectionState.NEEDS_LOGIN, "SETUP_TIMEOUT", "尚未完成验证器设置，可以重新开始并继续已保存的进度。")

    def _wait_confirmation(self, vault, enrollment):
        deadline = time.monotonic() + self.timeout_s
        previous = None
        opened_settings = False
        page = enrollment.page
        while time.monotonic() < deadline:
            self._check()
            if self.confirm.is_set():
                return
            self._check(page)
            surface = enrollment.settings_status(after_submission=enrollment.submission_received)
            if surface in ("REGISTERED", "TEST_LOGIN"):
                self._wait_for_finish(surface)
                return
            if surface is None and not opened_settings and inspect_setup_page(page, scope=self.scope) == "DASHBOARD_READY":
                opened_settings = True
                navigate_settings(page, scope=self.scope)
                continue
            state = enrollment.observe()
            if state == "REJECTED":
                raise failure(ConnectionState.NEEDS_LOGIN, "ENROLLMENT_REJECTED",
                              "学校未接受此验证码，已保留绑定进度，请返回设置后重试。")
            code = vault.get_code(self.scope, self.scope.origin)
            message = ("请查看学校安全设置。若 Google Authenticator 右侧已显示 Remove（移除），请点击下方「完成绑定」。"
                       if surface == "SETTINGS" else
                       "请在学校窗口完成 Google Authenticator 设置。学校显示设置成功后，点击下方「完成绑定」。")
            current = (code.value, max(0, math.floor(code.valid_for)), message)
            if current != previous:
                self.on_event({"step": "confirm", "message": message,
                               "code": current[0], "validFor": current[1]})
                previous = current
            self._check()
            if self.confirm.is_set():
                return
            if state == "READY" and not enrollment.attempted and code.valid_for > 3:
                enrollment.submit(code.value)
            code = None
            page.wait_for_timeout(250)
        raise failure(ConnectionState.NEEDS_LOGIN, "SETUP_TIMEOUT", "已保留待验证绑定，请稍后继续学校确认。")

    def _wait_for_finish(self, surface):
        message = ("学校已登记 Google Authenticator。请点击下方「完成绑定」。"
                   if surface == "REGISTERED" else
                   "学校已返回安全设置。确认 Google Authenticator 显示 Remove（移除）后，请点击下方「完成绑定」。")
        self.on_event({"step": "confirm", "message": message})
        deadline = time.monotonic() + self.timeout_s
        while not self.confirm.wait(0.25):
            self._check()
            if time.monotonic() >= deadline:
                raise failure(ConnectionState.NEEDS_LOGIN, "SETUP_TIMEOUT", "绑定进度已保留，可在连接管理中继续验证。")

    def _courses(self, context, provider):
        settings = Settings(application_dir=self.root, data_dir=self.data_dir, interactive=False)
        session = ScopedSession(settings, self.cancel, lambda event: None, self.scope, None, None)
        # Borrow the already verified context; this method does not own its lock or lifetime.
        session.context, session._provider, session._owner = context, provider, threading.get_ident()
        return UltraApi(session).list_courses()

    def _check(self, page=None):
        if self.cancel.is_set():
            raise failure(ConnectionState.UNKNOWN, "CANCELLED", "首次设置已暂停，已保存的绑定进度会保留。")
        if page is not None and page.is_closed():
            raise failure(ConnectionState.NEEDS_LOGIN, "LOGIN_CLOSED", "学校窗口已关闭，请重新开始首次设置。")

    @contextmanager
    def _browser(self, playwright, *, fresh, visible):
        profile = self._verification_profile if fresh else active_profile(self.data_dir)
        context = playwright.chromium.launch_persistent_context(
            user_data_dir=str(profile), channel="msedge", headless=not visible, no_viewport=visible,
            chromium_sandbox=True, accept_downloads=False, service_workers="block", locale="en-SG")
        try:
            yield context
        finally:
            context.close()
