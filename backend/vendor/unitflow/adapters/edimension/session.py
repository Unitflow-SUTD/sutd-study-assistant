"""One owner for an isolated Edge profile and a verified session snapshot.

Adapted from the local edimension-sync prototype; no original runtime data is used.
Only the calling worker touches Playwright. Other threads may set cancel_event.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from .models import ConnectionState as State, ConnectionStatus, Progress, SyncError


def failure(state, code, message, retryable=False):
    return SyncError(ConnectionStatus(state, code, message, retryable))


class DirectoryLock:
    """OS releases the lock after a crash; a leftover file is harmless."""

    def __init__(self, directory: Path):
        self.path = directory / ".unitflow-sync.lock"
        self.handle = None

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        handle = self.path.open("a+b")
        try:
            handle.seek(0, os.SEEK_END)
            if handle.tell() == 0:
                handle.write(b"0")
                handle.flush()
            handle.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            handle.close()
            raise failure(State.UNKNOWN, "BUSY", "Another sync is using this folder. Wait for it to finish.", True) from None
        self.handle = handle
        return self

    def __exit__(self, *_):
        if self.handle is not None:
            self.handle.close()
            self.handle = None


def response_status(response, base_url):
    """No absence-of-login-HTML heuristic may count as positive login proof."""
    code = response.status
    school = urlsplit(base_url)
    unexpected = ConnectionStatus(State.UNKNOWN, "UNEXPECTED_ORIGIN", "The school API origin changed. The operation has stopped.")
    try:
        endpoint = urlsplit(response.url)
        if (endpoint.scheme, endpoint.netloc) != (school.scheme, school.netloc):
            return unexpected
        if 300 <= code < 400:
            location = response.headers.get("location", "")
            target = urlsplit(urljoin(response.url, location))
            if target.scheme != school.scheme or target.netloc not in {school.netloc, "ease.sutd.edu.sg"}:
                return unexpected
            if location and (target.netloc == "ease.sutd.edu.sg" or
                             any(marker in target.path.lower() for marker in ("login", "/saml", "/sso"))):
                return ConnectionStatus(State.NEEDS_LOGIN, "LOGIN_REDIRECT", "School login is required.")
    except ValueError:
        return unexpected
    # Blackboard's attachment endpoint uses this exact 400 for content types
    # which cannot have attachments. Other 400 responses must remain errors.
    if code == 400 and re.fullmatch(r"/learn/api/public/v1/courses/[^/]+/contents/[^/]+/attachments", endpoint.path):
        try:
            payload = response.json()
        except Exception:
            payload = None
        if isinstance(payload, dict) and payload.get("message") == "The Content Item does not support file attachments":
            return ConnectionStatus(State.UNKNOWN, "ATTACHMENTS_UNSUPPORTED", "This content type does not support file attachments.")
    if code == 401:
        return ConnectionStatus(State.NEEDS_LOGIN, "SESSION_EXPIRED", "School login is required.")
    if code == 403:
        return ConnectionStatus(State.PERMISSION_DENIED, "ACCESS_DENIED", "The school denied access. Check your course permissions.")
    if code in (408, 429) or code >= 500:
        return ConnectionStatus(State.NETWORK_ERROR, "SOURCE_UNAVAILABLE", "The school service is temporarily unavailable. Try again later.", True)
    if not 200 <= code < 300:
        return ConnectionStatus(State.UNKNOWN, "SOURCE_RESPONSE", "The school API returned an unrecognised response.", True)
    content_type = response.headers.get("content-type", "").lower()
    if "json" not in content_type:
        body = response.text()[:16384].lower()
        if any(marker in body for marker in ('name="password"', 'type="password"', "auth-saml/saml/login", "sso login", "loginpage")):
            return ConnectionStatus(State.NEEDS_LOGIN, "LOGIN_PAGE", "The school returned a login page.")
        return ConnectionStatus(State.UNKNOWN, "UNEXPECTED_CONTENT", "The school API did not return the expected data.", True)
    return ConnectionStatus(State.VALID, "OK", "The school session is valid.")


class SessionManager:
    def __init__(self, settings, cancel_event, on_progress):
        self.settings = settings
        self.cancel_event = cancel_event
        self.on_progress = on_progress
        self.context = None
        self._playwright = None
        self._lock = DirectoryLock(settings.data_dir)
        self._owner = None
        self._valid = False
        self._restore_tried = False
        self._reauth_used = False
        self._context_closed = False

    def __enter__(self):
        self._lock.__enter__()
        self._owner = threading.get_ident()
        return self

    def check_owner(self):
        if self._owner != threading.get_ident():
            raise RuntimeError("Use SyncClient in the same worker thread. Only cancel() may be called across threads.")
        self.check_cancelled()

    def check_cancelled(self):
        if self.cancel_event.is_set():
            raise failure(State.UNKNOWN, "CANCELLED", "Sync cancelled.")

    def _launch(self, visible=False):
        self.check_owner()
        if self._playwright is None:
            from playwright.sync_api import sync_playwright
            self._playwright = sync_playwright().start()
        if self.context is not None:
            try:
                self.context.close()
            except Exception:
                pass
            self.context = None
        try:
            self.context = self._playwright.chromium.launch_persistent_context(
                user_data_dir=str(self.settings.data_dir / "browser-profile"),
                channel=self.settings.browser_channel,
                headless=not visible,
                chromium_sandbox=True,
                accept_downloads=False,
                locale="en-SG",
            )
            self._context_closed = False
            self.context.on("close", lambda *_: setattr(self, "_context_closed", True))
        except Exception:
            raise failure(State.UNKNOWN, "BROWSER_UNAVAILABLE", "The Unitflow browser could not start. Check that Edge is installed and no other sync is using it.", True) from None

    def _json_once(self, url):
        self.check_owner()
        if self.context is None:
            self._launch()
        if self._context_closed:
            raise failure(State.UNKNOWN, "BROWSER_CLOSED", "The Unitflow browser was closed. Run the sync again.", True)
        try:
            response = self.context.request.get(
                url, timeout=self.settings.request_timeout_s * 1000,
                max_redirects=0, fail_on_status_code=False,
            )
        except Exception:
            self._valid = False
            raise failure(State.NETWORK_ERROR, "REQUEST_FAILED", "Could not connect to the school. Check your network and try again.", True) from None
        try:
            status = response_status(response, self.settings.base_url)
            if status.state != State.VALID:
                if status.state == State.NEEDS_LOGIN:
                    self._valid = False
                raise SyncError(status)
            try:
                data = response.json()
            except Exception:
                raise failure(State.UNKNOWN, "INVALID_JSON", "The school returned unrecognised data.", True) from None
            if not isinstance(data, dict):
                raise failure(State.UNKNOWN, "INVALID_DATA", "The school API data format has changed.")
            return data
        finally:
            response.dispose()

    def probe(self):
        try:
            user = self._json_once(self.settings.base_url + "/learn/api/public/v1/users/me")
            if not isinstance(user.get("id"), str) or not user["id"]:
                return ConnectionStatus(State.UNKNOWN, "INVALID_USER", "A valid school user identity has not been obtained.")
            self._valid = True
            return ConnectionStatus(State.VALID, "OK", "The school session is valid.")
        except SyncError as exc:
            if exc.status.code == "CANCELLED":
                raise
            return exc.status

    def _save_verified(self):
        if not self._valid or self.context is None:
            return
        temporary = None
        try:
            raw = self.context.storage_state(indexed_db=True)
            # Do not capture passwords, passkeys, or virtual authenticators.
            state = {"cookies": raw["cookies"], "origins": raw["origins"]}
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.settings.data_dir,
                                             prefix=".session-", suffix=".tmp", delete=False) as handle:
                temporary = Path(handle.name)
                json.dump(state, handle, ensure_ascii=False, allow_nan=False)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, self.settings.data_dir / "storage_state.json")
        except Exception:
            self.on_progress(Progress("SESSION", message="The session snapshot could not be saved. The existing snapshot was kept."))
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

    def ensure_authenticated(self):
        status = self.probe()
        if status.state == State.NEEDS_LOGIN and not self._restore_tried:
            self._restore_tried = True
            path = self.settings.data_dir / "storage_state.json"
            if path.is_file():
                try:
                    raw = json.loads(path.read_text(encoding="utf-8"))
                    self.context.set_storage_state({"cookies": raw["cookies"], "origins": raw["origins"]})
                except Exception:
                    self.on_progress(Progress("SESSION", message="The saved session could not be restored. Normal school authentication will be used."))
                status = self.probe()
        if status.state == State.NEEDS_LOGIN and self.settings.interactive:
            return self.login()
        if status.state != State.VALID:
            raise SyncError(status)
        self._save_verified()
        return status

    def login(self):
        self.check_owner()
        status = self.probe()
        if status.state == State.VALID:
            self._save_verified()
            return status
        if status.state != State.NEEDS_LOGIN:
            raise SyncError(status)
        if not self.settings.interactive:
            raise SyncError(status)
        self.on_progress(Progress("WAITING_AUTH", message="Complete school login and MFA in the Unitflow Edge window. The task will resume automatically."))
        self._launch(visible=True)
        page = self.context.pages[0] if self.context.pages else self.context.new_page()
        try:
            page.goto(self.settings.base_url, wait_until="domcontentloaded", timeout=self.settings.request_timeout_s * 1000)
        except Exception:
            # Navigation may be interrupted by a legitimate SSO redirect.
            pass
        deadline = time.monotonic() + self.settings.login_timeout_s
        while time.monotonic() < deadline:
            self.check_cancelled()
            if self._context_closed or not self.context.pages:
                raise failure(State.NEEDS_LOGIN, "LOGIN_CLOSED", "The login window was closed. Run the task again.")
            status = self.probe()
            if status.state == State.VALID:
                self._save_verified()
                self.on_progress(Progress("SESSION", message="Authentication completed. Resuming your task."))
                return status
            if status.state in (State.PERMISSION_DENIED, State.UNKNOWN):
                raise SyncError(status)
            self.cancel_event.wait(2)
        if status.state == State.NETWORK_ERROR:
            raise SyncError(status)
        raise failure(State.NEEDS_LOGIN, "LOGIN_TIMEOUT", "School authentication timed out. Try again.", True)

    def recover(self):
        """At most one coordinated reauthentication per client run."""
        status = self.probe()
        if status.state == State.VALID:
            return status
        if status.state != State.NEEDS_LOGIN or self._reauth_used:
            raise SyncError(status)
        self._reauth_used = True
        return self.login()

    def json(self, url):
        try:
            return self._json_once(url)
        except SyncError as exc:
            if exc.status.state != State.NEEDS_LOGIN:
                raise
            self.recover()
            return self._json_once(url)

    def __exit__(self, *_):
        try:
            self._save_verified()
        finally:
            try:
                if self.context is not None:
                    try:
                        self.context.close()
                    except Exception:
                        self.on_progress(Progress("SESSION", message="The Unitflow browser session ended, but browser shutdown could not be confirmed."))
            finally:
                try:
                    if self._playwright is not None:
                        try:
                            self._playwright.stop()
                        except Exception:
                            self.on_progress(Progress("SESSION", message="Browser driver cleanup could not be confirmed."))
                finally:
                    self.context = self._playwright = None
                    self._owner = None
                    self._lock.__exit__()
