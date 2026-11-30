"""Durable first binding and verified rebinds for trusted local callers.

Candidates stay separate from the active key until an automatic OTP and an
expected-account identity check succeed. No key is returned through this API.
"""
from __future__ import annotations

from contextlib import contextmanager
import ctypes
import hashlib
import os
import re
import stat
import threading

from .contracts import AuthResult, AuthStatus, OtpError
from .vault import Vault, _FileInformation, _is_link, _kernel_api


class BindingStore:
    def __init__(self, directory, *, protector=None):
        self.active = Vault(directory, protector=protector)
        self.pending = Vault(self.active.directory / "pending", protector=protector)
        self._held = {}
        self._guard = threading.Lock()

    @contextmanager
    def lock(self, scope):
        """Guard an entire connection flow; nonblocking and thread-reentrant.

        Other instances and processes see BINDING_BUSY. Keep this guard around
        candidate selection, school validation and promotion to bind the test to
        the same candidate. The digest check is an additional stale-test guard.
        """
        scope = self.active._scope(scope)
        key, owner = scope.key, threading.get_ident()
        with self._guard:
            held = self._held.get(key)
            if held is not None and held[0] != owner:
                raise OtpError("BINDING_BUSY")
            nested = held is not None
            self._held[key] = (owner, 1 if held is None else held[1] + 1)
        try:
            if nested:
                yield
            else:
                with self.active._directories():
                    self.active._scan()
                    with self._file_lock(key):
                        yield
        except OtpError:
            raise
        except OSError:
            raise OtpError("VAULT_IO_ERROR") from None
        finally:
            with self._guard:
                _, depth = self._held[key]
                if depth == 1:
                    del self._held[key]
                else:
                    self._held[key] = (owner, depth - 1)

    @contextmanager
    def _file_lock(self, key):
        path = self.active.directory / (".binding-" + key + ".lock")
        if os.name == "nt":
            import msvcrt
            api = _kernel_api()
            # OPEN_ALWAYS, OPEN_REPARSE_POINT, no SHARE_DELETE. Inspect the
            # actual opened object, so a substituted link is never followed.
            handle = api.CreateFileW(str(path), 0x80000000 | 0x40000000,
                                     0x1 | 0x2, None, 4, 0x00200000, None)
            if handle == ctypes.c_void_p(-1).value:
                raise OtpError("BINDING_BUSY" if ctypes.get_last_error() == 32 else "VAULT_IO_ERROR")
            try:
                info = _FileInformation()
                if not api.GetFileInformationByHandle(handle, ctypes.byref(info)):
                    raise OtpError("VAULT_IO_ERROR")
                if info.attributes & (0x400 | 0x10) or info.links != 1:
                    raise OtpError("UNSAFE_VAULT_PATH")
                descriptor = msvcrt.open_osfhandle(handle, os.O_RDWR | os.O_BINARY)
                handle = None
            finally:
                if handle is not None:
                    api.CloseHandle(handle)
        else:
            descriptor = os.open(path, os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o600)
        with os.fdopen(descriptor, "r+b") as stream:
            info = os.fstat(stream.fileno())
            if _is_link(info) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise OtpError("UNSAFE_VAULT_PATH")
            locked = False
            try:
                if os.name == "nt":
                    import msvcrt
                    stream.seek(0)
                    try:
                        msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                    except OSError:
                        raise OtpError("BINDING_BUSY") from None
                else:
                    import fcntl
                    try:
                        fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    except OSError:
                        raise OtpError("BINDING_BUSY") from None
                locked = True
                if info.st_size == 0:
                    stream.write(b"\0")
                    stream.flush()
                elif info.st_size != 1:
                    raise OtpError("INVALID_VAULT_DATA")
                yield
            finally:
                if locked:
                    if os.name == "nt":
                        stream.seek(0)
                        msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
                    else:
                        fcntl.flock(stream.fileno(), fcntl.LOCK_UN)

    @staticmethod
    def _record(vault, scope):
        try:
            with vault._directories():
                vault._scan()
                return vault._validated_record(scope)
        except OtpError as error:
            if error.code == "NOT_CONFIGURED":
                return None
            raise
        except Exception:
            raise OtpError("VAULT_IO_ERROR") from None

    def list_scopes(self):
        scopes = {scope.key: scope for scope in self.active.list_scopes()}
        scopes.update({scope.key: scope for scope in self.pending.list_scopes()})
        return [scopes[key] for key in sorted(scopes)]

    def has_active(self, scope):
        with self.lock(scope):
            return self._record(self.active, scope) is not None

    def has_pending(self, scope):
        with self.lock(scope):
            candidate = self._record(self.pending, scope)
            return candidate is not None and candidate != self._record(self.active, scope)

    def stage(self, scope, config, *, replace=False):
        """Save a candidate; only an explicit restart replaces a pending key."""
        with self.lock(scope):
            previous = self._record(self.pending, scope)
            if previous is not None and not replace:
                raise OtpError("ALREADY_ENROLLED")
            record = self.pending._encode_record(scope, config)
            self.pending._replace_record(scope, record, expected_revision=(
                None if previous is None else hashlib.sha256(previous).hexdigest()))

    def pending_revision(self, scope):
        with self.lock(scope):
            record = self._record(self.pending, scope)
            if record is None:
                raise OtpError("NOT_CONFIGURED")
            return hashlib.sha256(record).hexdigest()

    def promote(self, scope, expected_revision, result, *, automatic_submitted):
        """Commit a tested candidate, preserving active storage on failure.

        The caller is a trusted in-process adapter. READY from an existing
        session or a user's confirmation alone must never use this code.
        """
        scope = self.active._scope(scope)
        if (not isinstance(result, AuthResult) or result.scope != scope
                or result.status is not AuthStatus.READY
                or result.code != "AUTOMATIC_OTP_VERIFIED" or automatic_submitted is not True):
            raise OtpError("BINDING_NOT_VERIFIED")
        if not isinstance(expected_revision, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_revision):
            raise OtpError("BINDING_CHANGED")
        with self.lock(scope):
            candidate = self._record(self.pending, scope)
            if candidate is None or hashlib.sha256(candidate).hexdigest() != expected_revision:
                raise OtpError("BINDING_CHANGED")
            active = self._record(self.active, scope)
            if candidate == active:
                return
            self.active._replace_record(scope, candidate, expected_revision=(
                None if active is None else hashlib.sha256(active).hexdigest()))
            # Keep the encrypted candidate as the commit marker. has_pending
            # compares exact ciphertext, making a crash after replacement safe.
            # A new rebind explicitly replaces only this pending record.
