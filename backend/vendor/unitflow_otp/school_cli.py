"""Explicit live-school login test; optional memory-only password input."""
from __future__ import annotations

from contextlib import contextmanager, ExitStack
import ctypes
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import stat
import tempfile
import time
import uuid
from urllib.parse import urlsplit

from .broker import AuthBroker
from .bindings import BindingStore
from .cli import _read_secret as _hidden_input, application_root
from .contracts import AuthResult, AuthStatus, OtpError
from .factor_selection import GoogleFactorSelector
from .totp import TotpConfig, parse_uri
from .vault import Vault
from .school_ui import input_message as input, print_message as print, message, text


def _read_secret(prompt):
    return _hidden_input(text(prompt))


_STAGES = {
    "PASSWORD_REQUIRED": "正在核对学校登录页面；已在本机输入密码时会尝试自动登录，否则请在网页输入。",
    "GOOGLE_TOTP": "已识别 Google Authenticator 验证页面，正在核对账号和学校网址。",
    "GOOGLE_FACTOR_SELECTED": "已自动选择 Google Authenticator，正在等待验证码页面。",
    "GOOGLE_FACTOR_SELECTION_UNCERTAIN": "已尝试选择 Google Authenticator；若网页没有继续，请手动选择，程序不会重复点击。",
    "USER_ACTION_REQUIRED": "这一步需要你在 Edge 中手动完成学校验证。",
    "VERIFY_ACCOUNT_MANUALLY": "网页尚未确认当前账号，请在 Edge 中手动完成验证。",
    "SCHOOL_PAGE": "正在等待 eDimension 确认登录账号。",
    "PAGE_LOADING": "正在等待学校页面加载或等待你在 Edge 中操作。",
    "UNRECOGNISED_ORIGIN": "页面跳到了未核实的域名，测试已停止；请勿在该页面输入密码。",
    "BROWSER_CLOSED": "测试浏览器已关闭。",
}

_RESULTS = {
    AuthStatus.READY: "登录成功，学校已确认是你输入的账号。",
    AuthStatus.NOT_CONFIGURED: "尚未导入这个账号的长期密钥，请先手动登录。",
    AuthStatus.NEEDS_USER_ACTION: "登录尚未完成，可以在当前窗口继续处理或重试。",
    AuthStatus.NETWORK_ERROR: "暂时无法连接学校，请检查网络后再试。",
    AuthStatus.PERMISSION_DENIED: "账号、网址或权限未通过核对，已停止自动验证。",
    AuthStatus.BUSY: "这个账号已有登录任务在运行，请等待它结束。",
    AuthStatus.CANCELLED: "本次登录测试已取消。",
    AuthStatus.FAILED: "本次登录未能完成，可以在当前窗口重试或重新绑定。",
}

_ERRORS = {
    "BROWSER_RUNTIME_UNAVAILABLE": "缺少浏览器运行组件，请使用工作区中的“真实学校登录测试”入口。",
    "BROWSER_UNAVAILABLE": "无法打开测试用 Edge。请确认已安装 Edge，并关闭上一次测试窗口后重试。",
    "PROFILE_BUSY": "同一账号的测试浏览器正在使用中，请先结束上一次测试。",
    "INPUT_CANCELLED": "已取消当前操作，本次测试不会继续。",
    "HIDDEN_INPUT_UNAVAILABLE": "当前窗口无法隐藏输入，请使用本机测试窗口输入密码或密钥。",
    "INVALID_SCOPE": "账号格式不正确，请输入平时登录学校 EASE 使用的账号。",
    "INVALID_ORIGIN": "学校登录网址未通过核对。",
    "INVALID_SECRET": "长期密钥格式不正确。它不是手机上的六位验证码，也不是账号密码。",
    "INVALID_URI": "密钥导入内容格式不正确，请检查是否复制了完整的学校绑定信息。",
    "INVALID_TOTP_PARAMETERS": "这份绑定信息的验证码参数暂不受支持，请核对完整学校绑定信息后重新输入。",
    "INVALID_ALGORITHM": "绑定信息中的验证码算法暂不支持，请检查学校提供的完整绑定信息。",
    "INVALID_DIGITS": "绑定信息中的验证码位数暂不支持，请检查学校提供的完整绑定信息。",
    "INVALID_PERIOD": "绑定信息中的验证码周期暂不支持，请检查学校提供的完整绑定信息。",
    "ALREADY_ENROLLED": "这个账号已经保存过密钥。程序不会覆盖已有绑定。",
    "NOT_CONFIGURED": "这个账号还没有保存长期密钥。",
    "UNSAFE_VAULT_PATH": "本地数据目录存在异常链接，已停止访问。",
    "VAULT_UNAVAILABLE": "当前环境不支持 Windows 用户加密保护。",
    "VAULT_IO_ERROR": "无法访问本地加密数据，请检查文件夹是否可用。",
    "VAULT_PROTECTION_FAILED": "无法使用当前 Windows 用户解密或保护密钥。",
    "INVALID_VAULT_DATA": "本地加密记录无法读取，程序未继续自动验证。",
    "BINDING_BUSY": "这个账号已有连接任务在运行，请先完成或关闭另一个测试窗口。",
    "BINDING_CHANGED": "待验证的绑定已变化，请重新验证当前绑定。已有正式绑定保留。",
    "SCOPE_MISMATCH": "学校返回的账号与当前账号不一致，已停止自动操作。",
}

_CURRENT_STAGES = frozenset(_STAGES) | {"WAITING_ACCOUNT", "WAITING_PASSWORD", "WAITING_SETUP_CHOICE", "WAITING_SECRET",
                                      "OPENING_BROWSER", "BINDING_SETUP"} | {status.value for status in AuthStatus}


def _safe_directory(path: Path) -> Path:
    """Reject existing redirected ancestors before creating private paths."""
    path = Path(os.path.abspath(path))
    if path.anchor.startswith("\\\\"):
        raise OtpError("UNSAFE_VAULT_PATH")
    for candidate in reversed((path, *path.parents)):
        try:
            info = candidate.lstat()
        except FileNotFoundError:
            try:
                candidate.mkdir(mode=0o700)
            except FileExistsError:
                pass
            info = candidate.lstat()
        if (not stat.S_ISDIR(info.st_mode) or candidate.is_symlink()
                or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise OtpError("UNSAFE_VAULT_PATH")
    return path


@contextmanager
def _held_directory(path: Path):
    """Pin checked ancestors while private descendants are being used."""
    if os.name != "nt":
        yield _safe_directory(path)
        return
    from .vault import _FileInformation, _kernel_api
    path = Path(os.path.abspath(path))
    if path.anchor.startswith("\\\\"):
        raise OtpError("UNSAFE_VAULT_PATH")
    api = _kernel_api()
    with ExitStack() as stack:
        for candidate in reversed((path, *path.parents)):
            try:
                candidate.lstat()
            except FileNotFoundError:
                try:
                    candidate.mkdir(mode=0o700)
                except FileExistsError:
                    pass
            handle = api.CreateFileW(str(candidate), 0, 0x1 | 0x2, None, 3,
                                     0x00200000 | 0x02000000, None)
            if handle == ctypes.c_void_p(-1).value:
                raise OtpError("VAULT_IO_ERROR")
            stack.callback(api.CloseHandle, handle)
            info = _FileInformation()
            if not api.GetFileInformationByHandle(handle, ctypes.byref(info)):
                raise OtpError("VAULT_IO_ERROR")
            if info.attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT or not info.attributes & 0x10:
                raise OtpError("UNSAFE_VAULT_PATH")
        yield path


@contextmanager
def _profile_lock(directory: Path):
    with _held_directory(directory) as directory:
        with _profile_file_lock(directory):
            yield directory


@contextmanager
def _profile_file_lock(directory: Path):
    lock = directory / ".unitflow-login.lock"
    if lock.exists() or lock.is_symlink():
        info = lock.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or lock.is_symlink()
                or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise OtpError("UNSAFE_VAULT_PATH")
    handle = lock.open("a+b")
    locked = False
    try:
        if os.name != "nt":
            raise OtpError("VAULT_UNAVAILABLE")
        import msvcrt
        if os.fstat(handle.fileno()).st_nlink != 1:
            raise OtpError("UNSAFE_VAULT_PATH")
        handle.seek(0, os.SEEK_END)
        if handle.tell() == 0:
            handle.write(b"\0")
            handle.flush()
        handle.seek(0)
        try:
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            locked = True
        except OSError:
            raise OtpError("PROFILE_BUSY") from None
        yield
    finally:
        if locked:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        handle.close()


@contextmanager
def _session_profile(root: Path, scope, fresh_session: bool):
    """Keep the same account lock even when testing with a new browser profile."""
    persistent = root / ".unitflow" / "school-browser" / scope.key
    with _profile_lock(persistent) as persistent:
        if fresh_session:
            fresh = root / ".unitflow" / "school-browser-tests" / scope.key / uuid.uuid4().hex
            with _held_directory(fresh) as fresh:
                yield fresh
        else:
            yield persistent


def _auth_path(status, attempted, submitted, automatic_status, *, accepted=False) -> str:
    if status != AuthStatus.READY:
        return "not_verified"
    if attempted and submitted and accepted and automatic_status == AuthStatus.READY:
        return "automatic_otp_verified"
    return "session_only"


def _otp_evidence_reason(status, attempted, submitted, accepted, automatic_status):
    if not attempted:
        return "OTP_NOT_ATTEMPTED"
    if not submitted:
        return "OTP_SUBMISSION_NOT_CONFIRMED"
    if not accepted:
        return "OTP_ACCEPTANCE_NOT_CONFIRMED"
    if status != AuthStatus.READY or automatic_status != AuthStatus.READY:
        return "OTP_IDENTITY_NOT_CONFIRMED"
    return "OTP_VERIFIED"


def _evidence(root: Path, status: AuthStatus, *, attempted=False, submitted=False,
              automatic_status=None, fresh_session=False, password_attempted=False,
              password_submitted=False, accepted=False, selection_attempted=False,
              selection_selected=False) -> None:
    """Write a small result without identity, URLs, responses, codes or secrets."""
    record = {
        "version": 1,
        "time_utc": datetime.now(timezone.utc).isoformat(),
        "status": status.value,
        "automatic_attempted": bool(attempted),
        "automatic_submitted": bool(submitted),
        "automatic_accepted": bool(accepted),
        "otp_verification_reason": _otp_evidence_reason(status, attempted, submitted, accepted, automatic_status),
        "factor_selection_attempted": bool(selection_attempted),
        "factor_selection_selected": bool(selection_selected),
        "automatic_status": automatic_status.value if isinstance(automatic_status, AuthStatus) else None,
        "session_mode": "fresh" if fresh_session else "persistent",
        "auth_path": _auth_path(status, attempted, submitted, automatic_status, accepted=accepted),
        "password_attempted": bool(password_attempted),
        "password_submitted": bool(password_submitted),
        "download_performed": False,
    }
    with _held_directory(root / ".local" / "live-test") as folder:
        target = folder / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex[:8] + ".json")
        with target.open("x", encoding="utf-8") as handle:
            json.dump(record, handle, indent=2)
            handle.write("\n")


def _current(root: Path, stage: str) -> None:
    """Sanitized local progress marker; never accept arbitrary strings as output."""
    stage = stage if isinstance(stage, str) and stage in _CURRENT_STAGES else "FAILED"
    record = {"version": 1, "time_utc": datetime.now(timezone.utc).isoformat(), "stage": stage}
    temporary = None
    with _held_directory(root / ".local" / "live-test") as folder:
        target = folder / "current.json"
        if target.exists() or target.is_symlink():
            info = target.lstat()
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or target.is_symlink()
                    or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
                raise OtpError("UNSAFE_VAULT_PATH")
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=folder,
                                             prefix=".current-", suffix=".tmp", delete=False) as handle:
                temporary = Path(handle.name)
                json.dump(record, handle, ensure_ascii=True)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, target)
            temporary = None
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)


def _try_current(root: Path, stage: str) -> None:
    # A reporting failure must not expose a traceback while reporting another error.
    try:
        _current(root, stage)
    except Exception:
        pass


def _begin_binding(root: Path, scope, *, password=None):
    from .school_binding import run_binding
    _current(root, "BINDING_SETUP")
    bound_vault = run_binding(scope, root, password=password)
    if bound_vault is None:
        raise OtpError("INPUT_CANCELLED")
    return bound_vault


def _menu_choice(prompt: str, allowed, *, default=None):
    while True:
        choice = input(prompt).strip()
        if not choice and default is not None:
            return default
        if choice in allowed:
            return choice
        print("选项不正确，请输入菜单中列出的选项，不需要重新启动。")


_LOCAL_IMPORT_ERRORS = frozenset({"INVALID_SECRET", "INVALID_URI", "INVALID_TOTP_PARAMETERS",
                                  "INVALID_ALGORITHM", "INVALID_DIGITS", "INVALID_PERIOD", "INVALID_CONFIG"})


def _import_existing_key(root: Path, scope, vault) -> bool:
    """Retry local format mistakes without replacing the caller's vault/session."""
    print("请只输入学校绑定时的长期密钥；不要输入账号密码、恢复码或六位验证码。")
    while True:
        hidden = None
        config = None
        try:
            _current(root, "WAITING_SECRET")
            hidden = _read_secret("学校 OTP 长期密钥或绑定 URI（输入不会显示；直接回车返回菜单）：")
            if not hidden:
                _current(root, "WAITING_SETUP_CHOICE")
                return False
            try:
                config = parse_uri(hidden) if hidden.startswith("otpauth:") else TotpConfig(hidden)
                if (config.algorithm, config.digits, config.period) != ("SHA1", 6, 30):
                    raise OtpError("INVALID_TOTP_PARAMETERS")
            except OtpError as exc:
                if not isinstance(exc.code, str) or exc.code not in _LOCAL_IMPORT_ERRORS:
                    raise
                print(_ERRORS.get(exc.code, "绑定信息格式不正确，请重新检查学校提供的完整信息。"))
                print("本次输入没有保存，也没有向学校提交验证；可以在当前步骤重新输入。")
                choice = _menu_choice("1. 重新输入（回车）  2. 返回上一级菜单  0. 取消本次测试：",
                                      {"1", "2", "0"}, default="1")
                if choice == "0":
                    raise OtpError("INPUT_CANCELLED")
                if choice == "2":
                    _current(root, "WAITING_SETUP_CHOICE")
                    return False
                continue
            # Vault failures are not format mistakes and must remain fail-closed.
            vault.enroll(scope, config)
            print("长期密钥已使用当前 Windows 用户加密保存，输入内容没有显示在窗口中。")
            return True
        finally:
            hidden = None
            config = None


def _prepare_vault(root: Path, scope, *, password=None):
    vault = Vault(root / ".unitflow" / "auth")
    while True:
        existing = scope in vault.list_scopes()
        if existing:
            print("这个学校账号已经保存过加密密钥。保存密钥不代表学校已确认绑定完成。")
            print("1. 直接测试自动 OTP（直接回车也选此项）")
            print("3. 继续上次未完成的首次绑定，使用已保存的同一份密钥")
            print("2. 先打开学校网页手动登录")
            print("0. 退出")
            print("继续绑定只适用于学校仍使用上次那份密钥的情况。如果学校重新生成了二维码或密钥，不能自动复用旧密钥。")
            choice = _menu_choice("请选择 1、3、2 或 0：", {"1", "2", "3", "0", "MANUAL"}, default="1")
            if choice == "1":
                return vault
        else:
            print("这个学校账号还没有保存 OTP 长期密钥。")
            print("长期密钥是绑定验证器时学校提供的一串字母和数字，不是手机上不断变化的六位验证码。")
            print("Unitflow 可以作为 OTP 验证器，不需要安装 Google Authenticator 手机应用。")
            print("如果还没绑定，请选 3，由你在学校网页完成一次首次绑定；学校页面把这种方式叫 Google Authenticator。")
            print("1. 我已有学校绑定的长期密钥，在本机隐藏输入后测试自动验证码")
            print("2. 我没有长期密钥，先打开学校网页手动登录")
            print("3. 我还未绑定：让 Unitflow 作为验证器，先完成首次绑定")
            print("0. 退出")
            print("请保留手机现有的 Okta 验证方式。学校绑定的填写、确认和提交均由你本人完成，程序不会自动修改验证方式。")
            choice = _menu_choice("请选择 1、2、3 或 0（直接回车也会退出）：",
                                  {"1", "2", "3", "0", "ENROLL", "MANUAL"}, default="0")
        if choice == "3":
            return _begin_binding(root, scope, password=password)
        if choice in {"2", "MANUAL"}:
            print("本次手动完成学校验证码验证；若已提供密码，程序仍可自动填写学校登录密码。")
            return None
        if choice == "0":
            raise OtpError("INPUT_CANCELLED")
        if _import_existing_key(root, scope, vault):
            return vault


def _on_school_origin(page) -> bool:
    try:
        current = urlsplit(page.url)
        return (current.scheme == "https" and current.hostname == "edimension.sutd.edu.sg"
                and current.port in (None, 443) and current.username is None and current.password is None)
    except (TypeError, ValueError):
        return False


def _open_sso(page) -> None:
    """Use only public controls observed on the exact eDimension origin."""
    if not _on_school_origin(page):
        return
    # First visits show a public privacy notice before the custom SSO buttons.
    notice = page.get_by_role("button", name="OK", exact=True)
    try:
        notice.wait_for(state="visible", timeout=3000)
        if _on_school_origin(page) and notice.count() == 1 and notice.is_visible():
            notice.click(timeout=3000)
    except Exception:
        pass
    if not _on_school_origin(page):
        return
    ease = page.get_by_text("SUTD EASE ID", exact=True)
    try:
        ease.wait_for(state="visible", timeout=5000)
        if _on_school_origin(page) and ease.count() == 1 and ease.is_visible():
            ease.click(timeout=15000)
            return
    except Exception:
        pass
    if not _on_school_origin(page):
        return
    # Older school layouts expose this link. Never force hidden legacy markup.
    link = page.get_by_role("link", name="SSO Login", exact=True)
    try:
        if link.count() == 1 and link.is_visible():
            link.click(timeout=15000)
    except Exception:
        pass


def _password_prompt_ready(page, scope):
    """Ask locally only when the known existing-password form is present."""
    try:
        from .password_login import _PASSWORD_STATE
        state = page.evaluate(_PASSWORD_STATE, {"account": scope.account_ref, "origin": scope.origin})
        return (isinstance(state, dict) and state.get("kind") == "ready"
                and type(state.get("formIndex")) is int and 0 <= state["formIndex"] <= 100)
    except Exception:
        return False


def run_browser(scope, vault, root: Path, *, timeout_s=600, playwright_factory=None,
                provider_factory=None, broker_factory=AuthBroker, clock=time.monotonic,
                wait=time.sleep, fresh_session=False, password=None, password_prompt=None,
                factor_selector_factory=None) -> AuthResult:
    from .school import SCHOOL_ORIGIN, SchoolProvider
    if playwright_factory is None:
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            raise OtpError("BROWSER_RUNTIME_UNAVAILABLE") from None
        playwright_factory = sync_playwright
    provider_factory = provider_factory or SchoolProvider
    result = AuthResult(scope, AuthStatus.NEEDS_USER_ACTION, "LOGIN_REQUIRED")
    attempted = False
    automatic_status = None
    provider = None
    browser = None
    password_login = None
    password_done = False
    password_prompted = False
    factor_selector = None
    deadline = clock() + timeout_s
    try:
        with _session_profile(root, scope, fresh_session) as profile:
            with playwright_factory() as playwright:
                try:
                    browser = playwright.chromium.launch_persistent_context(
                        user_data_dir=str(profile), channel="msedge", headless=False,
                        chromium_sandbox=True, accept_downloads=False, locale="en-SG", timeout=30000,
                    )
                except Exception:
                    raise OtpError("BROWSER_UNAVAILABLE") from None
                page = browser.pages[0] if browser.pages else browser.new_page()
                provider = provider_factory(scope, browser, page, timeout_s=15)
                if vault is not None:
                    factor_selector = (factor_selector_factory or GoogleFactorSelector)(scope)
                if password:
                    from .password_login import PasswordLogin
                    password_login = PasswordLogin(scope, password)
                    print("程序会用你本次在本机隐藏输入的密码登录学校，密码不会保存。")
                elif password_prompt is None:
                    print("本次没有提供密码，请在 Edge 的学校网页中手动输入。")
                else:
                    print("先检查已保存的登录状态；只有学校要求密码时才提示输入。")
                if fresh_session:
                    print("为了确认本次登录流程确实运行，本次使用全新测试会话，仍需完成学校密码验证。")
                    print("之前保存的浏览器登录状态会保留，不会复制到本次测试窗口。")
                print("自动验证码最多提交一次；手机推送、图形验证码等步骤仍需要你手动完成。")
                if factor_selector is not None:
                    print("学校出现验证方式列表时，程序会自动选择 Google Authenticator，再填写验证码。")
                else:
                    print("尚未提供本机绑定密钥，请在网页选择可用的验证方式并手动登录。")
                try:
                    page.goto(SCHOOL_ORIGIN, wait_until="domcontentloaded", timeout=45000)
                except Exception:
                    # School SAML navigation can interrupt its initial request.
                    pass
                _open_sso(page)
                broker = broker_factory(vault) if vault is not None else None
                last_stage = None
                while clock() < deadline:
                    if page.is_closed() or not browser.pages:
                        result = AuthResult(scope, AuthStatus.CANCELLED, "CANCELLED")
                        break
                    result = provider.probe()
                    if result.status == AuthStatus.READY:
                        break
                    if result.status in {AuthStatus.PERMISSION_DENIED, AuthStatus.FAILED}:
                        break
                    observed = provider.observe()
                    stage = observed.get("stage", "PAGE_LOADING") if isinstance(observed, dict) else "PAGE_LOADING"
                    if stage not in _STAGES:
                        stage = "PAGE_LOADING"
                    if stage == "UNRECOGNISED_ORIGIN":
                        print(_STAGES[stage])
                        _current(root, stage)
                        result = AuthResult(scope, AuthStatus.PERMISSION_DENIED, "ORIGIN_MISMATCH")
                        break
                    if (factor_selector is not None and not factor_selector.attempted
                            and not attempted):
                        selection = factor_selector.attempt(page)
                        if selection == "SELECTED" or (selection == "NEEDS_USER_ACTION" and factor_selector.attempted):
                            selection_stage = ("GOOGLE_FACTOR_SELECTED" if selection == "SELECTED"
                                               else "GOOGLE_FACTOR_SELECTION_UNCERTAIN")
                            print(_STAGES[selection_stage])
                            _current(root, selection_stage)
                            last_stage = selection_stage
                            wait(0.5)
                            continue
                    if stage != last_stage:
                        print(_STAGES[stage])
                        _current(root, stage)
                        last_stage = stage
                    if (password_login is None and not password_prompted and callable(password_prompt)
                            and stage == "PASSWORD_REQUIRED" and _password_prompt_ready(page, scope)):
                        password_prompted = True
                        started = clock()
                        try:
                            password = password_prompt()
                        finally:
                            # Time spent in a local human prompt is not school-response timeout.
                            deadline += max(0, clock() - started)
                        if password:
                            from .password_login import PasswordLogin
                            password_login = PasswordLogin(scope, password)
                        else:
                            print("请在学校网页中手动输入密码。")
                    if password_login is not None and not password_done:
                        password_state = password_login.attempt(page)
                        if password_state != "NOT_READY":
                            password_done = True
                            if password_state == "SUBMITTED":
                                print("已在核实的学校登录页面提交账号密码，正在等待学校验证。")
                                wait(2)
                                continue
                            print("这一步无法自动填写密码，请在学校网页手动继续；程序不会重复提交密码。")
                    if broker is not None and not attempted and provider.challenge() is not None:
                        attempted = True
                        result = broker.ensure_authenticated(scope, provider)
                        automatic_status = result.status
                        if result.status == AuthStatus.READY:
                            break
                        if result.code == "OTP_REJECTED":
                            # A rejected code needs a human recovery choice, never an
                            # unattended retry or a claim that the factor was revoked.
                            break
                        if result.status in {AuthStatus.PERMISSION_DENIED, AuthStatus.FAILED}:
                            break
                        print("自动验证尚未完成，请在 Edge 中手动继续。程序不会重复发送验证码。")
                    wait(2)
                else:
                    result = AuthResult(scope, AuthStatus.NEEDS_USER_ACTION, "LOGIN_TIMEOUT")
                # Persist only Edge's own profile; never export storage_state.
                browser.close()
                browser = None
    except KeyboardInterrupt:
        result = AuthResult(scope, AuthStatus.CANCELLED, "CANCELLED")
    except Exception:
        result = AuthResult(scope, AuthStatus.FAILED, "LOGIN_TEST_FAILED")
        raise
    finally:
        password_attempted = bool(password_login is not None and password_login.attempted)
        password_submitted = bool(password_login is not None and password_login.submitted)
        if password_login is not None:
            password_login.clear()
        password = None
        password_prompt = None
        if browser is not None:
            try:
                browser.close()
            except Exception:
                pass
        submitted = bool(provider is not None and getattr(provider, "auto_submitted", False))
        accepted = bool(provider is not None and getattr(provider, "otp_accepted", False))
        _evidence(root, result.status, attempted=attempted, submitted=submitted,
                  automatic_status=automatic_status, fresh_session=fresh_session,
                  password_attempted=password_attempted, password_submitted=password_submitted,
                  accepted=accepted,
                  selection_attempted=factor_selector is not None and factor_selector.attempted,
                  selection_selected=factor_selector is not None and factor_selector.selected)
        _try_current(root, result.status.value)
    if result.status == AuthStatus.READY:
        if _auth_path(result.status, attempted, submitted, automatic_status,
                      accepted=accepted) == "automatic_otp_verified":
            print("本次已确认：程序自动提交了 OTP 验证码，并通过了学校账号确认。")
            result = AuthResult(scope, AuthStatus.READY, "AUTOMATIC_OTP_VERIFIED")
        else:
            reason = _otp_evidence_reason(result.status, attempted, submitted, accepted, automatic_status)
            if reason == "OTP_ACCEPTANCE_NOT_CONFIRMED":
                print("程序已自动提交验证码，但尚未取得学校接受该验证码的确认；本次只确认登录成功，新绑定暂不启用。")
            elif reason == "OTP_SUBMISSION_NOT_CONFIRMED":
                print("本次登录成功，但未确认自动提交完成，尚未验证程序自动填写 OTP；新绑定暂不启用。")
            elif reason == "OTP_IDENTITY_NOT_CONFIRMED":
                print("学校已接受程序提交的验证码，但当次自动验证未完成账号确认；后续登录成功，新绑定仍保留待验证。")
            else:
                print("本次只确认登录成功，尚未验证程序自动填写 OTP；可能是手动验证或已有登录状态。")
    return result


def _select_scope(store, *, force_input=False):
    """Reuse encrypted account metadata without putting it in progress reports."""
    from .school import school_scope
    known = []
    for scope in store.list_scopes():
        try:
            if school_scope(scope.account_ref) == scope:
                known.append(scope)
        except OtpError:
            continue
    known.sort(key=lambda scope: scope.account_ref)
    if len(known) == 1 and not force_input:
        return known[0]
    if len(known) > 1 and not force_input:
        print("请选择学校账号：")
        for number, scope in enumerate(known, 1):
            print(f"{number}. {scope.account_ref}")
        choice = _menu_choice("输入账号序号，或 n 添加账号，0 退出：",
                              {str(number) for number in range(1, len(known) + 1)} | {"n", "0"})
        if choice == "0":
            raise OtpError("INPUT_CANCELLED")
        if choice != "n":
            return known[int(choice) - 1]
    while True:
        username = input("学校 EASE 登录账号（通常为学号；直接回车或输入 0 退出）：").strip()
        try:
            if username in {"", "0"}:
                raise OtpError("INPUT_CANCELLED")
            return school_scope(username)
        except OtpError as exc:
            if exc.code != "INVALID_SCOPE":
                raise
            print("账号格式不正确，请重新输入平时登录学校 EASE 使用的账号，不需要重新启动。")
        finally:
            username = None


def _connection_action(store, scope):
    """Three visible states: connect, use an existing connection, or finish setup."""
    active = store.has_active(scope)
    pending = store.has_pending(scope)
    print(message("school_account", account=scope.account_ref))
    if pending:
        print("有一份尚未完成自动验证的绑定，可以继续上次的步骤。")
        prompt = message("pending_actions")
        allowed = {"c", "r", "a", "0"}
        if active:
            prompt = message("pending_with_active_actions")
            allowed.add("l")
        choice = _menu_choice(prompt, allowed, default="c")
        return {"c": "resume", "r": "rebind", "l": "login", "a": "account", "0": "exit"}[choice]
    if active:
        print("已保存这个账号的连接信息，日常使用会复用学校登录状态。")
        choice = _menu_choice("回车登录；r 重新绑定；a 换账号；0 退出：",
                              {"l", "r", "a", "0"}, default="l")
        return {"l": "login", "r": "rebind", "a": "account", "0": "exit"}[choice]
    print("首次使用这个账号，接下来会引导你完成一次绑定。")
    return "bind"


def _password_for_operation(root):
    _current(root, "WAITING_PASSWORD")
    print("密码仅用于本次操作。重试时会复用本次输入，退出后不保存。")
    return _read_secret("学校登录密码（隐藏输入；直接回车可在网页手动输入或复用登录状态）：")


def _recovery_action(result):
    if result.code == "OTP_REJECTED":
        print("学校没有接受本次验证码。可能与验证码时效、电脑时间或绑定信息有关；可以重试或重新绑定。")
    elif result.status == AuthStatus.NETWORK_ERROR:
        print("暂时无法连接学校，已有绑定已保留。网络恢复后可直接重试。")
    elif result.status == AuthStatus.READY:
        print("登录成功，但尚未确认新绑定可以自动验证。待验证的密钥和原有绑定都已保留。")
    else:
        print(_RESULTS.get(result.status, _RESULTS[AuthStatus.FAILED]))
        print("已有绑定和待完成的绑定都会保留；一次登录失败不会自动清除绑定。")
    return _menu_choice("回车重试；r 重新绑定；p 重新输入密码；0 保存进度并退出：",
                        {"t", "r", "p", "0"}, default="t")


def _run_connection(scope, store, root, action):
    """The caller holds the connection lock from decision through promotion."""
    from .school_binding import run_binding
    password = None
    password_entered = False
    validation = action != "login"
    expected_revision = None
    def obtain_password():
        nonlocal password, password_entered
        if not password_entered:
            password = _password_for_operation(root)
            password_entered = True
        return password
    try:
        while True:
            try:
                if action in {"bind", "resume", "rebind"}:
                    obtain_password()
                    replace = action == "rebind"
                    _current(root, "BINDING_SETUP")
                    bound = run_binding(scope, root, password=password, vault=store.pending,
                                        stage_key=lambda config: store.stage(scope, config, replace=replace),
                                        replace_pending=replace)
                    if bound is None:
                        raise OtpError("INPUT_CANCELLED")
                    validation = True
                    expected_revision = store.pending_revision(scope)
                    action = "validate"
                vault = store.pending if validation else store.active
                _current(root, "OPENING_BROWSER")
                result = run_browser(scope, vault, root, fresh_session=validation, password=password,
                                     password_prompt=None if password_entered else obtain_password)
            except OtpError as exc:
                if exc.code not in {"BROWSER_UNAVAILABLE", "PROFILE_BUSY", "BROWSER_RUNTIME_UNAVAILABLE"}:
                    raise
                print(_ERRORS[exc.code])
                result = AuthResult(scope, AuthStatus.NEEDS_USER_ACTION, "USER_ACTION_REQUIRED")
            if not isinstance(result, AuthResult) or result.scope != scope:
                raise OtpError("SCOPE_MISMATCH")
            if result.status == AuthStatus.READY:
                if validation and result.code == "AUTOMATIC_OTP_VERIFIED":
                    store.promote(scope, expected_revision, result, automatic_submitted=True)
                    print("绑定完成，已验证学校接受自动验证码。以后直接登录即可，需要时可选择重新绑定。")
                    return 0
                if not validation:
                    print("登录成功，可以继续常态使用。")
                    return 0
            if result.status == AuthStatus.PERMISSION_DENIED:
                print(_RESULTS[AuthStatus.PERMISSION_DENIED])
                return 1
            recovery = _recovery_action(result)
            if recovery == "0":
                return 1
            if recovery == "r":
                action = "rebind"
            elif recovery == "p":
                password = None
                password_entered = False
                obtain_password()
            # Enter retries exactly once on the next loop, only at user request.
    finally:
        password = None


def main() -> int:
    root = application_root()
    try:
        print("Unitflow — 真实学校登录测试")
        print("本次只测试 SUTD eDimension 和 EASE 登录，不扫描课程、不下载文件。")
        print("首次绑定，之后直接使用；连接需要恢复时可在这里重新绑定。")
        _current(root, "WAITING_ACCOUNT")
        store = BindingStore(root / ".unitflow" / "auth")
        force_input = False
        while True:
            scope = _select_scope(store, force_input=force_input)
            with store.lock(scope):
                action = _connection_action(store, scope)
                if action == "account":
                    force_input = True
                    continue
                if action == "exit":
                    raise OtpError("INPUT_CANCELLED")
                return _run_connection(scope, store, root, action)
    except (KeyboardInterrupt, EOFError):
        _try_current(root, "CANCELLED")
        print("登录测试已取消。")
        return 1
    except OtpError as exc:
        code = exc.code if isinstance(exc.code, str) else ""
        _try_current(root, "CANCELLED" if code == "INPUT_CANCELLED" else "FAILED")
        print(_ERRORS.get(code, "暂时无法完成这次操作，已保存的连接信息仍保留。"))
        return 1
    except Exception:
        _try_current(root, "FAILED")
        print("暂时无法完成这次登录测试，已保存的连接信息仍保留。")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
