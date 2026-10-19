"""Offline bounded-download checks: synthetic browser and attachment boundaries."""

from collections import Counter
from dataclasses import replace
from datetime import datetime, timezone
import io
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import urllib.error

from test_edimension_integration import SyntheticSchool, SyntheticResponse
from unitflow.adapters.edimension.manifest import Manifest
from unitflow.adapters.edimension.models import ConnectionState, ConnectionStatus, SyncError
from unitflow.adapters.edimension.service import SyncClient
from unitflow.adapters.edimension.settings import Settings
from unitflow.adapters.edimension import downloader


ROOT = Path(__file__).resolve().parents[3]


class ObservedResponse(SyntheticResponse):
    def __init__(self, content, case, index):
        super().__init__(content)
        self.case, self.index, self.first_read = case, index, True
        self.was_closed = False
        with case.lock:
            case.active += 1
            case.peak = max(case.peak, case.active)

    def read(self, amount=-1):
        if self.first_read:
            self.first_read = False
            if self.case.read_hook:
                self.case.read_hook(self.index)
        return super().read(amount)

    def close(self):
        if not self.was_closed:
            self.was_closed = True
            with self.case.lock:
                self.case.active -= 1
            if self.case.close_hook:
                self.case.close_hook(self.index)
        super().close()


class BoundedDownloadTests(unittest.TestCase):
    def setUp(self):
        temporary_root = ROOT / ".local" / "concurrency-tests"
        temporary_root.mkdir(parents=True, exist_ok=True)
        temporary = tempfile.TemporaryDirectory(prefix="case-", dir=temporary_root)
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.assertTrue(self.root.is_relative_to(temporary_root.resolve()))
        self.settings = Settings(data_dir=self.root / "state", output_dir=self.root / "materials",
                                 download_concurrency=4, download_retries=0,
                                 delay_min_s=0, delay_max_s=0, interactive=False)
        self.owner = threading.get_ident()
        self.school = SyntheticSchool(self.settings.base_url)
        self.school.files = {f"file-{number}": {"name": f"Week1_notes_{number}.pdf",
                                               "content": f"Invented bytes {number}".encode()}
                             for number in range(8)}
        self.lock = threading.Lock()
        self.active = self.peak = 0
        self.requests = []
        self.cookie_paths = []
        self.recoveries = 0
        self.read_hook = self.close_hook = self.open_hook = self.recover_hook = None
        self.owner_operations = []

        original_record, original_save = Manifest.record, Manifest.save

        def record(manifest, *args, **kwargs):
            self.check_owner("manifest.record")
            return original_record(manifest, *args, **kwargs)

        def save(manifest):
            self.check_owner("manifest.save")
            return original_save(manifest)

        for change in (patch("unitflow.adapters.edimension.service.SessionManager", side_effect=self.session),
                       patch("unitflow.adapters.edimension.downloader._open_download", side_effect=self.open_download),
                       patch.object(Manifest, "record", record), patch.object(Manifest, "save", save)):
            change.start()
            self.addCleanup(change.stop)

    def check_owner(self, operation):
        self.assertEqual(threading.get_ident(), self.owner, operation)
        self.owner_operations.append(operation)

    def session(self, settings, cancel_event, on_progress):
        session = self.school.session(settings, cancel_event, on_progress)

        def cookies(url):
            self.check_owner("cookies")
            self.cookie_paths.append(url)
            return []

        def recover():
            self.check_owner("recover")
            self.recoveries += 1
            self.assertEqual(self.active, 0, "All in-flight work must finish before recovery")
            if self.recover_hook:
                return self.recover_hook()
            return ConnectionStatus(ConnectionState.VALID, "OK", "Synthetic recovery")

        session.context.cookies = cookies
        session.recover = recover
        return session

    def open_download(self, request, timeout):
        attachment_id = request.full_url.split("/")[-2]
        self.assertNotEqual(threading.get_ident(), self.owner, "Network work must run off the owner")
        with self.lock:
            self.requests.append((attachment_id, time.monotonic()))
            index = len(self.requests)
        if self.open_hook:
            self.open_hook(attachment_id)
        return ObservedResponse(self.school.files[attachment_id]["content"], self, index)

    def sync(self, settings=None):
        def notify(_progress):
            self.check_owner("notify")

        with SyncClient(settings or self.settings, on_progress=notify) as client:
            report = client.sync(("course-a",))
        self.assertFalse(list(self.root.rglob("*.part")))
        return report

    def test_four_and_five_workers_overlap_without_exceeding_the_bound(self):
        for workers in (4, 5):
            with self.subTest(workers=workers):
                self.requests, self.peak = [], 0
                barrier = threading.Barrier(workers, timeout=5)
                self.read_hook = lambda index: barrier.wait() if index <= workers else None

                report = self.sync(replace(self.settings, download_concurrency=workers))

                self.assertEqual(report.status, "SUCCEEDED", [(item.status, item.details) for item in report.items])
                self.assertEqual(self.peak, workers)
                self.assertEqual(len(report.items), 8)
                self.assertTrue(all(url.endswith("/download") for url in self.cookie_paths))
                self.assertIn("manifest.save", self.owner_operations)

    def test_user_cancel_stops_dispatch_and_does_not_clear_the_event(self):
        entered, release = threading.Event(), threading.Event()
        readers = 0

        def read(_index):
            nonlocal readers
            with self.lock:
                readers += 1
                if readers == 4:
                    entered.set()
            release.wait(5)

        self.read_hook = read
        with SyncClient(self.settings) as client:
            def cancel():
                entered.wait(5)
                client.cancel()
                release.set()

            cancellation = threading.Thread(target=cancel)
            cancellation.start()
            try:
                report = client.sync(("course-a",))
            finally:
                release.set()
                cancellation.join(6)
            self.assertTrue(client._cancel_event.is_set())
        self.assertTrue(entered.is_set(), (self.requests, report.summary, report.discovery_errors))
        self.assertEqual(report.status, "CANCELLED")
        self.assertLessEqual(len(self.requests), 4)
        self.assertFalse(list(self.root.rglob("*.part")))

    def test_authentication_pause_recovers_once_and_never_redownloads_success(self):
        first_closed = threading.Event()
        self.close_hook = lambda index: first_closed.set() if self.requests[index - 1][0] == "file-0" else None

        def require_recovery(attachment_id):
            if attachment_id == "file-1" and not self.recoveries:
                self.assertTrue(first_closed.wait(5))
                raise urllib.error.HTTPError(self.school.file_url(attachment_id), 401, "Synthetic expiry", {}, io.BytesIO())

        self.open_hook = require_recovery
        report = self.sync()

        self.assertEqual(report.status, "SUCCEEDED")
        self.assertEqual(report.summary, {"downloaded": 8})
        self.assertEqual(self.recoveries, 1)
        counts = Counter(attachment_id for attachment_id, _ in self.requests)
        self.assertEqual(counts["file-0"], 1)
        self.assertEqual(counts["file-1"], 2)
        self.assertEqual(len(report.items), len({item.item.attachment.attachment_id for item in report.items}))

    def test_noninteractive_login_failure_stops_without_dispatching_the_rest(self):
        def expired(_attachment_id):
            raise urllib.error.HTTPError(self.school.file_url("file-0"), 401, "Synthetic expiry", {}, io.BytesIO())

        def needs_login():
            raise SyncError(ConnectionStatus(ConnectionState.NEEDS_LOGIN, "SESSION_EXPIRED", "Synthetic login required"))

        self.open_hook, self.recover_hook = expired, needs_login
        report = self.sync()

        self.assertEqual(report.status, "FAILED")
        self.assertEqual(report.connection_status.state, ConnectionState.NEEDS_LOGIN)
        self.assertEqual(self.recoveries, 1)
        self.assertLessEqual(len(self.requests), 4)
        self.assertTrue(all(not session.settings.interactive for session in self.school.sessions))

    def test_retry_after_pauses_new_requests_globally(self):
        self.settings = replace(self.settings, download_concurrency=2)
        limited_at = []

        def limited(attachment_id):
            if attachment_id == "file-0" and not limited_at:
                limited_at.append(time.monotonic())
                raise urllib.error.HTTPError(self.school.file_url(attachment_id), 429, "Synthetic limit",
                                             {"Retry-After": "1"}, io.BytesIO())

        self.open_hook = limited
        report = self.sync()

        self.assertEqual(report.status, "PARTIAL")
        later = [at for attachment_id, at in self.requests if int(attachment_id.split("-")[-1]) >= 2]
        self.assertTrue(later, (self.requests, report.summary, report.discovery_errors))
        self.assertGreaterEqual(min(later) - limited_at[0], 0.9)

    def test_second_unauthorized_response_does_not_repeat_recovery(self):
        def expired(attachment_id):
            raise urllib.error.HTTPError(self.school.file_url(attachment_id), 401, "Synthetic expiry", {}, io.BytesIO())

        self.open_hook = expired
        report = self.sync()

        self.assertEqual(report.status, "FAILED")
        self.assertEqual(report.connection_status.state, ConnectionState.NEEDS_LOGIN)
        self.assertEqual(self.recoveries, 1)
        self.assertLessEqual(len(self.requests), 8)

    def test_valid_account_forbidden_attachment_is_failed_without_stopping_others(self):
        def forbidden(attachment_id):
            if attachment_id == "file-1":
                raise urllib.error.HTTPError(self.school.file_url(attachment_id), 403, "Synthetic denied", {}, io.BytesIO())

        self.open_hook = forbidden
        report = self.sync()

        self.assertEqual(report.status, "PARTIAL")
        self.assertEqual(report.summary, {"downloaded": 7, "failed": 1})
        self.assertEqual(self.recoveries, 1)
        failed = [item for item in report.items if item.status == "failed"]
        self.assertEqual(failed[0].details["error_code"], "attachment_access_denied")

    def test_user_can_cancel_a_long_global_cooldown(self):
        self.settings = replace(self.settings, download_concurrency=1)

        def limited(attachment_id):
            raise urllib.error.HTTPError(self.school.file_url(attachment_id), 429, "Synthetic limit",
                                         {"Retry-After": "120"}, io.BytesIO())

        def notify(progress):
            self.check_owner("notify")
            if progress.phase == "RETRY_WAIT":
                client.cancel()

        self.open_hook = limited
        with SyncClient(self.settings, on_progress=notify) as client:
            report = client.sync(("course-a",))
            self.assertTrue(client._cancel_event.is_set())

        self.assertEqual(report.status, "CANCELLED")
        self.assertEqual(len(self.requests), 1)
        self.assertFalse(list(self.root.rglob("*.part")))

    def test_global_cooldown_also_guards_a_workers_next_attempt(self):
        self.settings = replace(self.settings, download_concurrency=2, download_retries=1)
        limited_at = []

        def limited(attachment_id):
            if attachment_id == "file-0" and not limited_at:
                limited_at.append(time.monotonic())
                raise urllib.error.HTTPError(self.school.file_url(attachment_id), 429, "Synthetic limit",
                                             {"Retry-After": "1"}, io.BytesIO())

        self.open_hook = limited
        # Removing the per-file sleep must not bypass the shared request gate.
        with patch.object(downloader, "_wait", return_value=None):
            report = self.sync()

        attempts = [at for attachment_id, at in self.requests if attachment_id == "file-0"]
        self.assertEqual(report.status, "SUCCEEDED")
        self.assertEqual(len(attempts), 2)
        self.assertGreaterEqual(attempts[1] - limited_at[0], 0.9)

    def test_layout_migration_then_auth_recovery_keeps_local_edit_and_trusted_baseline(self):
        original = self.sync(replace(self.settings, include_type_directory=True))
        first = next(item for item in original.items if item.item.attachment.attachment_id == "file-0")
        old_path = first.item.destination
        original_hash = first.details["sha256"]
        old_path.write_bytes(b"Invented student notes on old layout")
        self.school.files["file-0"]["content"] = b"Invented remote revision after migration"

        def expired_once(attachment_id):
            if attachment_id == "file-0" and not self.recoveries:
                raise urllib.error.HTTPError(self.school.file_url(attachment_id), 401, "Synthetic expiry", {}, io.BytesIO())

        self.open_hook = expired_once
        migrated = self.sync(replace(self.settings, include_type_directory=False))

        self.assertEqual(migrated.status, "PARTIAL", migrated.discovery_errors)
        self.assertEqual(migrated.summary, {"unchanged": 7, "conflict": 1})
        self.assertEqual(self.recoveries, 1)
        self.assertFalse(any(error.get("code") == "MIGRATION_UNREGISTERED" for error in migrated.discovery_errors))
        entry = Manifest(self.settings.data_dir / "manifest.json").entry(self.school.file_url("file-0"))
        destination = Path(entry["local_path"])
        self.assertNotEqual(destination, old_path)
        self.assertEqual(destination.parent.name, "Week 01")
        self.assertEqual(destination.read_bytes(), b"Invented student notes on old layout")
        self.assertEqual(old_path.read_bytes(), b"Invented student notes on old layout")
        self.assertEqual(entry["sha256"], original_hash)
        self.assertEqual(Path(entry["conflict_path"]).read_bytes(), b"Invented remote revision after migration")


class RetryAfterTests(unittest.TestCase):
    def test_retry_after_accepts_seconds_and_aware_http_dates(self):
        moment = datetime(2026, 10, 19, 2, tzinfo=timezone.utc)
        with patch.object(downloader, "datetime") as clock:
            clock.now.return_value = moment
            self.assertEqual(downloader._retry_after("90"), 90)
            self.assertEqual(downloader._retry_after("Mon, 19 Oct 2026 02:01:30 GMT"), 90)
            self.assertEqual(downloader._retry_after("Mon, 19 Oct 2026 01:59:00 GMT"), 0)
        for invalid in ("-1", "nan", "invalid", "Mon, 19 Oct 2026 02:01:30", None):
            with self.subTest(invalid=invalid):
                self.assertIsNone(downloader._retry_after(invalid))


if __name__ == "__main__":
    unittest.main()
