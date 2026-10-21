"""Synthetic file migrations only; no school, browser or real private state."""

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from unitflow.adapters.edimension.jobs import SyncJob
from unitflow.adapters.edimension import migration
from unitflow.adapters.edimension.batch import run_downloads
from unitflow.adapters.edimension.manifest import Manifest
from unitflow.adapters.edimension.migration import import_legacy, relocate_planned_file
from unitflow.adapters.edimension.models import Attachment, DownloadItem, SyncError
from unitflow.adapters.edimension.session import DirectoryLock
from unitflow.adapters.edimension.settings import Settings


class MigrationTests(unittest.TestCase):
    def setUp(self):
        temporary_root = Path(__file__).resolve().parents[3] / ".local" / "tests"
        temporary_root.mkdir(parents=True, exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(dir=temporary_root)
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.settings = Settings(output_dir=self.root / "new-courses", data_dir=self.root / "new-private")
        self.ref = Attachment("course", "ML", "content", "attachment", "https://school.invalid/file", "slides.pdf")
        self.manifest = Manifest(self.settings.data_dir / "manifest.json")

    def relocation(self, *, old_content=b"local edit", new_content=None):
        old = self.settings.output_dir / "ML [old-id]" / "Week 01" / "Slides" / "slides.pdf"
        new = self.settings.output_dir / "ML" / "Week 01" / "slides.pdf"
        old.parent.mkdir(parents=True)
        old.write_bytes(old_content)
        if new_content is not None:
            new.parent.mkdir(parents=True)
            new.write_bytes(new_content)
        self.manifest.record(self.ref.url, local_path=str(old), output_root=str(self.settings.output_dir),
                             sha256=hashlib.sha256(b"original school file").hexdigest(), week="Week 99", type="Others")
        self.manifest.save()
        return DownloadItem(self.ref, new, "Week 01", "Slides", previous_destination=old)

    def legacy(self):
        private = self.root / "old-private"
        output = self.root / "old-courses"
        SyncJob(("course",), output).save(private / "sync-job.json")
        path = output / "ML" / "Week 01" / "Slides" / "slides.pdf"
        path.parent.mkdir(parents=True)
        path.write_bytes(b"student-edited synthetic file")
        (output / "unregistered.txt").write_bytes(b"must stay at source")
        manifest = Manifest(private / "manifest.json")
        manifest.record(self.ref.url, course="ML", course_id="course", content_id="content", attachment_id="attachment",
                        local_path=str(path), output_root=str(output),
                        sha256=hashlib.sha256(b"original school file").hexdigest(), week="Week 01", type="Slides")
        manifest.save()
        (private / "storage_state.json").write_bytes(b"opaque synthetic snapshot, deliberately not JSON")
        profile = private / "browser-profile" / "Default"
        profile.mkdir(parents=True)
        (profile / "opaque-profile.bin").write_bytes(b"synthetic browser bytes")
        return private, output, manifest

    def test_relocation_copies_old_three_layers_to_two_and_preserves_edit_baseline(self):
        item = self.relocation()
        baseline = self.manifest.entry(self.ref.url)["sha256"]
        relocate_planned_file(item, self.manifest, self.settings)
        self.assertEqual(item.destination.read_bytes(), b"local edit")
        self.assertEqual(item.previous_destination.read_bytes(), b"local edit")
        entry = Manifest(self.manifest.path).entry(self.ref.url)
        self.assertEqual(entry["sha256"], baseline)
        self.assertEqual(entry["local_path"], str(item.destination))
        self.assertEqual((entry["week"], entry["type"]), ("Week 01", "Slides"))
        self.assertEqual((entry["layout_version"], entry["classification_source"]), (2, "auto"))

    def test_existing_equal_target_is_registered_without_overwriting(self):
        item = self.relocation(new_content=b"local edit")
        relocate_planned_file(item, self.manifest, self.settings)
        self.assertEqual(item.destination.read_bytes(), b"local edit")
        self.assertTrue(item.previous_destination.exists())

    def test_repeated_preparation_is_idempotent_after_manifest_points_to_new_path(self):
        item = self.relocation()
        relocate_planned_file(item, self.manifest, self.settings)
        before = deepcopy(self.manifest.data)
        relocate_planned_file(item, self.manifest, self.settings)
        self.assertEqual(self.manifest.data, before)
        self.assertEqual(item.destination.read_bytes(), b"local edit")
        self.assertTrue(item.previous_destination.exists())

    def test_repeated_preparation_keeps_new_target_edits_and_does_not_recopied_old_backup(self):
        item = self.relocation()
        relocate_planned_file(item, self.manifest, self.settings)
        item.destination.write_bytes(b"new target edit")
        baseline = self.manifest.entry(self.ref.url)["sha256"]
        relocate_planned_file(item, self.manifest, self.settings)
        self.assertEqual(item.destination.read_bytes(), b"new target edit")
        self.assertEqual(self.manifest.entry(self.ref.url)["sha256"], baseline)

    def test_old_layout_then_authentication_retry_prepares_same_item_successfully(self):
        item = self.relocation()
        prepared, completed, recovered = [], [], []

        def prepare(value):
            relocate_planned_file(value, self.manifest, self.settings)
            prepared.append(value)
            return self.ref.url, value.destination, {}, {"retries": 1}, {}

        with patch("unitflow.adapters.edimension.batch.downloader.fetch", side_effect=(
                (False, {"status": "auth-required", "error_code": "http_unauthorized", "http_status": 401}),
                (True, {"status": "unchanged"}))):
            run_downloads((item,), 1, threading.Event(), prepare,
                          lambda value, ok, info: completed.append((value, ok, info)),
                          lambda: recovered.append(True))
        self.assertEqual(len(prepared), 2)
        self.assertEqual(recovered, [True])
        self.assertEqual(completed[0][2]["status"], "unchanged")

    def test_registered_new_destination_still_rejects_mismatched_attachment_identity(self):
        item = self.relocation()
        relocate_planned_file(item, self.manifest, self.settings)
        self.manifest.record(self.ref.url, attachment_id="different-source")
        with self.assertRaises(SyncError) as caught:
            relocate_planned_file(item, self.manifest, self.settings)
        self.assertEqual(caught.exception.status.code, "MIGRATION_UNREGISTERED")

    def test_existing_different_target_stops_and_preserves_both_files_and_record(self):
        item = self.relocation(new_content=b"other student's work")
        before = deepcopy(self.manifest.data)
        with self.assertRaises(SyncError) as caught:
            relocate_planned_file(item, self.manifest, self.settings)
        self.assertEqual(caught.exception.status.code, "MIGRATION_CONFLICT")
        self.assertEqual(item.destination.read_bytes(), b"other student's work")
        self.assertEqual(item.previous_destination.read_bytes(), b"local edit")
        self.assertEqual(self.manifest.data, before)

    def test_relocation_rejects_source_outside_current_root(self):
        outside = self.root / "outside.pdf"
        outside.write_bytes(b"do not touch")
        item = DownloadItem(self.ref, self.settings.output_dir / "new.pdf", "Week 01", "Slides", outside)
        with self.assertRaises(SyncError) as caught:
            relocate_planned_file(item, self.manifest, self.settings)
        self.assertEqual(caught.exception.status.code, "UNSAFE_PATH")
        self.assertFalse(item.destination.exists())

    def test_relocation_rejects_linked_parent_before_creating_new_files(self):
        item = self.relocation()
        linked = item.destination.parent
        actual_is_symlink = Path.is_symlink
        with patch.object(Path, "is_symlink", lambda path: path == linked or actual_is_symlink(path)):
            with self.assertRaises(SyncError) as caught:
                relocate_planned_file(item, self.manifest, self.settings)
        self.assertEqual(caught.exception.status.code, "UNSAFE_PATH")
        self.assertFalse(item.destination.exists())

    def test_failed_manifest_save_keeps_original_record_and_original_file(self):
        item = self.relocation()
        before = deepcopy(self.manifest.data)
        with patch.object(self.manifest, "save", side_effect=OSError("synthetic private path")):
            with self.assertRaises(SyncError):
                relocate_planned_file(item, self.manifest, self.settings)
        self.assertEqual(self.manifest.data, before)
        self.assertEqual(item.previous_destination.read_bytes(), b"local edit")

    def test_import_only_copies_registered_materials_and_keeps_source_and_original_baseline(self):
        private, output, original = self.legacy()
        result = import_legacy(self.settings, private)
        entry = Manifest(self.settings.data_dir / "manifest.json").entry(self.ref.url)
        new_path = Path(entry["local_path"])
        self.assertEqual(new_path.read_bytes(), b"student-edited synthetic file")
        self.assertTrue(new_path.is_relative_to(self.settings.output_dir))
        self.assertEqual(entry["sha256"], original.entry(self.ref.url)["sha256"])
        self.assertEqual(entry["output_root"], str(self.settings.output_dir))
        self.assertEqual(SyncJob.load(self.settings.data_dir / "sync-job.json").output_dir, self.settings.output_dir)
        self.assertTrue(Path(original.entry(self.ref.url)["local_path"]).exists())
        self.assertTrue((private / "manifest.json").exists())
        self.assertFalse((self.settings.output_dir / "unregistered.txt").exists())
        self.assertTrue((output / "unregistered.txt").exists())
        self.assertEqual(result["status"], "IMPORTED")
        self.assertEqual(result["files_copied"], 1)
        self.assertNotIn(str(private), json.dumps(result))

    def test_snapshot_and_profile_are_copied_opaquely_without_text_parsing(self):
        private, _, _ = self.legacy()
        actual_read_text = Path.read_text

        def guarded_read_text(path, *args, **kwargs):
            if path.name == "storage_state.json" or "browser-profile" in path.parts:
                raise AssertionError("Opaque private state must not be parsed")
            return actual_read_text(path, *args, **kwargs)

        with patch.object(Path, "read_text", guarded_read_text):
            import_legacy(self.settings, private)
        self.assertEqual((self.settings.data_dir / "storage_state.json").read_bytes(),
                         b"opaque synthetic snapshot, deliberately not JSON")
        self.assertEqual((self.settings.data_dir / "browser-profile" / "Default" / "opaque-profile.bin").read_bytes(),
                         b"synthetic browser bytes")

    def test_registered_conflict_and_previous_copies_are_imported_but_unregistered_files_are_not(self):
        private, output, manifest = self.legacy()
        conflict, previous = output / "remote.pdf", output / "previous.pdf"
        conflict.write_bytes(b"remote copy")
        previous.write_bytes(b"previous version")
        manifest.record(self.ref.url, conflict_path=str(conflict), previous_path=str(previous))
        manifest.save()
        result = import_legacy(self.settings, private)
        entry = Manifest(self.settings.data_dir / "manifest.json").entry(self.ref.url)
        self.assertEqual(Path(entry["conflict_path"]).read_bytes(), b"remote copy")
        self.assertEqual(Path(entry["previous_path"]).read_bytes(), b"previous version")
        self.assertEqual(result["files_copied"], 3)
        self.assertTrue(conflict.exists() and previous.exists())

    def test_explicit_job_options_survive_import(self):
        private, output, _ = self.legacy()
        SyncJob(("course",), output, download_concurrency=5, include_type_directory=True).save(private / "sync-job.json")
        import_legacy(self.settings, private)
        job = SyncJob.load(self.settings.data_dir / "sync-job.json")
        self.assertEqual(job.download_concurrency, 5)
        self.assertTrue(job.include_type_directory)

    def test_import_refuses_nonempty_target(self):
        private, _, _ = self.legacy()
        self.settings.data_dir.mkdir(parents=True)
        sentinel = self.settings.data_dir / "do-not-overwrite.txt"
        sentinel.write_bytes(b"existing data")
        with self.assertRaises(SyncError) as caught:
            import_legacy(self.settings, private)
        self.assertEqual(caught.exception.status.code, "MIGRATION_TARGET_NOT_EMPTY")
        self.assertEqual(sentinel.read_bytes(), b"existing data")
        self.assertFalse((self.settings.data_dir / "manifest.json").exists())

    def test_import_refuses_an_active_source(self):
        private, _, _ = self.legacy()
        with DirectoryLock(private):
            with self.assertRaises(SyncError) as caught:
                import_legacy(self.settings, private)
        self.assertEqual(caught.exception.status.code, "BUSY")
        self.assertFalse((self.settings.data_dir / "manifest.json").exists())

    def test_old_private_state_cannot_be_inside_the_old_material_root(self):
        output = self.root / "unsafe-old-root"
        private = output / "private-state"
        SyncJob(("course",), output).save(private / "sync-job.json")
        with self.assertRaises(SyncError) as caught:
            import_legacy(self.settings, private)
        self.assertEqual(caught.exception.status.code, "MIGRATION_OVERLAP")

    def test_raw_saved_output_link_is_rejected_before_job_normalisation(self):
        private, output, _ = self.legacy()
        alias = self.root / "linked-old-output"
        job_path = private / "sync-job.json"
        raw = json.loads(job_path.read_text(encoding="utf-8"))
        raw["outputDir"] = str(alias)
        job_path.write_text(json.dumps(raw), encoding="utf-8")
        actual_resolve, actual_is_symlink = Path.resolve, Path.is_symlink
        with patch.object(Path, "resolve", lambda path, *args, **kwargs: output if path == alias else actual_resolve(path, *args, **kwargs)), \
                patch.object(Path, "is_symlink", lambda path: path == alias or actual_is_symlink(path)):
            with self.assertRaises(SyncError) as caught:
                import_legacy(self.settings, private)
        self.assertEqual(caught.exception.status.code, "UNSAFE_PATH")

    def test_import_rejects_registered_source_outside_old_output(self):
        private, _, manifest = self.legacy()
        manifest.record(self.ref.url, local_path=str(self.root / "outside.pdf"))
        manifest.save()
        with self.assertRaises(SyncError) as caught:
            import_legacy(self.settings, private)
        self.assertEqual(caught.exception.status.code, "UNSAFE_PATH")
        self.assertFalse((self.settings.data_dir / "manifest.json").exists())

    def test_copy_failure_never_publishes_target_configuration_or_deletes_source(self):
        private, _, manifest = self.legacy()
        with patch("unitflow.adapters.edimension.migration.shutil.copyfile", side_effect=OSError("synthetic failure")):
            with self.assertRaises(SyncError):
                import_legacy(self.settings, private)
        self.assertFalse((self.settings.data_dir / "sync-job.json").exists())
        self.assertFalse((self.settings.data_dir / "manifest.json").exists())
        self.assertTrue(Path(manifest.entry(self.ref.url)["local_path"]).exists())

    def test_failed_publication_rolls_back_new_target_trees_and_retains_source(self):
        private, _, manifest = self.legacy()
        publish = migration._publish_tree

        def fail_after_private_publication(staging, target, published):
            publish(staging, target, published)
            if target == self.settings.data_dir:
                raise OSError("synthetic publication failure")

        with patch.object(migration, "_publish_tree", fail_after_private_publication):
            with self.assertRaises(SyncError):
                import_legacy(self.settings, private)
        self.assertFalse((self.settings.data_dir / "sync-job.json").exists())
        self.assertFalse((self.settings.data_dir / "manifest.json").exists())
        self.assertFalse((self.settings.data_dir / "browser-profile").exists())
        self.assertEqual([path.name for path in self.settings.output_dir.iterdir()], [".unitflow-sync.lock"])
        self.assertTrue(Path(manifest.entry(self.ref.url)["local_path"]).exists())

    def test_linked_profile_file_is_rejected_without_parsing_or_publication(self):
        private, _, _ = self.legacy()
        linked = private / "browser-profile" / "Default" / "opaque-profile.bin"
        actual_is_symlink = Path.is_symlink
        with patch.object(Path, "is_symlink", lambda path: path == linked or actual_is_symlink(path)):
            with self.assertRaises(SyncError) as caught:
                import_legacy(self.settings, private)
        self.assertEqual(caught.exception.status.code, "UNSAFE_PATH")
        self.assertFalse((self.settings.data_dir / "manifest.json").exists())

    def test_arbitrary_unmarked_directory_is_not_a_unitflow_source(self):
        private = self.root / "unmarked"
        private.mkdir()
        with self.assertRaises(SyncError) as caught:
            import_legacy(self.settings, private)
        self.assertEqual(caught.exception.status.code, "MIGRATION_SOURCE_INVALID")


if __name__ == "__main__":
    unittest.main()
