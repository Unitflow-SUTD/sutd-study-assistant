"""English offline console. Secrets enter only through masked local input."""
from __future__ import annotations

import argparse
import getpass
import json
import math
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import warnings

from . import __version__
from .contracts import AuthScope, AuthStatus, OtpError


_PUBLIC_ERRORS = frozenset({
    "INVALID_COMMAND", "HIDDEN_INPUT_UNAVAILABLE", "INPUT_CANCELLED",
    "INVALID_TOTP_PARAMETERS", "INVALID_SELECTION", "INVALID_SCOPE", "INVALID_ORIGIN",
    "INVALID_CONFIG", "INVALID_SECRET", "INVALID_URI", "INVALID_ALGORITHM",
    "INVALID_DIGITS", "INVALID_PERIOD", "INVALID_TIME", "VAULT_UNAVAILABLE",
    "VAULT_PROTECTION_FAILED", "INVALID_VAULT_DATA", "UNSAFE_VAULT_PATH",
    "VAULT_IO_ERROR", "ALREADY_ENROLLED", "NOT_CONFIGURED", "ORIGIN_MISMATCH",
})


def application_root() -> Path:
    """Portable installs keep local state beside the EXE, independent of CWD."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # argparse normally echoes rejected arguments, which could contain a seed.
        raise OtpError("INVALID_COMMAND")


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog="Unitflow-OTP", add_help=False,
        description="Offline Windows TOTP prototype. Run without options for the English menu.",
    )
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--help", action="store_true", help="Show this help without opening the vault")
    actions.add_argument("--demo", action="store_true", help="Run the safe offline demo with public test data")
    actions.add_argument("--diagnose", action="store_true", help="Show offline checks without opening the vault")
    return parser


def _read_secret(prompt: str = "Secret key or otpauth URI (hidden): ") -> str:
    """Fail closed before getpass can fall back to an echoing input stream."""
    if not sys.stdin.isatty():
        raise OtpError("HIDDEN_INPUT_UNAVAILABLE")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            return getpass.getpass(prompt)
    except getpass.GetPassWarning:
        raise OtpError("HIDDEN_INPUT_UNAVAILABLE") from None
    except (EOFError, KeyboardInterrupt):
        raise OtpError("INPUT_CANCELLED") from None


def _open_vault():
    from .vault import Vault
    return Vault(application_root() / ".unitflow" / "auth")


def _error(exc: Exception) -> None:
    code = exc.code if isinstance(exc, OtpError) and isinstance(exc.code, str) and exc.code in _PUBLIC_ERRORS else "OPERATION_FAILED"
    print(f"Error: {code}.")
    if code == "HIDDEN_INPUT_UNAVAILABLE":
        print("Open this program in a local Windows console that supports hidden input.")
    elif code == "ALREADY_ENROLLED":
        print("This account scope already exists. This prototype cannot replace or delete it.")


def diagnose() -> int:
    print(f"Unitflow-OTP {__version__} - Offline diagnostics")
    print("Network, AI and scheduled tasks: not used by this prototype.")
    print("Vault: not opened; no account data checked or created.")
    print("Runtime: " + ("bundled portable application" if getattr(sys, "frozen", False) else "source Python"))
    if os.name == "nt":
        print("DPAPI: Windows user protection supported; run the safe demo to test encryption.")
    else:
        print("DPAPI: unavailable on this platform; Windows is required for the vault and demo.")
    print("Clock: uses this computer's current time; verify Windows date, time and time zone manually.")
    print("School SSO and real downloads: not implemented or tested.")
    return 0


def _safe_text(value: str) -> str:
    # Public account labels may still contain terminal control characters.
    return json.dumps(value, ensure_ascii=True)


def _show_scopes(vault):
    scopes = vault.list_scopes()
    if not scopes:
        print("No accounts are configured.")
        return scopes
    for index, scope in enumerate(scopes, 1):
        print(f"{index}. Provider: {_safe_text(scope.provider)} | Account: {_safe_text(scope.account_ref)} | Origin: {_safe_text(scope.origin)}")
    return scopes


def _add_account() -> None:
    from .totp import TotpConfig, parse_uri
    print("Add only an account you control. Never enter a password, recovery code or current OTP.")
    print("The existing authenticator must remain available. Enrollment does not contact any service.")
    scope = AuthScope(
        input("Provider ID (for example, school): ").strip(),
        input("Account label (local reference): ").strip(),
        input("Exact HTTPS origin (for example, https://login.example.edu): ").strip(),
    )
    hidden = _read_secret()
    try:
        if hidden.startswith("otpauth:"):
            config = parse_uri(hidden)
        else:
            algorithm = input("Algorithm [SHA1]: ").strip().upper() or "SHA1"
            digits_text = input("Digits [6]: ").strip() or "6"
            period_text = input("Period in seconds [30]: ").strip() or "30"
            if not re.fullmatch(r"[0-9]{1,3}", digits_text) or not re.fullmatch(r"[0-9]{1,3}", period_text):
                raise OtpError("INVALID_TOTP_PARAMETERS")
            config = TotpConfig(hidden, algorithm=algorithm, digits=int(digits_text), period=int(period_text))
        _open_vault().enroll(scope, config)
        print("Account saved with Windows user protection. The secret was not displayed.")
    finally:
        # Python cannot guarantee memory erasure; avoid retaining local references.
        hidden = None


def _view_code() -> None:
    vault = _open_vault()
    scopes = _show_scopes(vault)
    if not scopes:
        return
    selected = input("Account number (blank to cancel): ").strip()
    if not selected:
        print("Code view cancelled.")
        return
    if not selected.isascii() or not selected.isdecimal() or not 1 <= int(selected) <= len(scopes):
        raise OtpError("INVALID_SELECTION")
    print("The current OTP will be visible in this console. It will not be copied to the clipboard.")
    if input("Type VIEW to display it now: ").strip() != "VIEW":
        print("Code view cancelled.")
        return
    scope = scopes[int(selected) - 1]
    code = vault.get_code(scope, scope.origin)
    if not isinstance(code.value, str) or not re.fullmatch(r"(?:[0-9]{6}|[0-9]{8})", code.value):
        raise OtpError("INVALID_CONFIG")
    if not isinstance(code.valid_for, (int, float)) or not math.isfinite(code.valid_for) or code.valid_for < 0:
        raise OtpError("INVALID_CONFIG")
    print(f"Current OTP: {code.value}  |  Valid for about {math.ceil(code.valid_for)} seconds.")
    print("This output remains in console history. Close the window when finished.")


def _demo_parent(root: Path) -> Path:
    parent = root / ".local"
    if parent.exists() or parent.is_symlink():
        details = parent.lstat()
        if not stat.S_ISDIR(details.st_mode) or getattr(details, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise OtpError("UNSAFE_VAULT_PATH")
    parent.mkdir(exist_ok=True)
    return parent


def _run_demo() -> int:
    from .broker import AuthBroker
    from .demo import PUBLIC_DEMO_SECRET, demo_scopes, run_demo
    from .totp import TotpConfig
    from .vault import Vault
    print("Safe offline demo: public RFC test data; simulated services and downloads only.")
    print("A temporary encrypted vault is created under .local and removed after the demo.")
    parent = _demo_parent(application_root())
    with tempfile.TemporaryDirectory(prefix="otp-demo-", dir=parent) as directory:
        vault = Vault(Path(directory) / "auth")
        for scope in demo_scopes():
            vault.enroll(scope, TotpConfig(PUBLIC_DEMO_SECRET))
        results = run_demo(AuthBroker(vault))
        success = True
        for result in results:
            print(f"{_safe_text(result.scope.account_ref)}: {result.status.value} ({result.code})")
            if result.status == AuthStatus.READY:
                print("Simulated download completed; no file or network download was performed.")
            else:
                success = False
        print("Demo finished. No real account was used and no OTP was displayed.")
        return 0 if success else 1


def _menu() -> int:
    while True:
        print(f"\nUnitflow-OTP {__version__} - English console")
        print("1. Run safe offline demo (recommended first)")
        print("2. Add an account (hidden secret input)")
        print("3. List configured accounts")
        print("4. View current OTP (manual display)")
        print("5. Offline diagnostics")
        print("0. Exit")
        choice = input("Choose an option: ").strip()
        if choice == "0":
            print("Goodbye.")
            return 0
        try:
            if choice == "1":
                _run_demo()
            elif choice == "2":
                _add_account()
            elif choice == "3":
                _show_scopes(_open_vault())
            elif choice == "4":
                _view_code()
            elif choice == "5":
                diagnose()
            else:
                print("Choose 0, 1, 2, 3, 4 or 5.")
        except Exception as exc:
            _error(exc)


def main(argv: list[str] | None = None) -> int:
    try:
        args = _parser().parse_args(argv)
        if args.help:
            _parser().print_help()
            return 0
        if args.diagnose:
            return diagnose()
        if args.demo:
            return _run_demo()
        return _menu()
    except (EOFError, KeyboardInterrupt):
        print("\nInput closed. Goodbye.")
        return 0
    except Exception as exc:
        _error(exc)
        if isinstance(exc, OtpError) and exc.code == "INVALID_COMMAND":
            print("Use --help for available commands. Enter secrets only through the console menu.")
            return 2
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
