"""Offline saved-job and scan-runner checks; all courses and responses are invented."""

import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from unitflow.adapters.edimension.jobs import ScanRunner, SyncJob
from unitflow.adapters.edimension.models import (
    Attachment, ConnectionState, ConnectionStatus, DownloadItem, ItemResult, SyncError, SyncReport,
)
from unitflow.adapters.edimension.settings import Settings


ROOT = Path(__file__).resolve().parents[3]
TEMP = ROOT / ".local" / "jobs-tests"


def successful_file(name="private-material.pdf"):
    attachment = Attachment("private-course-id", "private course", "content", "file",
                            "https://example.invalid/private?token=secret", name)
    item = DownloadItem(attachment, Path(name), "Week 01", "Notes")
    return SyncReport("SUCCEEDED", (ItemResult(item, "downloaded", {"cookie": "secret"}),))


class FakeClient:
    reports = []
    instances = []
    entered = []
    stopped = None
    before_sync = None
    enter_error = None

    def __init__(self, settings, *, on_progress=None):
        self.settings = settings
        self.closed = False
        self.cancelled = False
        self.selection = None
        self.__class__.instances.append(self)

    def __enter__(self):
        if self.enter_error:
            raise self.enter_error
        self.__class__.entered.append(self)
        return self

    def __exit__(self, *_):
        self.closed = True

    def cancel(self):
        self.cancelled = True

    def sync(self, course_ids):
        self.selection = course_ids
        if self.before_sync:
            self.before_sync(self)
        return self.__class__.reports.pop(0)


class TwoRounds:
    """A deterministic stop event: first wait permits a second round, next stops."""

    def __init__(self):
        self.waits = []

    def is_set(self):
        return len(self.waits) >= 2

    def wait(self, seconds):
        if not all(client.closed for client in FakeClient.instances):
            raise AssertionError("A browser was retained during the scan interval")
        self.waits.append(seconds)
        return self.is_set()


class JobTests(unittest.TestCase):
    def setUp(self):
        TEMP.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=TEMP)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path = self.root / "state" / "saved-scan.json"

    def test_configuration_round_trip_preserves_explicit_scope(self):
        original = SyncJob(("invented-a", "invented-b"), self.root / "materials", 60)
        original.save(self.path)
        self.assertEqual(SyncJob.load(self.path), original)
        self.assertEqual(set(json.loads(self.path.read_text(encoding="utf-8"))),
                         {"version", "courseIds", "outputDir", "intervalMinutes", "downloadConcurrency", "includeTypeDirectory"})

    def test_version_one_loads_with_four_downloads_and_original_layout(self):
        self.path.parent.mkdir()
        self.path.write_text(json.dumps({"version": 1, "courseIds": ["a"],
            "outputDir": str(self.root / "materials"), "intervalMinutes": 60}), encoding="utf-8")
        job = SyncJob.load(self.path)
        self.assertEqual(job.download_concurrency, 4)
        self.assertFalse(job.include_type_directory)

    def test_new_options_round_trip_and_reject_invalid_values(self):
        job = SyncJob(("a",), self.root / "materials", download_concurrency=5, include_type_directory=True)
        job.save(self.path)
        self.assertEqual(SyncJob.load(self.path), job)
        for concurrency in (0, 6, True, "4", 2.5):
            with self.subTest(concurrency=concurrency), self.assertRaises(ValueError):
                SyncJob(("a",), self.root / "materials", download_concurrency=concurrency)
        with self.assertRaises(ValueError):
            SyncJob(("a",), self.root / "materials", include_type_directory="false")

    def test_invalid_scope_or_interval_is_rejected(self):
        for course_ids in ((), ("",), ("   ",), ("a", "a"), ["a"], "a", ("a\nb",), (1,)):
            with self.subTest(course_ids=course_ids), self.assertRaises(ValueError):
                SyncJob(course_ids, self.root / "materials")
        for interval in (True, 0, -1, 1.5, "60", 1441):
            with self.subTest(interval=interval), self.assertRaises(ValueError):
                SyncJob(("a",), self.root / "materials", interval)

    def test_corrupt_or_expanded_configuration_fails_without_a_client(self):
        self.path.parent.mkdir()
        valid = {"version": 1, "courseIds": ["a"], "outputDir": str(self.root / "materials"),
                 "intervalMinutes": 60}
        payloads = ["{", "[]", json.dumps({**valid, "courseIds": []}),
                    json.dumps({**valid, "allCourses": True}),
                    json.dumps({**valid, "version": True}),
                    json.dumps({**valid, "outputDir": "relative-materials"}),
                    json.dumps(valid)[:-1] + ', "courseIds": ["other"]}']
        with patch("unitflow.adapters.edimension.jobs.SyncClient") as client:
            for payload in payloads:
                with self.subTest(payload=payload):
                    self.path.write_text(payload, encoding="utf-8")
                    with self.assertRaises(ValueError):
                        SyncJob.load(self.path)
            client.assert_not_called()

    def test_failed_atomic_save_preserves_previous_configuration(self):
        original = SyncJob(("a",), self.root / "materials")
        original.save(self.path)
        with patch("unitflow.adapters.edimension.jobs.os.replace", side_effect=OSError("private path")):
            with self.assertRaises(OSError):
                SyncJob(("b",), self.root / "other").save(self.path)
        self.assertEqual(SyncJob.load(self.path), original)
        self.assertFalse(list(self.path.parent.glob("*.tmp")))


class RunnerTests(unittest.TestCase):
    def setUp(self):
        TEMP.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=TEMP)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.settings = Settings(data_dir=self.root / "state", output_dir=self.root / "unused")
        self.job = SyncJob(("private-course-id",), self.root / "materials")
        self.runner = ScanRunner(self.settings, self.job)
        FakeClient.instances, FakeClient.entered, FakeClient.reports = [], [], []
        FakeClient.before_sync, FakeClient.enter_error = None, None
        self.patch = patch("unitflow.adapters.edimension.jobs.SyncClient", FakeClient)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def records(self):
        path = self.settings.data_dir / "scan-runs.jsonl"
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]

    def test_saved_download_options_reach_client(self):
        job = SyncJob(("a",), self.root / "materials", download_concurrency=5, include_type_directory=True)
        FakeClient.reports = [SyncReport("SUCCEEDED", ())]
        ScanRunner(self.settings, job).run_once()
        self.assertEqual(FakeClient.instances[0].settings.download_concurrency, 5)
        self.assertTrue(FakeClient.instances[0].settings.include_type_directory)

    def test_two_rounds_use_fresh_clients_and_see_new_material(self):
        FakeClient.reports = [SyncReport("SUCCEEDED", ()), successful_file("new-file.pdf")]
        stop = TwoRounds()
        results = list(self.runner.watch(stop))
        self.assertEqual([result.report.summary for result in results], [{}, {"downloaded": 1}])
        self.assertEqual(len(FakeClient.instances), 2)
        self.assertTrue(all(client.closed for client in FakeClient.instances))
        self.assertTrue(all(not client.settings.interactive for client in FakeClient.instances))
        self.assertTrue(all(client.settings.output_dir == self.job.output_dir for client in FakeClient.instances))
        self.assertTrue(all(client.selection == self.job.course_ids for client in FakeClient.instances))
        self.assertEqual(stop.waits, [3600, 3600])

    def test_needs_authentication_at_client_entry_is_recorded_and_stops(self):
        FakeClient.enter_error = SyncError(ConnectionStatus(ConnectionState.NEEDS_LOGIN, "SESSION_EXPIRED",
                                                           "secret exception with token=private"))
        results = list(self.runner.watch(threading.Event()))
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].report.status, "FAILED")
        self.assertEqual(results[0].report.connection_status.state, ConnectionState.NEEDS_LOGIN)
        self.assertIn("School login is required", results[0].report.connection_status.message)
        self.assertNotRegex(results[0].report.connection_status.message, r"[\u4e00-\u9fff]")
        self.assertEqual(self.records()[-1]["connectionState"], "NEEDS_LOGIN")
        self.assertEqual(len(FakeClient.instances), 1)

    def test_partial_run_stops_without_waiting_or_repeating(self):
        FakeClient.reports = [SyncReport("PARTIAL", ())]
        stop = TwoRounds()
        self.assertEqual(len(list(self.runner.watch(stop))), 1)
        self.assertEqual(stop.waits, [])

    def test_already_cancelled_watch_does_not_create_client_or_log(self):
        stop = threading.Event()
        stop.set()
        self.assertEqual(list(self.runner.watch(stop)), [])
        self.assertEqual(FakeClient.instances, [])
        self.assertFalse((self.settings.data_dir / "scan-runs.jsonl").exists())

    def test_stop_during_scan_cancels_active_client_and_finishes_once(self):
        stop = threading.Event()
        FakeClient.reports = [SyncReport("CANCELLED", ())]

        def wait_for_cancel(client):
            stop.set()
            deadline = threading.Event()
            for _ in range(50):
                if client.cancelled:
                    return
                deadline.wait(0.01)
            self.fail("The active scan did not receive cancellation")

        FakeClient.before_sync = staticmethod(wait_for_cancel)
        results = list(self.runner.watch(stop))
        self.assertEqual(results[0].report.status, "CANCELLED")
        self.assertEqual(results[0].record["code"], "CANCELLED")
        self.assertEqual(len(FakeClient.instances), 1)
        self.assertTrue(FakeClient.instances[0].closed)

    def test_start_record_is_durable_before_the_first_school_operation(self):
        FakeClient.reports = [SyncReport("SUCCEEDED", ())]

        def check_started(_client):
            records = self.records()
            self.assertEqual(len(records), 1)
            self.assertEqual(records[0]["event"], "RUN_STARTED")
            self.assertEqual(records[0]["status"], "RUNNING")

        FakeClient.before_sync = staticmethod(check_started)
        result = self.runner.run_once(interactive=True)
        self.assertEqual(result.report.status, "SUCCEEDED")
        self.assertTrue(FakeClient.instances[0].settings.interactive)
        self.assertEqual(len(self.records()), 2)

    def test_log_contains_counts_and_fixed_codes_without_sensitive_fields(self):
        FakeClient.reports = [successful_file()]
        result = self.runner.run_once()
        raw = (self.settings.data_dir / "scan-runs.jsonl").read_text(encoding="utf-8")
        for secret in ("private-course-id", "private course", "private-material.pdf", "example.invalid", "secret", "token", "cookie"):
            self.assertNotIn(secret, raw)
            self.assertNotIn(secret, json.dumps(result.record))
        self.assertEqual(result.record["summary"], {"downloaded": 1})
        self.assertEqual(result.record["courseCount"], 1)
        self.assertEqual(result.record["code"], "OK")

    def test_start_log_failure_prevents_any_school_operation(self):
        with patch.object(self.runner, "_append_record", side_effect=OSError("secret disk path")):
            result = self.runner.run_once()
        self.assertEqual(result.report.status, "FAILED")
        self.assertEqual(result.record["code"], "LOCAL_LOG_FAILED")
        self.assertEqual(result.record["localLogStatus"], "FAILED")
        self.assertEqual(FakeClient.instances, [])

    def test_unrecognised_error_code_and_exception_text_are_never_logged(self):
        FakeClient.enter_error = SyncError(ConnectionStatus(ConnectionState.UNKNOWN, "token=private",
                                                           "cookie=secret https://example.invalid/private"))
        result = self.runner.run_once()
        raw = (self.settings.data_dir / "scan-runs.jsonl").read_text(encoding="utf-8")
        self.assertEqual(result.record["code"], "SCAN_FAILED")
        for secret in ("token=private", "cookie=secret", "example.invalid"):
            self.assertNotIn(secret, raw)
            self.assertNotIn(secret, result.report.connection_status.message)

    def test_constructor_failure_is_finished_once_without_requests(self):
        failure = SyncError(ConnectionStatus(ConnectionState.NETWORK_ERROR, "REQUEST_FAILED", "private exception"))
        with patch("unitflow.adapters.edimension.jobs.SyncClient", side_effect=failure):
            result = self.runner.run_once()
        self.assertEqual(result.report.connection_status.state, ConnectionState.NETWORK_ERROR)
        self.assertEqual([row["event"] for row in self.records()], ["RUN_STARTED", "RUN_FINISHED"])
        self.assertEqual(FakeClient.instances, [])

    def test_finish_log_failure_keeps_completed_items_without_retesting(self):
        FakeClient.reports = [successful_file()]
        append = self.runner._append_record

        def fail_finish(record):
            if record["event"] == "RUN_FINISHED":
                raise OSError("private path")
            append(record)

        with patch.object(self.runner, "_append_record", side_effect=fail_finish):
            results = list(self.runner.watch(threading.Event()))
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].report.status, "FAILED")
        self.assertEqual(results[0].report.summary, {"downloaded": 1})
        self.assertEqual(results[0].record["localLogStatus"], "FAILED")
        self.assertEqual(len(FakeClient.instances), 1)
        self.assertEqual(len(self.records()), 1)

    def test_separate_runner_lock_blocks_overlapping_run(self):
        from unitflow.adapters.edimension.session import DirectoryLock
        with DirectoryLock(self.settings.data_dir / "scan-runner"):
            with self.assertRaises(SyncError) as raised:
                self.runner.run_once()
        self.assertEqual(raised.exception.status.code, "BUSY")
        self.assertEqual(FakeClient.instances, [])


if __name__ == "__main__":
    unittest.main()
