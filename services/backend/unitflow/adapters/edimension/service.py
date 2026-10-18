"""The reusable course-download entry point; no UI or HTTP-server dependency."""

from __future__ import annotations

import os
import random
import re
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Sequence

from . import classify, downloader
from .api import UltraApi
from .manifest import Manifest
from .models import ConnectionState as State, DownloadItem, ItemResult, Progress, SyncError, SyncReport
from .session import DirectoryLock, SessionManager, failure
from .settings import Settings
from .util import safe_name, short_hash


class SyncClient:
    """Use within one worker and one ``with`` block; cancel() is thread-safe.

    A run owns one profile. Files download sequentially so authentication pauses
    the whole batch, rather than leaving other workers using stale cookies.
    """

    def __init__(self, settings: Settings | None = None, *, on_progress: Callable[[Progress], None] | None = None):
        self.settings = settings or Settings()
        self._cancel_event = threading.Event()
        self._notify = on_progress or (lambda _: None)
        self._session = SessionManager(self.settings, self._cancel_event, self._notify)
        self._api = UltraApi(self._session)
        self._courses = None
        self._plan = None
        self._selection = None
        self._manifest = None
        self._active = False
        self._used = False

    @property
    def discovery_errors(self):
        return tuple(dict(error) for error in self._api.errors)

    def __enter__(self):
        if self._used:
            raise RuntimeError("每次运行请创建新的 SyncClient。")
        self._session.__enter__()
        self._active = True
        self._used = True
        return self

    def __exit__(self, *args):
        try:
            return self._session.__exit__(*args)
        finally:
            self._active = False

    def _check(self):
        if not self._active:
            raise RuntimeError("请在 with SyncClient(...) as client 内调用。")
        self._session.check_owner()

    def cancel(self):
        self._cancel_event.set()

    def login(self):
        self._check()
        return self._session.ensure_authenticated()

    def list_courses(self):
        self._check()
        if self._courses is None:
            self._session.ensure_authenticated()
            self._courses = self._api.list_courses()
        return self._courses

    def _checked_dest(self, path):
        root = self.settings.output_dir
        path = Path(path)
        resolved = path.resolve()
        if not resolved.is_relative_to(root) or resolved == root or path.is_symlink():
            raise failure(State.UNKNOWN, "UNSAFE_PATH", "目标文件超出资料目录或经过不安全的链接，已停止。")
        if path.exists() and not path.is_file():
            raise failure(State.UNKNOWN, "INVALID_DESTINATION", "附件目标被同名目录占用，请调整后重试。")
        return path

    def _load_manifest(self):
        if self._manifest is None:
            try:
                self._manifest = Manifest(self.settings.data_dir / "manifest.json")
            except ValueError:
                raise failure(State.UNKNOWN, "MANIFEST_UNREADABLE", "下载清单无法读取，已停止并保留原文件。") from None
        return self._manifest

    def plan(self, course_ids: Sequence[str]):
        self._check()
        if isinstance(course_ids, (str, bytes)) or not course_ids or any(not isinstance(cid, str) or not cid for cid in course_ids):
            raise ValueError("请提供至少一个确切的课程 ID 列表。")
        selected_ids = tuple(sorted(set(course_ids)))
        if self._plan is not None and self._selection == selected_ids:
            return self._plan
        courses = {course.id: course for course in self.list_courses()}
        if any(cid not in courses for cid in selected_ids):
            raise failure(State.PERMISSION_DENIED, "COURSE_NOT_SELECTED", "所选课程不在当前账号的课程列表中。")
        self._api.errors.clear()
        refs = self._api.discover([courses[cid] for cid in selected_ids])
        manifest = self._load_manifest()
        cfg = self.settings.classification_config()
        cfg["_week_patterns"] = [re.compile(pattern, re.IGNORECASE) for pattern in cfg["week_patterns"]]
        reserved = {}
        for url, entry in manifest.data["entries"].items():
            if entry.get("output_root") == str(self.settings.output_dir) and entry.get("local_path"):
                previous = self._checked_dest(entry["local_path"])
                reserved[os.path.normcase(str(previous))] = url
        planned = []
        for ref in refs:
            self._session.check_cancelled()
            week = safe_name(classify.week_folder(ref.context, ref.title, ref.name, cfg), 60)
            kind = safe_name(classify.item_type(ref.context, ref.title, ref.name, cfg, ref.hint), 35)
            previous = manifest.entry(ref.url) or {}
            if previous.get("output_root") == str(self.settings.output_dir) and previous.get("local_path"):
                destination = self._checked_dest(previous["local_path"])
                # Preserve the student's last registered classification and path.
                week, kind = previous.get("week", week), previous.get("type", kind)
            else:
                course_name = re.sub(r"^\s*\d{4}\s+\w+\s+Term\s*[-–—]\s*", "", ref.course_name, flags=re.IGNORECASE)
                folder = f"{safe_name(course_name, 65)} [{short_hash(ref.course_id, 8)}]"
                filename = safe_name(ref.name, 100)
                destination = self.settings.output_dir / folder / week / kind / filename
                key = os.path.normcase(str(destination))
                if key in reserved and reserved[key] != ref.url:
                    name = Path(filename)
                    destination = destination.with_name(f"{name.stem}_{short_hash(ref.url, 12)}{name.suffix}")
                destination = self._checked_dest(destination)
            key = os.path.normcase(str(destination))
            if key in reserved and reserved[key] != ref.url:
                raise failure(State.UNKNOWN, "PATH_COLLISION", "不同附件的目标路径冲突，已停止以保护已有文件。")
            reserved[key] = ref.url
            planned.append(DownloadItem(ref, destination, week, kind))
        self._plan, self._selection = tuple(planned), selected_ids
        self._notify(Progress("PLANNED", total=len(planned), message=f"已规划 {len(planned)} 个附件。"))
        return self._plan

    def sync(self, course_ids: Sequence[str]):
        self._check()
        results = []
        errors = []
        connection_status = None
        try:
            items = self.plan(course_ids)
            errors.extend(self.discovery_errors)
            manifest = self._load_manifest()
            dl = {"timeout_s": self.settings.request_timeout_s, "min_bytes": 0,
                  "retries": self.settings.download_retries + 1, "_cancel_event": self._cancel_event}
            with DirectoryLock(self.settings.output_dir):
                for item in items:
                    self._session.check_cancelled()
                    self._checked_dest(item.destination)
                    ref = item.attachment
                    baseline = manifest.baseline(ref.url, str(item.destination))
                    manifest.record(ref.url, course=ref.course_name, course_id=ref.course_id,
                                    content_id=ref.content_id, attachment_id=ref.attachment_id,
                                    week=item.week, type=item.item_type, filename=item.destination.name,
                                    source_name=ref.name, title=ref.title, kind=ref.kind,
                                    output_root=str(self.settings.output_dir), local_path=str(item.destination), status="pending")
                    manifest.save()
                    # Build cookies for the exact API path, immediately before each file.
                    headers = downloader.build_headers(downloader.cookie_header(self._session.context, ref.url), self.settings.base_url)
                    ok, info = downloader.fetch(ref.url, item.destination, headers, dl, baseline)
                    if info.get("status") == "auth-required":
                        self._notify(Progress("SESSION", len(results), len(items), "附件需要验证，正在检查会话。"))
                        self._session.recover()
                        headers = downloader.build_headers(downloader.cookie_header(self._session.context, ref.url), self.settings.base_url)
                        ok, info = downloader.fetch(ref.url, item.destination, headers, dl, baseline)
                        if info.get("status") == "auth-required":
                            info = {**info, "status": "failed", "error_code": "attachment_access_denied",
                                    "error": "该附件仍不可访问，请检查学校权限后重试。"}
                    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
                    manifest.record(ref.url, **info, checked_at=now)
                    if ok:
                        manifest.record(ref.url, error="", error_code="", http_status=None)
                    if ok and info.get("status") in ("downloaded", "updated", "baseline-established"):
                        manifest.record(ref.url, saved_at=now, error="", conflict_path="")
                    results.append(ItemResult(item, info["status"], dict(info)))
                    manifest.save()
                    self._notify(Progress("DOWNLOADING", len(results), len(items),
                                          f"{info['status']}：{item.destination.name}"))
                    if info["status"] == "cancelled":
                        break
                    if self._cancel_event.wait(random.uniform(self.settings.delay_min_s, self.settings.delay_max_s)):
                        break
            fatal_errors = any(error.get("fatal", True) for error in errors)
            failures = any(result.status in ("failed", "unexpected-content", "auth-required") for result in results)
            conflicts = any(result.status == "conflict" for result in results)
            successful = any(result.status not in ("failed", "unexpected-content", "auth-required", "cancelled") for result in results)
            if self._cancel_event.is_set() or any(result.status == "cancelled" for result in results):
                status = "CANCELLED"
            elif fatal_errors or failures:
                status = "PARTIAL" if successful else "FAILED"
            else:
                status = "PARTIAL" if conflicts else "SUCCEEDED"
        except SyncError as exc:
            connection_status = exc.status
            errors.extend(error for error in self.discovery_errors if error not in errors)
            errors.append({"stage": "SYNC", "code": exc.status.code, "message": exc.status.message, "fatal": True})
            status = "CANCELLED" if exc.status.code == "CANCELLED" else ("PARTIAL" if results else "FAILED")
        except KeyboardInterrupt:
            self.cancel()
            status = "CANCELLED"
        except OSError:
            errors.append({"stage": "STORAGE", "code": "FILE_IO_ERROR", "message": "无法写入同步记录，已下载文件保留。", "fatal": True})
            status = "PARTIAL" if results else "FAILED"
        finally:
            if self._manifest is not None:
                try:
                    self._manifest.export_csv(self.settings.data_dir / "manifest.csv")
                except OSError:
                    errors.append({"stage": "EXPORT", "code": "EXPORT_FAILED", "message": "CSV 清单未能导出；如已在 Excel 打开，请关闭后重试。", "fatal": False})
        report = SyncReport(status, tuple(results), tuple(errors), connection_status)
        if self._manifest is not None:
            self._manifest.add_run({"status": status, "summary": report.summary, "discovery_errors": errors})
            try:
                self._manifest.save()
            except OSError:
                self._notify(Progress("STORAGE", message="本次结果未能写入清单，已有文件保留。"))
        self._notify(Progress(status, len(results), len(self._plan) if self._plan is not None else None, "本次同步结束。"))
        return report
