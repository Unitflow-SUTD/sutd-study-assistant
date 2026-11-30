"""The reusable course-download entry point; no UI or HTTP-server dependency."""

from __future__ import annotations

import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Sequence

from . import downloader
from .api import UltraApi
from .batch import run_downloads
from .manifest import Manifest
from .models import ConnectionState as State, ItemResult, Progress, SyncError, SyncReport
from .planning import plan_downloads
from .session import DirectoryLock, SessionManager, failure
from .settings import Settings


class SyncClient:
    """Use within one worker and one ``with`` block; cancel() is thread-safe.

    A run owns one profile. Bounded file workers receive exported request data;
    authentication, manifest updates and progress remain on the owning worker.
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
            raise RuntimeError("Create a new SyncClient for each run.")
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
            raise RuntimeError("Call this inside with SyncClient(...) as client.")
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
            raise failure(State.UNKNOWN, "UNSAFE_PATH", "The destination is outside the material folder or uses an unsafe link. The operation has stopped.")
        if path.exists() and not path.is_file():
            raise failure(State.UNKNOWN, "INVALID_DESTINATION", "A folder already uses the attachment's destination name. Change it and try again.")
        return path

    def _load_manifest(self):
        if self._manifest is None:
            try:
                self._manifest = Manifest(self.settings.data_dir / "manifest.json")
            except ValueError:
                raise failure(State.UNKNOWN, "MANIFEST_UNREADABLE", "The download manifest could not be read. Sync stopped and the original file was kept.") from None
        return self._manifest

    def plan(self, course_ids: Sequence[str]):
        self._check()
        return self._plan_courses(_selected_ids(course_ids))

    def _plan_courses(self, selected_ids):
        if self._plan is not None and self._selection == selected_ids:
            return self._plan
        courses = {course.id: course for course in self.list_courses()}
        if any(cid not in courses for cid in selected_ids):
            raise failure(State.PERMISSION_DENIED, "COURSE_NOT_SELECTED", "A selected course is not in the current account's course list.")
        self._api.errors.clear()
        refs = self._api.discover([courses[cid] for cid in selected_ids])
        manifest = self._load_manifest()
        self._session.check_cancelled()
        self._plan, self._selection = plan_downloads(refs, manifest, self.settings), selected_ids
        self._notify(Progress("PLANNED", total=len(self._plan), message=f"Planned {len(self._plan)} attachment(s)."))
        return self._plan

    def _prepare_download(self, item, manifest):
        """Owner-only preparation; layout migration can run before baseline lookup."""
        self._session.check_cancelled()
        if item.previous_destination is not None:
            from .migration import relocate_planned_file
            relocate_planned_file(item, manifest, self.settings)
        self._checked_dest(item.destination)
        # Create ancestors on owner: Windows resolve can race concurrent mkdir.
        item.destination.parent.mkdir(parents=True, exist_ok=True)
        ref = item.attachment
        baseline = manifest.baseline(ref.url, str(item.destination))
        manifest.record(ref.url, course=ref.course_name, course_id=ref.course_id,
                        content_id=ref.content_id, attachment_id=ref.attachment_id,
                        week=item.week, type=item.item_type, filename=item.destination.name,
                        source_name=ref.name, title=ref.title, kind=ref.kind,
                        layout_version=2, classification_source=("manual" if baseline.get("classification_source") == "manual" else "auto"),
                        output_root=str(self.settings.output_dir), local_path=str(item.destination), status="pending")
        manifest.save()
        headers = downloader.build_headers(downloader.cookie_header(self._session.context, ref.url), self.settings.base_url)
        options = {"timeout_s": self.settings.request_timeout_s, "min_bytes": 0,
                   "retries": self.settings.download_retries + 1}
        return ref.url, item.destination, headers, options, baseline

    def sync(self, course_ids: Sequence[str], *, reconcile_courses: bool = False):
        """Reconcile saved selections on request against this run's verified course list."""
        self._check()
        results = []
        errors = []
        connection_status = None
        refreshed_courses = None
        removed_course_ids = ()
        try:
            if reconcile_courses:
                selected = _selected_ids(course_ids)
                refreshed_courses = self.list_courses()
                available = {course.id for course in refreshed_courses}
                removed_course_ids = tuple(cid for cid in selected if cid not in available)
                remaining = tuple(cid for cid in selected if cid in available)
                if not remaining:
                    raise failure(State.PERMISSION_DENIED, "NO_SELECTED_COURSES",
                                  "已选课程均不在当前学校课程列表中，本次未下载资料。请重新选择课程。")
                items = self._plan_courses(remaining)
            else:
                items = self.plan(course_ids)
            errors.extend(self.discovery_errors)
            manifest = self._load_manifest()
            def complete(item, ok, info):
                ref = item.attachment
                now = datetime.now(timezone.utc).isoformat(timespec="seconds")
                manifest.record(ref.url, **info, checked_at=now)
                if ok:
                    manifest.record(ref.url, error="", error_code="", http_status=None)
                if ok and info.get("status") in ("downloaded", "updated", "baseline-established"):
                    manifest.record(ref.url, saved_at=now, error="", conflict_path="")
                results.append(ItemResult(item, info["status"], dict(info)))
                manifest.save()
                saved_path = item.destination if ok and info["status"] in ("downloaded", "updated") else None
                self._notify(Progress("DOWNLOADING", len(results), len(items),
                                      f"{info['status']}：{item.destination.name}", saved_path))

            def recover():
                self._session.check_cancelled()
                self._notify(Progress("SESSION", len(results), len(items), "An attachment requires authentication. Checking the session for this batch."))
                return self._session.recover()

            with DirectoryLock(self.settings.output_dir):
                run_downloads(items, self.settings.download_concurrency, self._cancel_event,
                              lambda item: self._prepare_download(item, manifest), complete, recover,
                              lambda _remaining: self._notify(Progress("RETRY_WAIT", len(results), len(items),
                                                                       "The school is temporarily limiting requests. Waiting before continuing.")))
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
            errors.append({"stage": "STORAGE", "code": "FILE_IO_ERROR", "message": "The sync record could not be written. Downloaded files have been kept.", "fatal": True})
            status = "PARTIAL" if results else "FAILED"
        finally:
            if self._manifest is not None:
                try:
                    self._manifest.export_csv(self.settings.data_dir / "manifest.csv")
                except OSError:
                    errors.append({"stage": "EXPORT", "code": "EXPORT_FAILED", "message": "The CSV manifest could not be exported. If it is open in Excel, close it and try again.", "fatal": False})
        report = SyncReport(status, tuple(results), tuple(errors), connection_status,
                            refreshed_courses=refreshed_courses, removed_course_ids=removed_course_ids)
        if self._manifest is not None:
            self._manifest.add_run({"status": status, "summary": report.summary, "discovery_errors": errors})
            try:
                self._manifest.save()
            except OSError:
                self._notify(Progress("STORAGE", message="The results could not be written to the manifest. Existing files have been kept."))
        self._notify(Progress(status, len(results), len(self._plan) if self._plan is not None else None, "Sync finished."))
        return report


def _selected_ids(course_ids):
    if isinstance(course_ids, (str, bytes)) or not course_ids or any(not isinstance(cid, str) or not cid for cid in course_ids):
        raise ValueError("Provide an explicit list containing at least one course ID.")
    return tuple(sorted(set(course_ids)))
