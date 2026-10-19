"""Saved, explicit course scopes and a foreground scan runner.

Each scan owns a fresh SyncClient. This module never installs a scheduled task,
starts a detached process, or navigates authentication on a periodic scan.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import tempfile
import threading
from typing import Callable, Iterator
from uuid import uuid4

from .models import ConnectionState, ConnectionStatus, Progress, SyncError, SyncReport
from .service import SyncClient
from .session import DirectoryLock
from .settings import Settings


_CODES = frozenset({
    "OK", "ACCESS_DENIED", "ATTACHMENTS_UNSUPPORTED", "BROWSER_CLOSED", "BROWSER_UNAVAILABLE",
    "BUSY", "CANCELLED", "COURSE_NOT_SELECTED", "EXPORT_FAILED", "FILE_IO_ERROR", "INVALID_DATA",
    "INVALID_DESTINATION", "INVALID_JSON", "INVALID_USER", "LOGIN_CLOSED", "LOGIN_PAGE",
    "LOGIN_REDIRECT", "LOGIN_TIMEOUT", "MANIFEST_UNREADABLE", "PATH_COLLISION", "REQUEST_FAILED",
    "SESSION_EXPIRED", "SOURCE_RESPONSE", "SOURCE_SCHEMA", "SOURCE_UNAVAILABLE", "UNEXPECTED_CONTENT",
    "UNEXPECTED_ORIGIN", "UNSAFE_PAGINATION", "UNSAFE_PATH", "SCAN_FAILED", "LOCAL_LOG_FAILED",
    "MIGRATION_CONFLICT", "MIGRATION_FAILED",
    "MIGRATION_SOURCE_CHANGED", "MIGRATION_SOURCE_MISSING", "MIGRATION_UNREGISTERED",
    "ATTACHMENT_IDENTITY_CONFLICT", "COURSE_IDENTITY_CONFLICT", "COURSE_FOLDER_COLLISION",
})
_ITEM_STATES = frozenset({"downloaded", "updated", "unchanged", "baseline-established", "conflict",
                          "skipped", "failed", "cancelled", "auth-required", "unexpected-content"})
_RUN_STATES = frozenset({"SUCCEEDED", "PARTIAL", "FAILED", "CANCELLED", "WAITING_AUTH", "INTERRUPTED"})


def _unique_object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("The sync configuration contains duplicate fields.")
        value[key] = item
    return value


@dataclass(frozen=True)
class SyncJob:
    course_ids: tuple[str, ...]
    output_dir: Path
    interval_minutes: int = 60
    download_concurrency: int = 4
    include_type_directory: bool = False

    def __post_init__(self):
        if (not isinstance(self.course_ids, tuple) or not self.course_ids
                or any(not isinstance(cid, str) or not cid.strip() or cid != cid.strip()
                       or len(cid) > 512 or any(ord(char) < 32 for char in cid) for cid in self.course_ids)
                or len(set(self.course_ids)) != len(self.course_ids)):
            raise ValueError("Select at least one course. Course IDs must be nonblank and unique.")
        if (type(self.interval_minutes) is not int or not 1 <= self.interval_minutes <= 1440):
            raise ValueError("The scan interval must be an integer from 1 to 1440 minutes.")
        if type(self.download_concurrency) is not int or not 1 <= self.download_concurrency <= 5:
            raise ValueError("Download concurrency must be an integer from 1 to 5.")
        if not isinstance(self.include_type_directory, bool):
            raise ValueError("The type subfolder setting must be a boolean.")
        if not isinstance(self.output_dir, (str, Path)) or not str(self.output_dir).strip():
            raise ValueError("Provide a course material folder.")
        object.__setattr__(self, "output_dir", Path(self.output_dir).expanduser().resolve())

    def save(self, path: Path) -> None:
        """Atomically save only public options to the caller's private config path."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
        temporary = Path(name)
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                json.dump({"version": 2, "courseIds": self.course_ids, "outputDir": str(self.output_dir),
                           "intervalMinutes": self.interval_minutes, "downloadConcurrency": self.download_concurrency,
                           "includeTypeDirectory": self.include_type_directory}, handle, ensure_ascii=False, allow_nan=False, indent=2)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)

    @classmethod
    def load(cls, path: Path) -> SyncJob:
        try:
            raw = json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=_unique_object)
            old_keys = {"version", "courseIds", "outputDir", "intervalMinutes"}
            if (not isinstance(raw, dict) or type(raw.get("version")) is not int
                    or raw["version"] not in {1, 2}
                    or set(raw) != (old_keys if raw["version"] == 1 else old_keys | {"downloadConcurrency", "includeTypeDirectory"})
                    or not isinstance(raw["courseIds"], list) or not isinstance(raw["outputDir"], str)
                    or not Path(raw["outputDir"]).is_absolute()):
                raise ValueError
            return cls(tuple(raw["courseIds"]), raw["outputDir"], raw["intervalMinutes"],
                       raw.get("downloadConcurrency", 4), raw.get("includeTypeDirectory", False))
        except (ValueError, TypeError, UnicodeError):
            raise ValueError("The sync configuration could not be read. Select your courses and material folder again.") from None


@dataclass(frozen=True)
class ScanResult:
    report: SyncReport
    record: dict


def _utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _failure_report(state: ConnectionState, code: str, message: str) -> SyncReport:
    status = ConnectionStatus(state, code if code in _CODES else "SCAN_FAILED", message)
    return SyncReport("CANCELLED" if code == "CANCELLED" else "FAILED", (),
                      ({"stage": "SCAN", "code": status.code, "message": message, "fatal": True},), status)


class ScanRunner:
    """Run saved scope once or periodically while the caller remains open.

    A separate runner lock spans a watch's wait intervals. SessionManager keeps
    its own profile lock, so these two locks never compete for the same file.
    """

    def __init__(self, settings: Settings, job: SyncJob, on_progress: Callable[[Progress], None] | None = None):
        if not isinstance(job, SyncJob):
            raise ValueError("Save your selected courses before syncing.")
        self.settings = replace(settings, output_dir=job.output_dir, download_concurrency=job.download_concurrency,
                                include_type_directory=job.include_type_directory)
        self.job = job
        self.on_progress = on_progress
        self.log_path = self.settings.data_dir / "scan-runs.jsonl"

    def run_once(self, *, interactive: bool = False) -> ScanResult:
        if not isinstance(interactive, bool):
            raise ValueError("interactive must be a boolean.")
        with DirectoryLock(self.settings.data_dir / "scan-runner"):
            return self._run_once(interactive=interactive)

    def watch(self, stop_event: threading.Event) -> Iterator[ScanResult]:
        if stop_event.is_set():
            return
        with DirectoryLock(self.settings.data_dir / "scan-runner"):
            while not stop_event.is_set():
                result = self._run_once(interactive=False, stop_event=stop_event)
                yield result
                if result.report.status != "SUCCEEDED" or stop_event.is_set():
                    break
                # Wait after the completed scan, without retaining its browser.
                # A delayed wake performs one scan; missed intervals are not replayed.
                if stop_event.wait(self.job.interval_minutes * 60):
                    break

    def _append_record(self, record: dict) -> None:
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(record, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
        with self.log_path.open("a+b") as handle:
            handle.seek(0, os.SEEK_END)
            if handle.tell():
                handle.seek(-1, os.SEEK_END)
                if handle.read(1) != b"\n":
                    handle.write(b"\n")
            handle.write(line + b"\n")
            handle.flush()
            os.fsync(handle.fileno())

    def _record(self, run_id: str, started_at: str, report: SyncReport) -> dict:
        status = report.connection_status
        code = status.code if status else {"SUCCEEDED": "OK", "CANCELLED": "CANCELLED"}.get(report.status, "SCAN_FAILED")
        if status is None and report.status not in {"SUCCEEDED", "CANCELLED"}:
            for error in report.discovery_errors:
                if error.get("fatal", True):
                    code = error.get("code")
                    break
        return {
            "event": "RUN_FINISHED", "runId": run_id, "startedAt": started_at, "completedAt": _utc_now(),
            "status": report.status if report.status in _RUN_STATES else "FAILED",
            "summary": {key: value for key, value in report.summary.items()
                        if key in _ITEM_STATES and type(value) is int and value >= 0},
            "courseCount": len(self.job.course_ids), "code": code if code in _CODES else "SCAN_FAILED",
            "connectionState": status.state.value if status else (
                "VALID" if report.status == "SUCCEEDED" else "UNKNOWN"),
            "localLogStatus": "WRITTEN",
        }

    @staticmethod
    def _cancel_when_requested(client, stop_event, finished):
        while not finished.wait(0.05):
            if stop_event.is_set():
                client.cancel()
                return

    def _scan(self, interactive: bool, stop_event) -> SyncReport:
        finished = threading.Event()
        cancellation = None
        try:
            if stop_event is not None and stop_event.is_set():
                return _failure_report(ConnectionState.UNKNOWN, "CANCELLED", "Scan cancelled. Completed files have been kept.")
            with SyncClient(replace(self.settings, interactive=interactive), on_progress=self.on_progress) as client:
                try:
                    if stop_event is not None:
                        cancellation = threading.Thread(target=self._cancel_when_requested,
                                                        args=(client, stop_event, finished), daemon=True)
                        cancellation.start()
                    return client.sync(self.job.course_ids)
                except KeyboardInterrupt:
                    client.cancel()
                    raise
                finally:
                    finished.set()
                    if cancellation is not None:
                        cancellation.join()
        except SyncError as error:
            messages = {
                ConnectionState.NEEDS_LOGIN: "School login is required. Complete authentication yourself, then sync again.",
                ConnectionState.NETWORK_ERROR: "The network or school service is temporarily unavailable. Try syncing again later.",
                ConnectionState.PERMISSION_DENIED: "The school denied access. Check your permissions for the selected courses.",
            }
            return _failure_report(error.status.state, error.status.code,
                                   messages.get(error.status.state, "The scan could not finish. Check the error code for details."))
        except KeyboardInterrupt:
            return _failure_report(ConnectionState.UNKNOWN, "CANCELLED", "Scan cancelled. Completed files have been kept.")
        except Exception:
            return _failure_report(ConnectionState.UNKNOWN, "SCAN_FAILED", "The scan encountered an unexpected error. Completed files have been kept.")

    def _log_failure(self, report: SyncReport, record: dict) -> ScanResult:
        error = {"stage": "SCAN_LOG", "code": "LOCAL_LOG_FAILED", "fatal": True,
                 "message": "The scan record could not be saved, so automatic scanning stopped. Check the disk and folder permissions."}
        failed = replace(report, status="FAILED", discovery_errors=report.discovery_errors + (error,))
        return ScanResult(failed, {**record, "event": "RUN_FINISHED", "completedAt": _utc_now(),
                                   "status": "FAILED", "code": "LOCAL_LOG_FAILED", "localLogStatus": "FAILED"})

    def _run_once(self, *, interactive: bool, stop_event=None) -> ScanResult:
        run_id, started_at = uuid4().hex, _utc_now()
        started = {"event": "RUN_STARTED", "runId": run_id, "startedAt": started_at, "completedAt": None,
                   "status": "RUNNING", "summary": {}, "courseCount": len(self.job.course_ids),
                   "code": "STARTED", "connectionState": None, "localLogStatus": "WRITTEN"}
        try:
            self._append_record(started)
        except OSError:
            return self._log_failure(SyncReport("FAILED", ()), started)
        report = self._scan(interactive, stop_event)
        record = self._record(run_id, started_at, report)
        try:
            self._append_record(record)
        except OSError:
            # Completed work is retained. A logging failure must never repeat
            # school requests or allow a watch to start its next iteration.
            return self._log_failure(report, record)
        return ScanResult(report, record)
