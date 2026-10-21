"""Real sync components connected through synthetic session and HTTP boundaries."""

import hashlib
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
import urllib.error
from urllib.parse import urlsplit

from unitflow.adapters.edimension.jobs import ScanRunner, SyncJob
from unitflow.adapters.edimension.manifest import Manifest
from unitflow.adapters.edimension.models import ConnectionState, ConnectionStatus, SyncError
from unitflow.adapters.edimension.settings import Settings


ROOT = Path(__file__).resolve().parents[3]


def sha256(content):
    return hashlib.sha256(content).hexdigest()


class SyntheticResponse(io.BytesIO):
    def __init__(self, content):
        super().__init__(content)
        self.status = 200
        self.headers = {"Content-Type": "application/pdf", "Content-Length": str(len(content)),
                        "ETag": '"' + sha256(content) + '"'}


class SyntheticSchool:
    """Only the browser's JSON/cookie boundary and attachment HTTP boundary."""

    def __init__(self, base_url):
        self.base_url = base_url
        self.files = {"file-one": {"name": "Week1_notes.pdf", "content": b"invented first lecture v1"}}
        self.json_paths = []
        self.downloads = []
        self.fail_once = set()
        self.sessions = []

    def file_url(self, attachment_id):
        return (self.base_url + "/learn/api/public/v1/courses/course-a/contents/document-a/attachments/"
                + attachment_id + "/download")

    def session(self, settings, cancel_event, on_progress):
        owner = SyntheticSession(self, settings, cancel_event, on_progress)
        self.sessions.append(owner)
        return owner

    def json(self, url):
        parsed = urlsplit(url)
        if parsed.netloc != urlsplit(self.base_url).netloc:
            raise AssertionError("Unexpected synthetic JSON origin")
        self.json_paths.append(parsed.path)
        if parsed.path == "/learn/api/public/v1/users/me/courses":
            return {"results": [{"courseId": "course-a", "name": "Invented Alpha"},
                                {"courseId": "course-b", "name": "Invented Beta"}]}
        if "/courses/course-b" in parsed.path:
            raise AssertionError("The unselected course must never be scanned")
        if parsed.path == "/learn/api/public/v1/courses/course-a/contents":
            if parsed.query != "recursive=true":
                raise AssertionError("Unexpected synthetic contents query")
            return {"results": [
                {"id": "week-one", "title": "Week 1 Lecture Notes",
                 "contentHandler": {"id": "resource/x-bb-folder"}},
                {"id": "document-a", "parentId": "week-one", "title": "Week 1 materials",
                 "contentHandler": {"id": "resource/x-bb-document"}},
            ]}
        if parsed.path == "/learn/api/public/v1/courses/course-a/contents/document-a/attachments":
            return {"results": [{"id": key, "fileName": value["name"]} for key, value in self.files.items()]}
        if parsed.path == "/learn/api/v1/courses/course-a/contents/document-a":
            return {"body": {"displayText": "Invented lecture notes"}}
        raise AssertionError("Unexpected synthetic JSON route")

    def open_download(self, request, timeout):
        parsed = urlsplit(request.full_url)
        parts = parsed.path.split("/")
        attachment_id = parts[-2]
        if request.full_url != self.file_url(attachment_id) or attachment_id not in self.files:
            raise AssertionError("Unexpected synthetic attachment route")
        headers = {name.casefold(): value for name, value in request.header_items()}
        self.downloads.append({"id": attachment_id, "ifNoneMatch": headers.get("if-none-match")})
        if attachment_id in self.fail_once:
            self.fail_once.remove(attachment_id)
            raise urllib.error.URLError("Invented one-time network failure")
        content = self.files[attachment_id]["content"]
        etag = '"' + sha256(content) + '"'
        if headers.get("if-none-match") == etag:
            raise urllib.error.HTTPError(request.full_url, 304, "Not Modified", {}, io.BytesIO())
        return SyntheticResponse(content)


class SyntheticContext:
    def cookies(self, _url):
        return []


class SyntheticSession:
    def __init__(self, school, settings, cancel_event, on_progress):
        self.school = school
        self.settings = settings
        self.cancel_event = cancel_event
        self.on_progress = on_progress
        self.context = SyntheticContext()
        self.owner = None
        self.closed = False

    def __enter__(self):
        self.owner = threading.get_ident()
        return self

    def __exit__(self, *_):
        self.closed = True
        self.owner = None

    def check_cancelled(self):
        if self.cancel_event.is_set():
            raise SyncError(ConnectionStatus(ConnectionState.UNKNOWN, "CANCELLED", "Invented cancellation"))

    def check_owner(self):
        if self.closed or self.owner != threading.get_ident():
            raise RuntimeError("Synthetic session used outside its owner context")
        self.check_cancelled()

    def ensure_authenticated(self):
        self.check_owner()
        return ConnectionStatus(ConnectionState.VALID, "OK", "Synthetic session")

    def json(self, url):
        self.check_owner()
        return self.school.json(url)

    def recover(self):
        raise AssertionError("These offline cases must never request authentication recovery")


class OfflineSyncIntegrationTests(unittest.TestCase):
    def setUp(self):
        local = ROOT / ".local" / "integration-tests"
        local.mkdir(parents=True, exist_ok=True)
        temporary = tempfile.TemporaryDirectory(prefix="case-", dir=local)
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.assertTrue(self.root.is_relative_to(local.resolve()))
        # Disable same-run retries so the recovery case observes a partial run.
        self.settings = Settings(data_dir=self.root / "state", output_dir=self.root / "materials",
                                 download_retries=0, delay_min_s=0, delay_max_s=0)
        path = self.settings.data_dir / "saved-scan.json"
        SyncJob(("course-a",), self.settings.output_dir).save(path)
        self.runner = ScanRunner(self.settings, SyncJob.load(path))
        self.school = SyntheticSchool(self.settings.base_url)
        session_patch = patch("unitflow.adapters.edimension.service.SessionManager", side_effect=self.school.session)
        network_patch = patch("unitflow.adapters.edimension.downloader._open_download", side_effect=self.school.open_download)
        session_patch.start()
        network_patch.start()
        self.addCleanup(session_patch.stop)
        self.addCleanup(network_patch.stop)

    def scan(self):
        result = self.runner.run_once()
        self.assertTrue(all(session.closed for session in self.school.sessions))
        self.assertTrue(all(not session.settings.interactive for session in self.school.sessions))
        self.assertFalse(list(self.root.rglob("*.part")))
        return result

    def manifest(self):
        return Manifest(self.settings.data_dir / "manifest.json")

    def entries(self, result):
        return {entry.item.attachment.attachment_id: entry for entry in result.report.items}

    def test_only_selected_course_is_scanned_and_files_are_classified(self):
        result = self.scan()

        self.assertEqual(result.report.status, "SUCCEEDED")
        self.assertEqual(result.report.summary, {"downloaded": 1})
        item = result.report.items[0].item
        self.assertEqual(item.attachment.course_id, "course-a")
        self.assertEqual(item.week, "Week 01")
        self.assertEqual(item.item_type, "Notes")
        self.assertEqual(item.destination.parent.parts[-2:], ("Invented Alpha", "Week 01"))
        self.assertEqual(item.destination.read_bytes(), self.school.files["file-one"]["content"])
        self.assertFalse(any("/courses/course-b" in path for path in self.school.json_paths))
        self.assertEqual([request["id"] for request in self.school.downloads], ["file-one"])
        self.assertEqual(set(self.manifest().data["entries"]), {self.school.file_url("file-one")})

    def legacy_layout(self, item, content=None):
        previous = self.settings.output_dir / "Invented Alpha [legacy]" / "Week 01" / "Notes" / item.destination.name
        previous.parent.mkdir(parents=True)
        previous.write_bytes(content if content is not None else item.destination.read_bytes())
        item.destination.unlink()
        manifest = self.manifest()
        entry = manifest.entry(item.attachment.url)
        entry["local_path"] = str(previous)
        entry["layout_version"] = 1
        entry.pop("classification_source", None)
        manifest.save()
        return previous

    def test_old_layout_is_copied_to_reclassified_path_and_conditional_request_is_retained(self):
        first = self.scan()
        original = first.report.items[0].item
        previous = self.legacy_layout(original)
        second = self.scan()
        self.assertEqual(second.report.status, "SUCCEEDED")
        self.assertEqual(second.report.summary, {"unchanged": 1})
        self.assertEqual(second.report.items[0].item.destination, original.destination)
        self.assertEqual(original.destination.read_bytes(), previous.read_bytes())
        self.assertIsNotNone(self.school.downloads[-1]["ifNoneMatch"])
        entry = self.manifest().entry(original.attachment.url)
        self.assertEqual(entry["local_path"], str(original.destination))
        self.assertEqual(entry["layout_version"], 2)

    def test_old_layout_student_edits_remain_a_conflict_after_reclassification(self):
        first = self.scan()
        original = first.report.items[0].item
        previous = self.legacy_layout(original, b"invented student notes")
        self.school.files["file-one"]["content"] = b"invented remote revision"
        second = self.scan()
        self.assertEqual(second.report.status, "PARTIAL")
        self.assertEqual(second.report.summary, {"conflict": 1})
        self.assertEqual(original.destination.read_bytes(), b"invented student notes")
        self.assertEqual(previous.read_bytes(), b"invented student notes")
        entry = self.manifest().entry(original.attachment.url)
        self.assertEqual(entry["sha256"], sha256(b"invented first lecture v1"))
        self.assertEqual(Path(entry["conflict_path"]).read_bytes(), b"invented remote revision")

    def test_fresh_second_scan_discovers_new_attachment_and_old_file_is_unchanged(self):
        first = self.scan()
        original = first.report.items[0].item.destination
        self.school.files["file-two"] = {"name": "Week1_extra.pdf", "content": b"invented new attachment"}

        second = self.scan()

        self.assertEqual(second.report.status, "SUCCEEDED")
        self.assertEqual(second.report.summary, {"unchanged": 1, "downloaded": 1})
        self.assertEqual(original.read_bytes(), b"invented first lecture v1")
        self.assertEqual(self.entries(second)["file-two"].item.destination.read_bytes(), b"invented new attachment")
        self.assertEqual(len(self.school.sessions), 2)
        self.assertEqual(self.school.json_paths.count("/learn/api/public/v1/courses/course-a/contents"), 2)
        self.assertIsNotNone([request for request in self.school.downloads if request["id"] == "file-one"][-1]["ifNoneMatch"])
        self.assertEqual(len(self.manifest().data["entries"]), 2)

    def test_remote_update_retains_previous_content_and_updates_manifest(self):
        first = self.scan()
        destination = first.report.items[0].item.destination
        self.school.files["file-one"]["content"] = b"invented updated lecture v2"

        second = self.scan()

        self.assertEqual(second.report.summary, {"updated": 1})
        entry = self.manifest().entry(self.school.file_url("file-one"))
        self.assertEqual(Path(entry["previous_path"]).read_bytes(), b"invented first lecture v1")
        self.assertEqual(destination.read_bytes(), b"invented updated lecture v2")
        self.assertEqual(entry["sha256"], sha256(b"invented updated lecture v2"))

    def test_local_edits_are_preserved_and_repeated_remote_conflict_is_deduplicated(self):
        initial = self.scan()
        destination = initial.report.items[0].item.destination
        destination.write_bytes(b"invented student annotations")
        self.school.files["file-one"]["content"] = b"invented remote revision"

        conflict = self.scan()
        first_path = self.manifest().entry(self.school.file_url("file-one"))["conflict_path"]
        repeated = self.scan()
        entry = self.manifest().entry(self.school.file_url("file-one"))

        self.assertEqual(conflict.report.status, "PARTIAL")
        self.assertEqual(repeated.report.status, "PARTIAL")
        self.assertEqual(repeated.report.summary, {"conflict": 1})
        self.assertEqual(destination.read_bytes(), b"invented student annotations")
        self.assertEqual(entry["conflict_path"], first_path)
        self.assertEqual(Path(first_path).read_bytes(), b"invented remote revision")
        self.assertEqual(entry["sha256"], sha256(b"invented first lecture v1"))
        self.assertEqual(entry["remote_sha256"], sha256(b"invented remote revision"))
        self.assertEqual(len(list(destination.parent.glob(destination.stem + ".remote-*" + destination.suffix))), 1)

    def test_partial_network_failure_preserves_completed_file_and_next_scan_recovers(self):
        self.school.files["file-two"] = {"name": "Week1_extra.pdf", "content": b"invented recoverable attachment"}
        self.school.fail_once.add("file-two")

        partial = self.scan()
        items = self.entries(partial)
        self.assertEqual(partial.report.status, "PARTIAL")
        self.assertEqual(partial.report.summary, {"downloaded": 1, "failed": 1})
        self.assertEqual(items["file-one"].item.destination.read_bytes(), b"invented first lecture v1")
        self.assertFalse(items["file-two"].item.destination.exists())
        self.assertEqual(self.manifest().entry(self.school.file_url("file-two"))["status"], "failed")

        recovered = self.scan()

        self.assertEqual(recovered.report.status, "SUCCEEDED")
        self.assertEqual(recovered.report.summary, {"unchanged": 1, "downloaded": 1})
        self.assertEqual(self.entries(recovered)["file-two"].item.destination.read_bytes(), b"invented recoverable attachment")
        self.assertEqual(len(self.school.sessions), 2)
        records = [json.loads(line) for line in self.runner.log_path.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([record["status"] for record in records if record["event"] == "RUN_FINISHED"],
                         ["PARTIAL", "SUCCEEDED"])


if __name__ == "__main__":
    unittest.main()
