"""Thin console entry for the self-contained Windows distribution.

Business operations remain in cli/SyncClient. Diagnostic modes are local only;
the optional browser check uses a temporary empty profile and about:blank.
"""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version as package_version
import json
import os
from pathlib import Path
import platform
import sys
import tempfile

from playwright.sync_api import sync_playwright

# Absolute imports also work when this file is the PyInstaller entry script.
from unitflow.adapters.edimension import cli
from unitflow.adapters.edimension.settings import _default_application_dir


_DIAGNOSTICS = {"--diagnose", "--diagnose-driver", "--diagnose-browser"}
_EDGE_MESSAGE = "Microsoft Edge was not found. Install Microsoft Edge for Windows, then try again. History, saved settings and old-record import remain available offline."


def application_root(explicit: Path | None = None) -> Path:
    """Resolve application data ownership independently of cwd and resources."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(explicit).expanduser().resolve() if explicit is not None else _default_application_dir()


def find_edge() -> Path | None:
    """Inspect executable locations only, never browser profiles or passwords."""
    for variable in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA"):
        value = os.environ.get(variable)
        if not value:
            continue
        candidate = Path(value) / "Microsoft" / "Edge" / "Application" / "msedge.exe"
        try:
            if candidate.is_file():
                return candidate
        except OSError:
            continue
    return None


def _root_writable(root: Path) -> bool:
    try:
        # No private-state or material directories are created by a diagnostic.
        with tempfile.TemporaryFile(prefix="unitflow-write-test-", dir=root) as handle:
            handle.write(b"Unitflow local write check")
            handle.flush()
        return True
    except OSError:
        return False


def diagnose(root: Path, mode: str = "--diagnose") -> int:
    """Emit allowlisted facts; external exception messages never reach stdout."""
    try:
        release = package_version("unitflow-backend")
    except PackageNotFoundError:
        release = "unknown"
    row = {
        "version": release,
        "python": platform.python_version(),
        "frozen": bool(getattr(sys, "frozen", False)),
        "application_root": str(root),
        "root_writable": _root_writable(root),
        "edge_found": find_edge() is not None,
        "driver_ready": None,
        "browser_ready": None,
        "code": "OK",
    }
    if not row["root_writable"]:
        row["code"] = "APPLICATION_NOT_WRITABLE"
    elif not row["edge_found"]:
        row["code"] = "BROWSER_UNAVAILABLE"

    if mode != "--diagnose" and row["root_writable"]:
        row["driver_ready"] = False
        try:
            with sync_playwright() as engine:
                row["driver_ready"] = True
                if mode == "--diagnose-browser":
                    row["browser_ready"] = False
                    if row["edge_found"]:
                        with tempfile.TemporaryDirectory(prefix="unitflow-browser-test-", dir=root) as temporary:
                            context = engine.chromium.launch_persistent_context(
                                user_data_dir=str(Path(temporary) / "empty-profile"),
                                channel="msedge", headless=True, accept_downloads=False,
                                chromium_sandbox=True,
                                args=["--disable-background-networking", "--disable-component-update", "--no-first-run"],
                            )
                            try:
                                page = context.pages[0] if context.pages else context.new_page()
                                page.goto("about:blank")
                            finally:
                                context.close()
                        row["browser_ready"] = True
        except Exception:
            row["code"] = "BROWSER_UNAVAILABLE" if row["driver_ready"] else "DRIVER_UNAVAILABLE"
    print(json.dumps(row, ensure_ascii=False, indent=2))
    return 0 if row["code"] == "OK" else 2


def _requires_edge(args) -> bool:
    if args.command in {"login", "courses", "preview", "sync", "run", "watch"}:
        return True
    return args.command == "configure" and not args.course_id


def _pause_after_menu() -> None:
    if sys.stdin is None or not sys.stdin.isatty():
        return
    try:
        input("\nPress Enter to close this window...")
    except (EOFError, KeyboardInterrupt):
        pass


def main(argv: list[str] | None = None, *, application_dir: Path | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    root = application_root(application_dir)
    os.environ["UNITFLOW_HOME"] = str(root)
    try:
        if any(option in _DIAGNOSTICS for option in args):
            if len(args) != 1:
                print("Use one diagnostic option by itself: --diagnose, --diagnose-driver or --diagnose-browser.", file=sys.stderr)
                return 2
            return diagnose(root, args[0])
        parsed = cli._parser().parse_args(args)
        if _requires_edge(parsed) and find_edge() is None:
            print(_EDGE_MESSAGE, file=sys.stderr)
            return 2
        if not args and find_edge() is None:
            print(_EDGE_MESSAGE, file=sys.stderr)
        return cli.main(args)
    except SystemExit as error:
        if error.code == 0:
            print("\nPortable diagnostics: --diagnose (local checks), --diagnose-driver (driver check), --diagnose-browser (empty-profile browser check).")
        return error.code if isinstance(error.code, int) else 2
    except (EOFError, KeyboardInterrupt):
        print("\nOperation stopped.")
        return 130
    except Exception:
        print("\nUnitflow could not complete this operation. Extract the full test package again and check directory permissions, or share the version and diagnostic results with the team.", file=sys.stderr)
        return 1
    finally:
        if not args:
            _pause_after_menu()


if __name__ == "__main__":
    raise SystemExit(main())
