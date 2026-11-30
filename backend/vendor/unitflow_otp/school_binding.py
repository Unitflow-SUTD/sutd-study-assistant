"""Automatic local setup companion with user-confirmed school enrollment."""
from __future__ import annotations

import math
from pathlib import Path
import re
import time

from .contracts import AuthStatus, OtpError
from .school import LOGIN_ORIGIN, SchoolProvider, _origin, school_scope
from .totp import TotpConfig, parse_uri
from .vault import Vault
from .setup_navigation import (SETTINGS_URL, navigate_settings, locate_google_setup,
                               inspect_setup_page, start_google_setup)
from .school_ui import input_message as input, print_message as print, message

_INPUT_ERRORS = frozenset({"INVALID_SECRET", "INVALID_URI", "INVALID_TOTP_PARAMETERS",
    "INVALID_ALGORITHM", "INVALID_DIGITS", "INVALID_PERIOD"})


def _setup_config(hidden):
    config = parse_uri(hidden) if hidden.startswith("otpauth:") else TotpConfig(hidden)
    if (config.algorithm, config.digits, config.period) != ("SHA1", 6, 30):
        raise OtpError("INVALID_TOTP_PARAMETERS")
    return config


def _fresh_code(vault, scope, *, clock=time.time, wait=time.sleep):
    code = vault.get_code(scope, LOGIN_ORIGIN, at=clock())
    if not math.isfinite(code.valid_for) or not 0 < code.valid_for <= 30:
        raise OtpError("INVALID_CONFIG")
    if code.valid_for < 5:
        wait(code.valid_for)
        code = vault.get_code(scope, LOGIN_ORIGIN, at=clock())
    if (not re.fullmatch(r"[0-9]{6}", code.value) or not math.isfinite(code.valid_for)
            or not 5 <= code.valid_for <= 30):
        raise OtpError("INVALID_CONFIG")
    return code


def _prefill_existing_login(page, login):
    """Wait briefly for the known login widget; enrollment remains manual."""
    for _ in range(10):
        if page.is_closed():
            return
        outcome = login.attempt(page)
        if outcome == "SUBMITTED":
            print("学校登录账号密码已自动提交。若学校要求手机确认，请在手机上完成。")
            return
        if outcome in {"NEEDS_USER_ACTION", "ALREADY_ATTEMPTED"}:
            break
        page.wait_for_timeout(500)
    print("当前页面未自动提交账号密码，请在学校页面手动继续。程序不会重复尝试密码。")


def _manual_config():
    from .school_cli import _read_secret
    while True:
        hidden = _read_secret("现在可以粘贴学校长期密钥（输入隐藏；完成后回车，留空返回菜单）：")
        try:
            if not hidden:
                return None
            return _setup_config(hidden)
        except OtpError as exc:
            if exc.code not in _INPUT_ERRORS:
                raise
            print("这次输入的格式无法识别，请在当前步骤重新输入。浏览器和已完成步骤都会保留。")
        finally:
            hidden = None


def _setup_hotkey():
    """Read only non-echoing local controls; never collect or echo pasted keys."""
    import msvcrt
    action = None
    while msvcrt.kbhit():
        char = msvcrt.getwch()
        if char in {"\x00", "\xe0"}:
            if msvcrt.getwch() == "<":  # F2
                action = "manual"
        elif char == "\x1b":
            action = "pause"
        elif char == "\x03":
            raise KeyboardInterrupt
    return action


def _save_binding_key(page, scope, vault, config, stage_key):
    from .setup_import import advance_to_confirmation
    try:
        if stage_key is None:
            vault.enroll(scope, config)
        else:
            stage_key(config)
    finally:
        config = None
    print("绑定密钥已在本机加密保存，没有显示在控制台或测试记录中。")
    if advance_to_confirmation(page, scope):
        print("学校网页已切换到验证码确认页；请用下面的本机验证码手动完成学校确认。")
    else:
        print("请在学校页面点击“下一步”，再用本机验证码完成确认。")


def _automatic_binding_key(page, scope, vault, *, login=None, provider=None,
                           stage_key=None, timeout=600,
                           clock=time.monotonic, read_action=None):
    """Follow the known setup flow without console Enter or seed copy/paste.

    Each school action is bounded to one attempt. The loop never submits a
    confirmation code, resets a factor, or treats navigation as authentication.
    Returning False selects the existing manual recovery in the same browser.
    """
    from .setup_import import read_setup_config
    read_action = read_action or _setup_hotkey
    print("请在 Edge 完成学校登录或手机确认；程序会自动继续，无需回来按回车。")
    print("绑定页面出现后会自动读取密钥。需要手动输入时，切回此窗口按 F2；按 Esc 暂停。")
    deadline = clock() + timeout
    routed = started = checked_identity = password_done = False
    announced = set()
    while clock() < deadline:
        if page.is_closed():
            raise OtpError("INPUT_CANCELLED")
        state = inspect_setup_page(page, scope=scope)
        if state == "BLOCKED":
            raise OtpError("ORIGIN_MISMATCH")
        action = read_action()
        if action == "pause":
            raise OtpError("INPUT_CANCELLED")
        config = None
        try:
            if action == "manual":
                config = _manual_config()
            elif state == "GOOGLE_SETUP":
                started = True
                try:
                    config = read_setup_config(page, scope)
                except OtpError as exc:
                    if exc.code != "SETUP_KEY_UNAVAILABLE":
                        raise
                    if "key_wait" not in announced:
                        print("已到绑定页面，正在等待学校显示密钥；你可以继续操作网页，或按 F2 手动输入。")
                        announced.add("key_wait")
            if config is not None:
                _save_binding_key(page, scope, vault, config, stage_key)
                return True
        finally:
            config = None
        if state == "NEEDS_LOGIN" and login is not None and not password_done:
            outcome = login.attempt(page)
            password_done = outcome in {"SUBMITTED", "NEEDS_USER_ACTION", "ALREADY_ATTEMPTED"}
            if outcome == "SUBMITTED":
                print("学校登录账号密码已自动提交。若学校要求手机确认，请在手机上完成。")
            elif password_done:
                print("这一步无法自动填写密码，请在学校网页手动继续；程序不会重复提交密码。")
        elif state == "DASHBOARD_READY" and not routed and not started:
            routed = True
            if navigate_settings(page, scope=scope) == "BLOCKED":
                raise OtpError("ORIGIN_MISMATCH")
            print("已完成学校登录，正在打开验证器设置。")
        elif state == "SETTINGS_READY" and not started:
            if not checked_identity:
                checked_identity = True
                if provider is not None:
                    identity = provider.probe()
                    if identity.status == AuthStatus.PERMISSION_DENIED:
                        raise OtpError("ACCOUNT_MISMATCH")
            # eDimension and EASE have separate sessions. Only the visible EASE
            # account can authorize this click; /users/me is a mismatch guard.
            result = start_google_setup(page, scope=scope)
            if result == "BLOCKED":
                raise OtpError("ORIGIN_MISMATCH")
            if result == "SETUP_STARTED":
                started = True
                print("已打开 Google Authenticator 设置；如学校要求再次验证身份，请在网页或手机完成。")
            elif result == "SETUP_UNCERTAIN":
                started = True
                print("已尝试打开绑定页面，正在等待跳转。若页面没有变化，请手动继续，程序不会重复点击。")
            elif result == "ALREADY_BOUND":
                print("学校已绑定 Google Authenticator。程序不会重置已有验证器，请使用原绑定密钥或在学校处理重新绑定。")
                return False
            elif "setup_manual" not in announced:
                locate_google_setup(page, scope=scope)
                print("请在 Google Authenticator 这一行点击 Set up；出现绑定页面后程序会自动继续。")
                announced.add("setup_manual")
        try:
            page.wait_for_timeout(500)
        except Exception:
            if page.is_closed():
                raise OtpError("INPUT_CANCELLED") from None
            raise OtpError("BROWSER_UNAVAILABLE") from None
    print("等待已暂停，浏览器和已完成步骤仍保留。可在下面重试读取或手动输入密钥。")
    return False


def _import_binding_key(page, scope, vault, *, stage_key=None):
    from .setup_import import read_setup_config
    while True:
        if page.is_closed() or _origin(page.url) != LOGIN_ORIGIN:
            raise OtpError("ORIGIN_MISMATCH")
        print("请选择导入方式。这里是菜单，请勿粘贴密钥。")
        print("回车或 1：从当前学校网页自动读取密钥。")
        print("2：手动输入密钥（先输入 2 并回车，下一步才会隐藏输入密钥）。")
        print("3：返回学校安全设置；0：暂停并退出。")
        choice = input("请输入操作编号 1、2、3、0，或直接回车自动读取：").strip() or "1"
        if choice == "0":
            raise OtpError("INPUT_CANCELLED")
        if choice == "3":
            if navigate_settings(page, scope=scope) == "BLOCKED":
                raise OtpError("ORIGIN_MISMATCH")
            print("请在学校页面点击 Google Authenticator 的 Set up，并完成要求的身份确认。")
            continue
        if choice not in {"1", "2"}:
            print("这里只接受操作编号，不接收密钥。若要手动输入密钥，请先输入 2 并回车。")
            continue
        try:
            config = read_setup_config(page, scope) if choice == "1" else _manual_config()
        except OtpError as exc:
            if exc.code in {"ORIGIN_MISMATCH", "SCOPE_MISMATCH"}:
                raise
            if exc.code not in _INPUT_ERRORS | {"SETUP_KEY_UNAVAILABLE"}:
                raise
            print("当前没有读到学校绑定密钥。请先查看 Edge 是否停在 Google Authenticator 的绑定二维码或密钥页面。")
            print("若学校还要求手机确认，请完成手机确认后重试；若已看到长期密钥，请输入 2 并回车，进入隐藏输入。")
            continue
        if config is None:
            continue
        try:
            _save_binding_key(page, scope, vault, config, stage_key)
        finally:
            config = None
        if choice == "2":
            print("手动导入完成。接下来输入 1 显示六位验证码，再填入学校页面确认。")
        return choice == "1"


def _display_binding_code(vault, scope):
    code = _fresh_code(vault, scope)
    try:
        print(message("binding_code", code=code.value, seconds=math.floor(code.valid_for)))
        print("请在学校页面手动填入并确认。若已过期，选 1 获取新的验证码。")
    finally:
        code = None


def run_binding(scope, root: Path, *, playwright_factory=None, vault_factory=Vault,
                provider_factory=SchoolProvider, password=None, password_login_factory=None,
                vault=None, stage_key=None, replace_pending=False):
    """Show a setup code; never fill or submit a school enrollment form.

    The companion imports the key; the user confirms it in the official browser.
    A supplied existing password may be used once for routine school sign-in.
    Returning a vault means the user reported finishing; only the subsequent
    fresh login can establish actual server acceptance of an automatic OTP.
    """
    from .school_cli import _profile_lock, _try_current
    if school_scope(scope.account_ref) != scope:
        raise OtpError("INVALID_SCOPE")
    if replace_pending and (vault is None or not callable(stage_key)):
        raise OtpError("INVALID_CONFIG")
    if playwright_factory is None:
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            raise OtpError("BROWSER_RUNTIME_UNAVAILABLE") from None
        playwright_factory = sync_playwright
    print("Unitflow 可以直接作为学校的 TOTP 验证器，无需安装 Google 手机应用。")
    print("第 1 步：在学校连接验证器。程序会打开安全设置并定位 Google Authenticator。")
    print("程序会尽量自动打开绑定页面并导入密钥；手机确认和学校最后的绑定确认由你完成。")
    _try_current(root, "BINDING_SETUP")
    if vault is None:
        vault = vault_factory(root / ".unitflow" / "auth")
    existing = not replace_pending and scope in vault.list_scopes()
    if replace_pending:
        print("正在重新绑定。新密钥会先单独保存，实际自动登录验证通过后才在本机启用。")
        print("若学校仍显示旧的 Google Authenticator，请按学校设置流程由你本人处理；保留手机 Okta。")
    if existing:
        print("将继续上次尚未完成的同一轮绑定，使用本机已保存的密钥。")
        print("请勿重新生成或重置学校密钥。若学校已经换了密钥，请取消；本工具不会覆盖已有记录。")
    else:
        print("首次连接会打开 Google Authenticator 设置，请保留现有手机 Okta 验证方式。")
    browser = None
    login = None
    with _profile_lock(root / ".unitflow" / "school-browser" / scope.key) as profile:
        with playwright_factory() as playwright:
            try:
                try:
                    browser = playwright.chromium.launch_persistent_context(
                        user_data_dir=str(profile), channel="msedge", headless=False,
                        chromium_sandbox=True, accept_downloads=False, locale="en-SG", timeout=30000)
                except Exception:
                    raise OtpError("BROWSER_UNAVAILABLE") from None
                page = browser.pages[0] if browser.pages else browser.new_page()
                provider = provider_factory(scope, browser, page)
                identity = provider.probe()
                if identity.status == AuthStatus.PERMISSION_DENIED:
                    raise OtpError("ACCOUNT_MISMATCH")
                navigation = navigate_settings(page, scope=scope)
                if navigation == "BLOCKED":
                    raise OtpError("ORIGIN_MISMATCH")
                if password:
                    if password_login_factory is None:
                        from .password_login import PasswordLogin
                        password_login_factory = PasswordLogin
                    login = password_login_factory(scope, password)
                    password = None
                automatic = False
                if not existing:
                    automatic = _automatic_binding_key(page, scope, vault, login=login,
                        provider=provider, stage_key=stage_key)
                if not automatic:
                    if login is not None and navigation != "SETTINGS_READY":
                        _prefill_existing_login(page, login)
                    if page.is_closed() or _origin(page.url) != LOGIN_ORIGIN:
                        raise OtpError("ORIGIN_MISMATCH")
                    if locate_google_setup(page, scope=scope):
                        print("已自动定位到 Google Authenticator。请点击这一行的 Set up，并完成学校要求的身份确认。")
                if existing:
                    print("请在 Edge 回到上次尚未完成的 Google Authenticator 绑定步骤。")
                    print("1. 继续用本机已保存的密钥显示绑定验证码")
                if existing:
                    while True:
                        ready = input("按回车继续上次绑定并显示验证码；输入 0 暂停：").strip() or "1"
                        if ready == "1":
                            break
                        if ready == "0":
                            raise OtpError("INPUT_CANCELLED")
                        print("选项无效，请重新输入，浏览器会保持打开。")
                if not existing:
                    if automatic or _import_binding_key(page, scope, vault, stage_key=stage_key):
                        _display_binding_code(vault, scope)
                else:
                    print("本机已有这个账号的密钥，将使用已有记录，不会覆盖。")
                    _display_binding_code(vault, scope)
                while True:
                    print("第 3 步：在学校输入六位码并确认，完成后按回车验证连接。")
                    print("其他操作：1 刷新六位码；0 保存进度，下次继续。")
                    choice = input("已在学校确认后，回车继续：").strip() or "2"
                    if choice == "0":
                        print("本机密钥已保留；学校绑定是否完成尚未验证。")
                        raise OtpError("INPUT_CANCELLED")
                    if choice == "2":
                        return vault
                    if choice != "1":
                        print("请输入 1、2 或 0。")
                        continue
                    if page.is_closed() or _origin(page.url) != LOGIN_ORIGIN:
                        raise OtpError("ORIGIN_MISMATCH")
                    _display_binding_code(vault, scope)
            finally:
                password = None
                if login is not None:
                    login.clear()
                if browser is not None:
                    try:
                        browser.close()
                    except Exception:
                        pass
