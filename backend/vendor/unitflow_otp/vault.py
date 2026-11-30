"""Bound, user-scoped DPAPI storage for the trusted local SDK.

DPAPI protects stored data, not a process compromised by the same Windows user.
Python also cannot guarantee erasure of all transient plaintext copies in memory.
No plaintext fallback or public credential export/delete API is provided.
Binding lifecycle replacement uses guarded internal ciphertext operations.
"""
from __future__ import annotations

import base64
from contextlib import contextmanager, ExitStack
import ctypes
from ctypes import wintypes
import hashlib
import json
import os
from pathlib import Path
import re
import stat
from typing import Protocol
import uuid

from .contracts import AuthScope, OtpError, normalize_origin
from .totp import TotpConfig, TotpCode, generate


_MAX_CIPHERTEXT = 65_536
_MAX_RECORD = 100_000
_MAX_PLAINTEXT = 16_384
_REPARSE_POINT = 0x400
_MANAGED_FILE = re.compile(r"([0-9a-f]{64})\.json\Z")
_ENTROPY_PREFIX = b"unitflow-otp-vault-v1:"


class _Protector(Protocol):
    def protect(self, data: bytes, entropy: bytes) -> bytes: ...
    def unprotect(self, data: bytes, entropy: bytes) -> bytes: ...


class _DataBlob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]


class WindowsProtector:
    """DPAPI under the current user; never uses CRYPTPROTECT_LOCAL_MACHINE.

    Optional entropy is a public binding to a scope, not an additional password.
    Reference: Microsoft's CryptProtectData / CryptUnprotectData documentation.
    """

    def __init__(self):
        if os.name != "nt":
            raise OtpError("VAULT_UNAVAILABLE")
        try:
            # Load only the Windows system copies, never an application-folder DLL.
            self._crypt = ctypes.WinDLL("crypt32.dll", use_last_error=True, winmode=0x800)
            self._kernel = ctypes.WinDLL("kernel32.dll", use_last_error=True, winmode=0x800)
            blob = ctypes.POINTER(_DataBlob)
            self._crypt.CryptProtectData.argtypes = [blob, wintypes.LPCWSTR, blob, ctypes.c_void_p,
                                                     ctypes.c_void_p, wintypes.DWORD, blob]
            self._crypt.CryptProtectData.restype = wintypes.BOOL
            self._crypt.CryptUnprotectData.argtypes = [blob, ctypes.c_void_p, blob, ctypes.c_void_p,
                                                       ctypes.c_void_p, wintypes.DWORD, blob]
            self._crypt.CryptUnprotectData.restype = wintypes.BOOL
            self._kernel.LocalFree.argtypes = [ctypes.c_void_p]
            self._kernel.LocalFree.restype = ctypes.c_void_p
        except Exception:
            raise OtpError("VAULT_UNAVAILABLE") from None

    def protect(self, data: bytes, entropy: bytes) -> bytes:
        return self._transform(data, entropy, decrypt=False)

    def unprotect(self, data: bytes, entropy: bytes) -> bytes:
        return self._transform(data, entropy, decrypt=True)

    def _transform(self, data: bytes, entropy: bytes, *, decrypt: bool) -> bytes:
        if (not isinstance(data, bytes) or not 0 < len(data) <= _MAX_CIPHERTEXT
                or not isinstance(entropy, bytes) or not 0 < len(entropy) <= 1_024):
            raise OtpError("VAULT_PROTECTION_FAILED")
        output = _DataBlob()
        source_buffer = ctypes.create_string_buffer(data)
        entropy_buffer = ctypes.create_string_buffer(entropy)
        source = _DataBlob(len(data), ctypes.cast(source_buffer, ctypes.POINTER(ctypes.c_ubyte)))
        binding = _DataBlob(len(entropy), ctypes.cast(entropy_buffer, ctypes.POINTER(ctypes.c_ubyte)))
        try:
            operation = self._crypt.CryptUnprotectData if decrypt else self._crypt.CryptProtectData
            # No UI, no description allocation, and specifically no machine-scope flag.
            success = operation(ctypes.byref(source), None, ctypes.byref(binding), None,
                                None, 0x1, ctypes.byref(output))
            limit = _MAX_PLAINTEXT if decrypt else _MAX_CIPHERTEXT
            if not success or not output.pbData or not 0 < output.cbData <= limit:
                raise OtpError("VAULT_PROTECTION_FAILED")
            return ctypes.string_at(output.pbData, output.cbData)
        except Exception:
            raise OtpError("VAULT_PROTECTION_FAILED") from None
        finally:
            ctypes.memset(source_buffer, 0, len(source_buffer))
            ctypes.memset(entropy_buffer, 0, len(entropy_buffer))
            if output.pbData:
                ctypes.memset(output.pbData, 0, output.cbData)
                self._kernel.LocalFree(output.pbData)


class _FileInformation(ctypes.Structure):
    _fields_ = [("attributes", wintypes.DWORD), ("creation", wintypes.FILETIME),
                ("access", wintypes.FILETIME), ("write", wintypes.FILETIME),
                ("volume", wintypes.DWORD), ("size_high", wintypes.DWORD),
                ("size_low", wintypes.DWORD), ("links", wintypes.DWORD),
                ("index_high", wintypes.DWORD), ("index_low", wintypes.DWORD)]


def _kernel_api():
    api = ctypes.WinDLL("kernel32.dll", use_last_error=True, winmode=0x800)
    api.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                               ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    api.CreateFileW.restype = wintypes.HANDLE
    api.GetFileInformationByHandle.argtypes = [wintypes.HANDLE, ctypes.POINTER(_FileInformation)]
    api.GetFileInformationByHandle.restype = wintypes.BOOL
    api.CloseHandle.argtypes = [wintypes.HANDLE]
    api.CloseHandle.restype = wintypes.BOOL
    return api


def _is_link(info) -> bool:
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, "st_file_attributes", 0) & _REPARSE_POINT)


def _reject_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError
        result[key] = value
    return result


def _json(data: bytes):
    return json.loads(data.decode("utf-8"), object_pairs_hook=_reject_duplicate_keys)


class Vault:
    """Create-only enrollment with bounded encrypted records and scope binding.

    Injecting a protector is for trusted tests/embedders. Production callers should
    omit it to require Windows DPAPI. Filesystem guards reject links and junctions;
    Windows ancestor handles deny rename/deletion throughout each operation.
    """

    def __init__(self, directory, protector: _Protector | None = None):
        self._protector = WindowsProtector() if protector is None else protector
        try:
            self.directory = Path(os.path.abspath(os.fspath(directory)))
            if os.name == "nt" and self.directory.anchor.startswith("\\\\"):
                raise OtpError("UNSAFE_VAULT_PATH")
            with self._directories(create=True):
                self._scan()
        except OtpError:
            raise
        except Exception:
            raise OtpError("VAULT_IO_ERROR") from None

    @contextmanager
    def _directories(self, *, create=False):
        """Validate and hold ancestors before descending to the next component."""
        with ExitStack() as stack:
            current = Path(self.directory.anchor)
            paths = [current]
            for component in self.directory.parts[1:]:
                current = current / component
                paths.append(current)
            for path in paths:
                if create:
                    try:
                        path.lstat()
                    except FileNotFoundError:
                        try:
                            path.mkdir(mode=0o700)
                        except FileExistsError:
                            pass
                stack.enter_context(self._directory_handle(path))
            yield

    @contextmanager
    def _directory_handle(self, path):
        if os.name == "nt":
            api = _kernel_api()
            # OPEN_REPARSE_POINT + BACKUP_SEMANTICS. No SHARE_DELETE, so a held
            # ancestor cannot be renamed/replaced while its descendants are used.
            handle = api.CreateFileW(str(path), 0, 0x1 | 0x2, None, 3, 0x00200000 | 0x02000000, None)
            if handle == ctypes.c_void_p(-1).value:
                raise OtpError("VAULT_IO_ERROR")
            try:
                info = _FileInformation()
                if not api.GetFileInformationByHandle(handle, ctypes.byref(info)):
                    raise OtpError("VAULT_IO_ERROR")
                if info.attributes & _REPARSE_POINT or not info.attributes & 0x10:
                    raise OtpError("UNSAFE_VAULT_PATH")
                yield
            finally:
                api.CloseHandle(handle)
        else:
            info = path.lstat()
            if _is_link(info) or not stat.S_ISDIR(info.st_mode):
                raise OtpError("UNSAFE_VAULT_PATH")
            descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0))
            try:
                yield
            finally:
                os.close(descriptor)

    def _scan(self):
        files = []
        with os.scandir(self.directory) as entries:
            for index, entry in enumerate(entries):
                if index >= 4_096:
                    raise OtpError("INVALID_VAULT_DATA")
                # Windows DirEntry.stat caches a zero st_nlink. A fresh lstat is
                # required to distinguish a normal file from a hard link.
                info = os.stat(entry.path, follow_symlinks=False)
                if _is_link(info) or (stat.S_ISREG(info.st_mode) and info.st_nlink != 1):
                    raise OtpError("UNSAFE_VAULT_PATH")
                match = _MANAGED_FILE.fullmatch(entry.name)
                if match:
                    if not stat.S_ISREG(info.st_mode):
                        raise OtpError("UNSAFE_VAULT_PATH")
                    files.append(match.group(1))
        return sorted(files)

    @staticmethod
    def _scope(scope):
        if not isinstance(scope, AuthScope):
            raise OtpError("INVALID_SCOPE")
        # Revalidate at this public boundary even for constructed dataclasses.
        checked = AuthScope(scope.provider, scope.account_ref, scope.origin)
        if checked != scope:
            raise OtpError("INVALID_SCOPE")
        return checked

    def enroll(self, scope: AuthScope, config: TotpConfig) -> None:
        scope = self._scope(scope)
        if not isinstance(config, TotpConfig):
            raise OtpError("INVALID_CONFIG")
        config = TotpConfig(config.secret, algorithm=config.algorithm, digits=config.digits, period=config.period)
        try:
            with self._directories():
                self._scan()
                destination = self.directory / (scope.key + ".json")
                self._require_absent(destination)
                self._publish(destination, self._encode_record(scope, config))
        except OtpError:
            raise
        except Exception:
            raise OtpError("VAULT_IO_ERROR") from None

    @staticmethod
    def _require_absent(path):
        try:
            info = path.lstat()
        except FileNotFoundError:
            return
        if _is_link(info) or (stat.S_ISREG(info.st_mode) and info.st_nlink != 1):
            raise OtpError("UNSAFE_VAULT_PATH")
        raise OtpError("ALREADY_ENROLLED")

    def _publish(self, destination, record, *, replace=False):
        temporary = self.directory / ("." + destination.stem + "." + uuid.uuid4().hex + ".tmp")
        descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600)
        owned = os.fstat(descriptor)
        try:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(record)
                stream.flush()
                os.fsync(stream.fileno())
            actual = temporary.lstat()
            if (_is_link(actual) or actual.st_nlink != 1
                    or (actual.st_dev, actual.st_ino) != (owned.st_dev, owned.st_ino)):
                raise OtpError("UNSAFE_VAULT_PATH")
            try:
                if replace:
                    # Lifecycle callers validate the old record under a per-scope
                    # process lock before reaching this atomic commit point.
                    os.replace(temporary, destination)
                elif os.name == "nt":
                    # Windows rename is atomic and fails if the target exists.
                    os.rename(temporary, destination)
                else:
                    # link provides atomic no-overwrite publication on POSIX.
                    os.link(temporary, destination, follow_symlinks=False)
            except OSError:
                if not replace:
                    self._require_absent(destination)
                raise
        finally:
            # Only our own temporary ciphertext can be cleaned up, never a record.
            try:
                actual = temporary.lstat()
                if (not _is_link(actual)
                        and (actual.st_dev, actual.st_ino) == (owned.st_dev, owned.st_ino)):
                    temporary.unlink()
            except FileNotFoundError:
                pass

    def list_scopes(self) -> list[AuthScope]:
        try:
            with self._directories():
                return [self._load(key)[0] for key in self._scan()]
        except OtpError:
            raise
        except Exception:
            raise OtpError("VAULT_IO_ERROR") from None

    def get_code(self, scope: AuthScope, origin: str, at=None) -> TotpCode:
        scope = self._scope(scope)
        if normalize_origin(origin) != scope.origin:
            raise OtpError("ORIGIN_MISMATCH")
        try:
            with self._directories():
                self._scan()
                stored_scope, config = self._load(scope.key)
                if stored_scope != scope:
                    raise OtpError("INVALID_VAULT_DATA")
                return generate(config, at=at)
        except OtpError:
            raise
        except Exception:
            raise OtpError("VAULT_IO_ERROR") from None

    def _read_record(self, key):
        path = self.directory / (key + ".json")
        if os.name == "nt":
            import msvcrt
            api = _kernel_api()
            handle = api.CreateFileW(str(path), 0x80000000, 0x1, None, 3, 0x00200000, None)
            if handle == ctypes.c_void_p(-1).value:
                code = ctypes.get_last_error()
                raise OtpError("NOT_CONFIGURED" if code in (2, 3) else "VAULT_IO_ERROR")
            try:
                info = _FileInformation()
                if not api.GetFileInformationByHandle(handle, ctypes.byref(info)):
                    raise OtpError("VAULT_IO_ERROR")
                if info.attributes & (_REPARSE_POINT | 0x10) or info.links != 1:
                    raise OtpError("UNSAFE_VAULT_PATH")
                if info.size_high or not 0 < info.size_low <= _MAX_RECORD:
                    raise OtpError("INVALID_VAULT_DATA")
                descriptor = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
                handle = None  # descriptor now owns the Windows handle.
            finally:
                if handle is not None:
                    api.CloseHandle(handle)
        else:
            try:
                descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
            except FileNotFoundError:
                raise OtpError("NOT_CONFIGURED") from None
        with os.fdopen(descriptor, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise OtpError("UNSAFE_VAULT_PATH")
            if not 0 < info.st_size <= _MAX_RECORD:
                raise OtpError("INVALID_VAULT_DATA")
            data = stream.read(_MAX_RECORD + 1)
            if len(data) > _MAX_RECORD:
                raise OtpError("INVALID_VAULT_DATA")
            return data

    def _transform(self, data, key, *, decrypt):
        try:
            operation = self._protector.unprotect if decrypt else self._protector.protect
            output = operation(data, _ENTROPY_PREFIX + key.encode("ascii"))
            limit = _MAX_PLAINTEXT if decrypt else _MAX_CIPHERTEXT
            if not isinstance(output, bytes) or not 0 < len(output) <= limit:
                raise ValueError
            return output
        except Exception:
            raise OtpError("VAULT_PROTECTION_FAILED") from None

    def _encode_record(self, scope, config):
        """Build a version-1 ciphertext envelope for trusted lifecycle callers."""
        scope = self._scope(scope)
        if not isinstance(config, TotpConfig):
            raise OtpError("INVALID_CONFIG")
        config = TotpConfig(config.secret, algorithm=config.algorithm,
                            digits=config.digits, period=config.period)
        plain = None
        try:
            plain = json.dumps({"scope": scope.as_dict(), "config": {
                "secret": config.secret, "algorithm": config.algorithm,
                "digits": config.digits, "period": config.period,
            }}, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode("utf-8")
            ciphertext = self._transform(plain, scope.key, decrypt=False)
            return json.dumps({"version": 1, "ciphertext": base64.b64encode(ciphertext).decode("ascii")},
                              separators=(",", ":")).encode("ascii")
        finally:
            config = None
            plain = None

    def _validated_record(self, scope):
        """Internal ciphertext snapshot; callers must pin directories first."""
        scope = self._scope(scope)
        raw = self._read_record(scope.key)
        stored_scope, config = self._decode_record(scope.key, raw)
        config = None
        if stored_scope != scope:
            raise OtpError("INVALID_VAULT_DATA")
        return raw

    def _replace_record(self, scope, record, *, expected_revision):
        """Compare then atomically install ciphertext while parents are pinned.

        The BindingStore owns the per-scope process lock across this operation.
        None means a create-only publication. A digest authorizes replacing that
        exact previously validated record, never silently replacing corrupt data.
        """
        scope = self._scope(scope)
        config = None
        try:
            with self._directories():
                self._scan()
                stored_scope, config = self._decode_record(scope.key, record)
                config = None
                if stored_scope != scope:
                    raise OtpError("INVALID_VAULT_DATA")
                destination = self.directory / (scope.key + ".json")
                if expected_revision is None:
                    self._require_absent(destination)
                else:
                    previous = self._validated_record(scope)
                    if hashlib.sha256(previous).hexdigest() != expected_revision:
                        raise OtpError("BINDING_CHANGED")
                self._publish(destination, record, replace=expected_revision is not None)
        except OtpError:
            raise
        except Exception:
            raise OtpError("VAULT_IO_ERROR") from None
        finally:
            config = None

    def _load(self, key):
        raw = self._read_record(key)
        return self._decode_record(key, raw)

    def _decode_record(self, key, raw):
        if not isinstance(raw, bytes) or not 0 < len(raw) <= _MAX_RECORD:
            raise OtpError("INVALID_VAULT_DATA")
        try:
            envelope = _json(raw)
            if (not isinstance(envelope, dict) or set(envelope) != {"version", "ciphertext"}
                    or type(envelope["version"]) is not int or envelope["version"] != 1
                    or not isinstance(envelope["ciphertext"], str)):
                raise ValueError
            encoded = envelope["ciphertext"]
            ciphertext = base64.b64decode(encoded, validate=True)
            if (not 0 < len(ciphertext) <= _MAX_CIPHERTEXT
                    or base64.b64encode(ciphertext).decode("ascii") != encoded):
                raise ValueError
        except Exception:
            raise OtpError("INVALID_VAULT_DATA") from None
        plain = self._transform(ciphertext, key, decrypt=True)
        try:
            payload = _json(plain)
            if not isinstance(payload, dict) or set(payload) != {"scope", "config"}:
                raise ValueError
            metadata, settings = payload["scope"], payload["config"]
            if (not isinstance(metadata, dict) or set(metadata) != {"provider", "account_ref", "origin"}
                    or not isinstance(settings, dict) or set(settings) != {"secret", "algorithm", "digits", "period"}):
                raise ValueError
            scope = AuthScope(**metadata)
            if scope.key != key or metadata != scope.as_dict():
                raise ValueError
            config = TotpConfig(**settings)
            return scope, config
        except Exception:
            raise OtpError("INVALID_VAULT_DATA") from None
