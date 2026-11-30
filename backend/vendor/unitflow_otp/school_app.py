"""Chinese portable school entry, with credential-free runtime checks."""
from __future__ import annotations

import json
import os
from pathlib import Path
import struct
import sys
import tempfile

from . import __version__


def _find_edge():
    for variable in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA"):
        base = os.environ.get(variable)
        if base:
            path = Path(base) / "Microsoft" / "Edge" / "Application" / "msedge.exe"
            if path.is_file():
                return path
    return None


def runtime_diagnostics():
    """Return fixed metadata only; never read or create an enrollment/profile."""
    runtime_ready = False
    try:
        from playwright.sync_api import sync_playwright
        from playwright._impl._driver import compute_driver_executable
        node, driver = compute_driver_executable()
        runtime_ready = callable(sync_playwright) and Path(node).is_file() and Path(driver).is_file()
    except Exception:
        pass
    return {"version": __version__, "portable": bool(getattr(sys, "frozen", False)),
            "windows_x64": os.name == "nt" and struct.calcsize("P") == 8,
            "browser_runtime": runtime_ready, "edge_installed": _find_edge() is not None}


def _ready(report):
    return all(report.get(key) is True for key in ("windows_x64", "browser_runtime", "edge_installed"))


def _live_main():
    from .school_ui import set_language
    from .school_cli import main
    set_language("zh")
    return main()


def self_test():
    """Test bundled DPAPI/driver/Edge with synthetic data and routed pages only."""
    from playwright.sync_api import sync_playwright
    from .bindings import BindingStore
    from .cli import application_root
    from .contracts import AuthResult, AuthScope, AuthStatus
    from .demo import PUBLIC_DEMO_SECRET
    from .school_cli import _held_directory
    from .totp import TotpConfig, generate

    scope = AuthScope("portable-self-test", "public-synthetic-account", "https://unitflow-self-test.invalid")
    report = {"version": __version__, "dpapi": False, "browser_runtime": False,
              "intercepted_page_requests": 0, "school_requests": 0}
    # This newly allocated temporary directory contains only public fixtures.
    # Pin its parent and verify containment before TemporaryDirectory cleanup.
    with _held_directory(application_root() / ".local" / "self-tests") as parent:
        with tempfile.TemporaryDirectory(prefix="public-", dir=parent) as temporary:
            scratch = Path(temporary)
            if not scratch.resolve().is_relative_to(parent.resolve()):
                raise ValueError("INVALID_TEST_DIRECTORY")
            store = BindingStore(scratch / "auth")
            config = TotpConfig(PUBLIC_DEMO_SECRET)
            with store.lock(scope):
                store.stage(scope, config)
                revision = store.pending_revision(scope)
                code = store.pending.get_code(scope, scope.origin, at=59)
                if code.value != generate(config, at=59).value:
                    raise ValueError("SELF_TEST_FAILED")
                # Synthetic acceptance verifies storage lifecycle only, not a school login.
                store.promote(scope, revision,
                    AuthResult(scope, AuthStatus.READY, "AUTOMATIC_OTP_VERIFIED"), automatic_submitted=True)
            reopened = BindingStore(scratch / "auth")
            report["dpapi"] = (reopened.has_active(scope) and not reopened.has_pending(scope)
                               and reopened.active.get_code(scope, scope.origin, at=59).value == code.value)
            config = code = None
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(channel="msedge", headless=True, chromium_sandbox=True)
                try:
                    context = browser.new_context(accept_downloads=False, service_workers="block")
                    def local_only(route):
                        report["intercepted_page_requests"] += 1
                        route.fulfill(status=200, content_type="text/html",
                            body="<!doctype html><title>Unitflow local self-test</title><p>Public fixture</p>")
                    context.route("**/*", local_only)
                    page = context.new_page()
                    page.goto(scope.origin + "/", wait_until="domcontentloaded", timeout=15000)
                    report["browser_runtime"] = (page.title() == "Unitflow local self-test"
                                                 and report["intercepted_page_requests"] > 0)
                finally:
                    browser.close()
    print(json.dumps(report, sort_keys=True))
    return 0 if report["dpapi"] and report["browser_runtime"] else 1


def main(argv=None):
    # Keep diagnostics and the bundled driver independent of inherited debug hooks.
    for name in ("DEBUG", "PWDEBUG", "PLAYWRIGHT_NODEJS_PATH", "NODE_OPTIONS", "NODE_PATH"):
        os.environ.pop(name, None)
    arguments = list(sys.argv[1:] if argv is None else argv)
    if arguments not in ([], ["--version"], ["--help"], ["--diagnose"], ["--self-test"]):
        print("不支持这个启动选项。请双击 Start-Unitflow.bat 连接学校账号。")
        return 2
    try:
        if arguments == ["--version"]:
            print("Unitflow-OTP " + __version__)
            return 0
        if arguments == ["--help"]:
            print("双击 Start-Unitflow.bat，即可首次绑定、日常登录或重新绑定学校账号。")
            print("诊断选项：--version 查看版本；--diagnose 检查运行环境；--self-test 使用公开测试数据自检。")
            return 0
        report = runtime_diagnostics()
        if arguments == ["--diagnose"]:
            print(json.dumps(report, sort_keys=True))
            return 0 if _ready(report) else 1
        if not _ready(report):
            if not report["windows_x64"]:
                print("这个测试版需要 64 位 Windows 10 或 Windows 11。")
            elif not report["browser_runtime"]:
                print("缺少运行文件。请重新完整解压原始 ZIP，并保留整个 app 文件夹。")
            else:
                print("需要 Microsoft Edge 浏览器。安装后，请重新双击 Start-Unitflow.bat。")
            return 1
        if arguments == ["--self-test"]:
            return self_test()
        return _live_main()
    except (KeyboardInterrupt, EOFError):
        print("操作已取消。下次双击 Start-Unitflow.bat 可以继续。")
        return 1
    except Exception:
        print("本次操作未能完成。请检查是否完整解压，并使用较短的可写路径，例如 D:\\UnitflowOTP。")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
