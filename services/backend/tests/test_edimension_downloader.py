"""Offline attachment checks with invented bytes and repository-local temp files."""

import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from unitflow.adapters.edimension import downloader


ROOT = Path(__file__).resolve().parents[3]


class FakeResponse(io.BytesIO):
    def __init__(self, content, *, status=200, headers=None):
        super().__init__(content)
        self.status = status
        self.headers = {"Content-Length": str(len(content)), "Content-Type": "application/pdf", **(headers or {})}


class AttachmentDownloadTests(unittest.TestCase):
    def setUp(self):
        local = ROOT / ".local" / "downloader-tests"
        local.mkdir(parents=True, exist_ok=True)
        temporary = tempfile.TemporaryDirectory(prefix="case-", dir=local)
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name).resolve()
        self.assertTrue(self.folder.is_relative_to(local.resolve()))
        self.dest = self.folder / "notes.pdf"
        self.url = "https://example.invalid/attachment"
        self.options = {"retries": 1, "timeout_s": 1}

    def download(self, content=b"remote course bytes", *, status=200, headers=None, baseline=None):
        with patch.object(downloader, "_open_download", return_value=FakeResponse(content, status=status, headers=headers)):
            return downloader.fetch(self.url, self.dest, {}, self.options, baseline)

    def make_conflict(self):
        self.dest.write_bytes(b"student local edits")
        ok, info = self.download()
        self.assertTrue(ok)
        self.assertEqual(info["status"], "conflict")
        self.assertNotRegex(info["reason"], r"[\u4e00-\u9fff]")
        return info

    def test_complete_response_is_downloaded(self):
        ok, info = self.download()

        self.assertTrue(ok)
        self.assertEqual(info["status"], "downloaded")
        self.assertEqual(self.dest.read_bytes(), b"remote course bytes")

    def test_unsolicited_partial_response_is_not_published(self):
        ok, info = self.download(b"part", status=206)

        self.assertFalse(ok)
        self.assertEqual(info["error_code"], "unexpected_partial_response")
        self.assertEqual(info["status"], "unexpected-content")
        self.assertIn("partial attachment", info["error"])
        self.assertNotRegex(info["error"], r"[\u4e00-\u9fff]")
        self.assertFalse(self.dest.exists())
        self.assertEqual(list(self.folder.glob("*.part")), [])

    def test_content_range_on_normal_response_preserves_local_file(self):
        self.dest.write_bytes(b"trusted previous download")
        baseline = {"sha256": downloader.file_hash(self.dest)}

        ok, info = self.download(b"part", headers={"Content-Range": "bytes 0-3/100"}, baseline=baseline)

        self.assertFalse(ok)
        self.assertEqual(info["error_code"], "unexpected_partial_response")
        self.assertEqual(self.dest.read_bytes(), b"trusted previous download")
        self.assertEqual(len(list(self.folder.iterdir())), 1)

    def test_repeated_conflict_reuses_verified_registered_remote_copy(self):
        first = self.make_conflict()

        ok, second = self.download(baseline=first)

        self.assertTrue(ok)
        self.assertEqual(second["status"], "conflict")
        self.assertEqual(second["conflict_path"], first["conflict_path"])
        self.assertEqual(len(list(self.folder.glob("notes.remote-*.pdf"))), 1)
        self.assertEqual(self.dest.read_bytes(), b"student local edits")

    def test_changed_remote_content_gets_a_separate_copy(self):
        first = self.make_conflict()

        ok, second = self.download(b"new remote version", baseline=first)

        self.assertTrue(ok)
        self.assertNotEqual(second["conflict_path"], first["conflict_path"])
        self.assertEqual(Path(first["conflict_path"]).read_bytes(), b"remote course bytes")
        self.assertEqual(Path(second["conflict_path"]).read_bytes(), b"new remote version")

    def test_edited_registered_remote_copy_is_preserved(self):
        first = self.make_conflict()
        edited = Path(first["conflict_path"])
        edited.write_bytes(b"student edits to remote copy")

        ok, second = self.download(baseline=first)

        self.assertTrue(ok)
        self.assertNotEqual(second["conflict_path"], str(edited))
        self.assertEqual(edited.read_bytes(), b"student edits to remote copy")
        self.assertEqual(Path(second["conflict_path"]).read_bytes(), b"remote course bytes")

    def test_registered_path_outside_destination_folder_is_not_reused(self):
        first = self.make_conflict()
        sibling = self.folder / "unrelated"
        sibling.mkdir()
        outside = sibling / Path(first["conflict_path"]).name
        outside.write_bytes(b"remote course bytes")
        first["conflict_path"] = str(outside)

        ok, second = self.download(baseline=first)

        self.assertTrue(ok)
        self.assertNotEqual(second["conflict_path"], str(outside))
        self.assertEqual(Path(second["conflict_path"]).parent, self.dest.parent)
        self.assertEqual(outside.read_bytes(), b"remote course bytes")

    def test_registered_user_file_is_not_treated_as_remote_sidecar(self):
        first = self.make_conflict()
        unrelated = self.folder / "student-work.pdf"
        unrelated.write_bytes(b"remote course bytes")
        first["conflict_path"] = str(unrelated)

        ok, second = self.download(baseline=first)

        self.assertTrue(ok)
        self.assertNotEqual(second["conflict_path"], str(unrelated))
        self.assertEqual(unrelated.read_bytes(), b"remote course bytes")

    def test_registered_symlink_is_not_reused(self):
        first = self.make_conflict()
        candidate = Path(first["conflict_path"])
        original_is_symlink = Path.is_symlink

        def pretend_candidate_is_link(path):
            return path == candidate or original_is_symlink(path)

        with patch.object(Path, "is_symlink", pretend_candidate_is_link):
            ok, second = self.download(baseline=first)

        self.assertTrue(ok)
        self.assertNotEqual(second["conflict_path"], str(candidate))
        self.assertEqual(candidate.read_bytes(), b"remote course bytes")


if __name__ == "__main__":
    unittest.main()
