"""从本机 edimension-sync 的公开源码适配的安全附件下载器。

不读取原工具的数据；身份信息只来自调用方传入的请求头。
认证疑似、取消和失败以脱敏结构返回，由上层决定是否重新认证。

注意：Playwright 的同步 API 不是线程安全的，所以这里不把浏览器对象传进线程，
而是先把 cookie 抠出来，再用标准库 urllib 并发下载 —— 少一个依赖，也不碰线程问题。
"""

from __future__ import annotations

import hashlib
import http.client
import os
import random
import re
import shutil
import tempfile
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlsplit

from .util import human_size

CHUNK = 1 << 16

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)

PRIVATE_HEADERS = frozenset({"cookie", "authorization", "proxy-authorization", "referer"})

LOGIN_BODY_MARKERS = (
    b"auth-saml/saml/login",
    b"sso login",
    b"loginpage",
    b'name="password"',
    b"name='password'",
    b'name="passwd"',
    b"name='passwd'",
)
PASSWORD_INPUT_RE = re.compile(br"<input\b[^>]{0,4096}\b(?:name|type)\s*=\s*[\"']?(?:password|passwd)\b")


class DownloadFailure(Exception):
    """Only fixed error codes and safe messages cross the module boundary."""

    def __init__(self, error_code, message, *, status="failed", http_status=None, retryable=False):
        super().__init__(message)
        self.info = {"status": status, "error_code": error_code, "error": message}
        if http_status is not None:
            self.info["http_status"] = http_status
        self.retryable = retryable


def _cancelled(dl: dict) -> bool:
    event = dl.get("_cancel_event")
    return event is not None and event.is_set()


def _check_cancelled(dl: dict) -> None:
    if _cancelled(dl):
        raise DownloadFailure("cancelled", "Download cancelled", status="cancelled")


def _wait(delay: float, dl: dict) -> None:
    event = dl.get("_cancel_event")
    if event is None:
        time.sleep(delay)
    elif event.wait(delay):
        _check_cancelled(dl)


def _retry_after(value):
    """Read only a delay or HTTP date, never expose raw response headers."""
    if not isinstance(value, str):
        return None
    value = value.strip()
    try:
        if value.isascii() and value.isdigit():
            return float(int(value))
        moment = parsedate_to_datetime(value)
        if moment.tzinfo is not None:
            return max(0.0, (moment - datetime.now(timezone.utc)).total_seconds())
    except (ValueError, TypeError, OverflowError):
        pass
    return None


def _response_prefix(response, dest: Path, dl: dict) -> bytes:
    """Inspect a bounded prefix; callers still write these bytes to the file."""
    _check_cancelled(dl)
    prefix = response.read(CHUNK)
    _check_cancelled(dl)
    content_type = (response.headers.get("Content-Type") or "").lower()
    leading = prefix.lstrip().lower()
    is_html = ("text/html" in content_type or "application/xhtml+xml" in content_type
               or leading.startswith((b"<!doctype html", b"<html")))
    if is_html:
        body = prefix.lower()
        if any(marker in body for marker in LOGIN_BODY_MARKERS) or PASSWORD_INPUT_RE.search(body):
            raise DownloadFailure("login_page", "The school returned a login page", status="auth-required",
                                  http_status=getattr(response, "status", 200))
        if dest.suffix.lower() not in (".html", ".htm"):
            raise DownloadFailure("unexpected_html", "The attachment response is an unexpected HTML page",
                                  status="unexpected-content", http_status=getattr(response, "status", 200))
    return prefix


def _origin(url: str) -> tuple[str, str, int]:
    """以协议、域名和有效端口界定来源；拒绝文件协议及 URL 内嵌凭据。"""
    try:
        parsed = urlsplit(url)
        if (parsed.scheme not in ("http", "https") or not parsed.hostname
                or parsed.username is not None or parsed.password is not None):
            raise ValueError
        port = parsed.port
        port = port if port is not None else (443 if parsed.scheme == "https" else 80)
        if not 1 <= port <= 65535:
            raise ValueError
        return parsed.scheme, parsed.hostname.lower(), port
    except ValueError:
        raise DownloadFailure("invalid_download_url", "The attachment URL is not a valid HTTP/HTTPS address") from None


def _without_private_headers(headers: dict) -> dict:
    return {key: value for key, value in headers.items() if key.lower() not in PRIVATE_HEADERS}


class SafeDownloadRedirectHandler(urllib.request.HTTPRedirectHandler):
    """同来源延续会话；跨来源移除身份请求头，禁止 HTTPS 降级。"""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        try:
            source, target = _origin(req.full_url), _origin(newurl)
            if source[0] == "https" and target[0] == "http":
                raise DownloadFailure("insecure_redirect", "An attachment redirect from HTTPS to HTTP was rejected")
        except DownloadFailure:
            if fp is not None:
                fp.close()
            raise
        redirected = super().redirect_request(req, fp, code, msg, headers, newurl)
        if redirected is not None and source != target:
            redirected.headers = _without_private_headers(redirected.headers)
            redirected.unredirected_hdrs = _without_private_headers(redirected.unredirected_hdrs)
        return redirected


def _open_download(request, timeout):
    _origin(request.full_url)
    # 不修改进程的全局 opener；每个并发下载使用自己的处理器。
    opener = urllib.request.build_opener(SafeDownloadRedirectHandler())
    return opener.open(request, timeout=timeout)


def cookie_header(context, base_url: str) -> str:
    """从浏览器上下文里取出 cookie，拼成请求头。"""
    try:
        jar = context.cookies(base_url)
    except Exception:
        jar = []
    return "; ".join(f"{c['name']}={c['value']}" for c in jar if c.get("name"))


def build_headers(cookie_str: str, base_url: str) -> dict:
    return {
        "Cookie": cookie_str,
        "User-Agent": USER_AGENT,
        "Accept": "*/*",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": base_url.rstrip("/") + "/",
    }


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _sidecar(source: Path, dest: Path, label: str, digest: str) -> Path:
    """原子排他发布版本副本；绝不覆盖已有副本或用户文件。"""
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    staged = source
    # Windows 上先移动原件可消除“检查哈希后再覆盖”之间的写入竞态。
    copied = label == "previous" and os.name != "nt"
    if copied:
        descriptor, name = tempfile.mkstemp(prefix=f".{dest.name}.", suffix=".part", dir=dest.parent)
        staged = Path(name)
        try:
            with os.fdopen(descriptor, "wb") as target:
                with source.open("rb") as original:
                    shutil.copyfileobj(original, target, CHUNK)
                target.flush()
                os.fsync(target.fileno())
            if file_hash(staged) != digest:
                raise RuntimeError("The original file changed while keeping the previous version. The update has stopped")
        except Exception:
            staged.unlink(missing_ok=True)
            raise
    try:
        for number in range(1000):
            suffix = f"-{number}" if number else ""
            candidate = dest.with_name(f"{dest.stem}.{label}-{stamp}-{digest[:12]}{suffix}{dest.suffix}")
            try:
                if os.name == "nt":
                    staged.rename(candidate)
                else:
                    os.link(staged, candidate)
                return candidate
            except FileExistsError:
                continue
        raise RuntimeError("Too many version-copy filename conflicts. The original file was kept")
    finally:
        if copied:
            staged.unlink(missing_ok=True)


def _remote_sidecar(source: Path, dest: Path, digest: str, baseline: dict) -> Path:
    """Reuse only a registered, unchanged remote copy beside this attachment."""
    registered = baseline.get("conflict_path")
    if baseline.get("remote_sha256") == digest and isinstance(registered, str) and registered:
        candidate = Path(registered)
        expected_name = (
            re.escape(dest.stem) + r"\.remote-\d{8}-\d{6}-"
            + re.escape(digest[:12]) + r"(?:-\d+)?" + re.escape(dest.suffix)
        )
        try:
            if (re.fullmatch(expected_name, candidate.name)
                    and candidate.parent.resolve() == dest.parent.resolve()
                    and not candidate.is_symlink() and candidate.is_file()
                    and file_hash(candidate) == digest):
                return candidate
        except (OSError, ValueError, RuntimeError):
            # Missing, inaccessible or changed copies never justify discarding bytes.
            pass
    return _sidecar(source, dest, "remote", digest)


def fetch_once(url: str, dest: Path, headers: dict, dl: dict, baseline: dict | None = None) -> dict:
    """条件 GET 或临时下载/hash 比较；未知基线和本地改动均保留原文件。"""
    timeout = float(dl.get("timeout_s", 90))
    min_bytes = int(dl.get("min_bytes", 0))
    baseline = baseline or {}
    _check_cancelled(dl)
    dest.parent.mkdir(parents=True, exist_ok=True)
    existed = dest.exists()
    initial_hash = file_hash(dest) if existed else None
    trusted = bool(initial_hash and baseline.get("sha256") == initial_hash)
    request_headers = dict(headers)
    source_url = next((value for name, value in headers.items() if name.lower() == "referer"), None)
    if source_url and _origin(url) != _origin(source_url):
        # 内容树也可能直接提供外部文件链接；第一跳同样不能携带学校会话。
        request_headers = _without_private_headers(request_headers)
    if trusted and baseline.get("etag"):
        request_headers["If-None-Match"] = baseline["etag"]
    elif trusted and baseline.get("last_modified"):
        request_headers["If-Modified-Since"] = baseline["last_modified"]
    request = urllib.request.Request(url, headers=request_headers)
    try:
        response = _open_download(request, timeout=timeout)
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            code = exc.code
            exc.close()
            raise DownloadFailure("http_unauthorized" if code == 401 else "http_forbidden",
                                  "The school requires authentication or access permissions to be checked again", status="auth-required",
                                  http_status=code) from None
        if exc.code != 304:
            raise
        exc.close()
        _check_cancelled(dl)
        if not trusted or not dest.exists() or file_hash(dest) != initial_hash:
            raise RuntimeError("The local file changed before the 304 response. The original file was kept; try again")
        return {"status": "unchanged", "sha256": initial_hash,
                "size_bytes": dest.stat().st_size, "size": human_size(dest.stat().st_size),
                "etag": baseline.get("etag", ""), "last_modified": baseline.get("last_modified", "")}

    part = None
    try:
        with response:
            if getattr(response, "status", 200) == 206 or response.headers.get("Content-Range") is not None:
                raise DownloadFailure("unexpected_partial_response", "The server returned a partial attachment without a range request. Saving stopped",
                                      status="unexpected-content", http_status=getattr(response, "status", 200))
            prefix = _response_prefix(response, dest, dl)
            descriptor, part_name = tempfile.mkstemp(prefix=f".{dest.name}.", suffix=".part", dir=dest.parent)
            part = Path(part_name)
            written, digest = 0, hashlib.sha256()
            with os.fdopen(descriptor, "wb") as handle:
                _check_cancelled(dl)
                handle.write(prefix)
                digest.update(prefix)
                written += len(prefix)
                while True:
                    _check_cancelled(dl)
                    chunk = response.read(CHUNK)
                    _check_cancelled(dl)
                    if not chunk:
                        break
                    handle.write(chunk)
                    digest.update(chunk)
                    written += len(chunk)
                handle.flush()
                os.fsync(handle.fileno())
            if written < min_bytes:
                raise DownloadFailure("file_too_small", "The attachment is smaller than the configured minimum file size")
            expected = response.headers.get("Content-Length")
            if expected and written != int(expected):
                raise DownloadFailure("incomplete_download", "The attachment response was not downloaded completely", retryable=True)
            remote_hash = digest.hexdigest()
            info = {"sha256": remote_hash, "size_bytes": written, "size": human_size(written),
                    "etag": response.headers.get("ETag", ""),
                    "last_modified": response.headers.get("Last-Modified", "")}

        _check_cancelled(dl)
        current_hash = file_hash(dest) if dest.exists() else None
        if current_hash == remote_hash:
            return {**info, "status": "unchanged" if trusted else "baseline-established"}
        if current_hash is not None and (not trusted or current_hash != initial_hash):
            conflict = _remote_sidecar(part, dest, remote_hash, baseline)
            return {"status": "conflict", "conflict_path": str(conflict),
                    "local_sha256": current_hash, "remote_sha256": remote_hash,
                    "remote_size_bytes": written, "remote_etag": info["etag"],
                    "remote_last_modified": info["last_modified"],
                    "reason": "The local file has edits" if baseline.get("sha256") else "The existing file has no trusted baseline"}
        if current_hash is not None:
            _check_cancelled(dl)
            try:
                previous = _sidecar(dest, dest, "previous", current_hash)
            except OSError:
                conflict = _remote_sidecar(part, dest, remote_hash, baseline)
                return {"status": "conflict", "conflict_path": str(conflict),
                        "remote_sha256": remote_hash, "reason": "The original file is in use and was kept"}
            if os.name == "nt":
                # 原文件内容已经保存在 previous；新同名文件绝不会被替换。
                def restore_previous():
                    try:
                        previous.rename(dest)
                    except FileExistsError:
                        pass  # 用户已写入新的同名文件：两个版本都保留。

                try:
                    snapshot_hash = file_hash(previous)
                except Exception:
                    restore_previous()
                    raise
                if snapshot_hash != current_hash:
                    restore_previous()
                    conflict = _remote_sidecar(part, dest, remote_hash, baseline)
                    return {"status": "conflict", "conflict_path": str(conflict),
                            "previous_path": str(previous) if previous.exists() else "",
                            "remote_sha256": remote_hash, "reason": "The local file changed during the update and was kept"}
                try:
                    part.rename(dest)
                except OSError:
                    restore_previous()
                    conflict = _remote_sidecar(part, dest, remote_hash, baseline)
                    return {"status": "conflict", "conflict_path": str(conflict),
                            "previous_path": str(previous) if previous.exists() else "",
                            "remote_sha256": remote_hash, "reason": "The new version could not be saved. The original and remote copy were kept"}
            else:
                if file_hash(dest) != current_hash:
                    conflict = _remote_sidecar(part, dest, remote_hash, baseline)
                    return {"status": "conflict", "conflict_path": str(conflict),
                            "remote_sha256": remote_hash, "reason": "The local file changed before replacement"}
                part.replace(dest)
            return {**info, "status": "updated", "previous_path": str(previous)}
        # Windows rename 不覆盖已有目标：检查后用户新建同名文件也安全。
        _check_cancelled(dl)
        try:
            if os.name == "nt":
                part.rename(dest)
            else:
                os.link(part, dest)
        except FileExistsError:
            conflict = _remote_sidecar(part, dest, remote_hash, baseline)
            return {"status": "conflict", "conflict_path": str(conflict),
                    "remote_sha256": remote_hash, "reason": "A local file with the same name appeared during the download"}
        return {**info, "status": "downloaded"}
    finally:
        if part is not None:
            part.unlink(missing_ok=True)


def fetch(url: str, dest: Path, headers: dict, dl: dict, baseline: dict | None = None) -> tuple[bool, dict]:
    """Download with bounded retries; authentication and cancellation never retry.

    ``dl['_cancel_event']`` may be a threading.Event and is never copied into
    returned metadata. No exception text, source URL or request headers escape.
    """
    retries = max(1, int(dl.get("retries", 3)))
    last_info = {"status": "failed", "error_code": "download_failed", "error": "Attachment download failed"}
    gate = dl.get("_request_gate")

    for attempt in range(1, retries + 1):
        retry_delay = None
        try:
            _check_cancelled(dl)
            if gate is not None and not gate.before_attempt():
                _check_cancelled(dl)
                raise DownloadFailure("batch_auth_paused", "The session is being checked for this batch", status="auth-required")
            return True, fetch_once(url, dest, headers, dl, baseline)
        except DownloadFailure as exc:
            last_info, retryable = exc.info, exc.retryable
        except urllib.error.HTTPError as exc:
            code = exc.code
            if code == 429 and gate is not None:
                retry_delay = min(2 ** attempt, 8) + random.random()
                after = _retry_after((exc.headers or {}).get("Retry-After"))
                gate.defer(after if after is not None else retry_delay)
            exc.close()
            last_info = {"status": "failed", "error_code": "http_error",
                         "http_status": code, "error": "The attachment server returned an error response"}
            retryable = code in (408, 429) or 500 <= code < 600
        except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException):
            last_info = {"status": "failed", "error_code": "network_error", "error": "The attachment request encountered a network error"}
            retryable = True
        except OSError:
            last_info = {"status": "failed", "error_code": "file_io_error", "error": "The attachment file could not be read or written"}
            retryable = False
        except (ValueError, TypeError, OverflowError):
            last_info = {"status": "failed", "error_code": "invalid_response", "error": "The attachment response or download parameters are invalid"}
            retryable = False
        except Exception:
            last_info = {"status": "failed", "error_code": "download_failed", "error": "Attachment download failed"}
            retryable = False
        if gate is not None and last_info.get("status") == "auth-required":
            gate.pause_auth()
        if not retryable or attempt == retries:
            return False, last_info
        try:
            _wait(retry_delay if retry_delay is not None else min(2 ** attempt, 8) + random.random(), dl)
        except DownloadFailure as exc:
            return False, exc.info
    return False, last_info


def fetch_all(jobs, headers: dict, dl: dict, on_done) -> list:
    """并发下载。jobs 是 [(url, dest, meta)]，on_done(url, dest, ok, info, meta)。"""
    concurrency = max(1, int(dl.get("concurrency", 4)))
    delay_lo = float(dl.get("delay_min_s", 0.4))
    delay_hi = float(dl.get("delay_max_s", 1.2))

    results = []
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures = {}
        for url, dest, meta in jobs:
            # 错开请求，别给学校服务器添压力
            try:
                _check_cancelled(dl)
                _wait(random.uniform(delay_lo, delay_hi) / concurrency, dl)
                _check_cancelled(dl)
            except DownloadFailure as exc:
                results.append((url, dest, False, exc.info))
                on_done(url, dest, False, exc.info, meta)
                continue
            futures[pool.submit(fetch, url, dest, headers, dl, meta.get("_baseline"))] = (url, dest, meta)

        for future in as_completed(futures):
            url, dest, meta = futures[future]
            try:
                ok, info = future.result()
            except Exception:
                ok, info = False, {"status": "failed", "error_code": "download_failed", "error": "Attachment download failed"}
            results.append((url, dest, ok, info))
            on_done(url, dest, ok, info, meta)
    return results


def summarize(results: list) -> str:
    complete = sum(1 for _, _, good, info in results if good and info.get("status") != "conflict")
    conflicts = sum(1 for _, _, good, info in results if good and info.get("status") == "conflict")
    bad = sum(1 for _, _, good, _ in results if not good)
    return f"Checked/downloaded: {complete}; conflicts: {conflicts}; failed: {bad}"
