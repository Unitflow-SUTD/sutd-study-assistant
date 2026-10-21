"""Offline path planning: no browser, requests, moves or manifest writes."""

from copy import deepcopy
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from unitflow.adapters.edimension import Settings, SyncError
from unitflow.adapters.edimension.manifest import Manifest
from unitflow.adapters.edimension.models import Attachment
from unitflow.adapters.edimension.planning import plan_downloads


class PlanningTests(unittest.TestCase):
    def setUp(self):
        temporary_root = Path(__file__).resolve().parents[3] / ".local" / "tests"
        temporary_root.mkdir(parents=True, exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(dir=temporary_root)
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.settings = Settings(output_dir=self.root / "courses", data_dir=self.root / "state")
        self.manifest = Manifest(self.root / "state" / "manifest.json")

    def attachment(self, *, course_id="course-a", course_name="2026 September Term - 51.001 : ML",
                   content_id="content-a", attachment_id="attachment-a", name="Week1_slides.pdf",
                   context=("Content", "Week 1"), title="Lecture slides"):
        return Attachment(course_id, course_name, content_id, attachment_id,
                          f"https://school.invalid/courses/{course_id}/contents/{content_id}/attachments/{attachment_id}/download",
                          name, context, title)

    def record(self, ref, path, **fields):
        self.manifest.record(ref.url, course=ref.course_name, course_id=ref.course_id,
                             content_id=ref.content_id, attachment_id=ref.attachment_id,
                             output_root=str(self.settings.output_dir), local_path=str(path), **fields)

    def test_default_layout_is_course_and_week_and_keeps_type_metadata_without_writes(self):
        ref = self.attachment()
        before = deepcopy(self.manifest.data)
        item, = plan_downloads((ref,), self.manifest, self.settings)
        self.assertEqual(item.destination, self.settings.output_dir / "51.001 ML" / "Week 01" / ref.name)
        self.assertEqual(item.item_type, "Slides")
        self.assertIsNone(item.previous_destination)
        self.assertEqual(self.manifest.data, before)
        self.assertFalse(self.settings.output_dir.exists())
        self.assertFalse(self.manifest.path.exists())

    def test_meaningful_board_name_does_not_gain_redundant_type_directory(self):
        ref = self.attachment(context=("Content", "Information"), title="Course outline", name="overview.pdf")
        item, = plan_downloads((ref,), self.manifest, self.settings)
        self.assertEqual(item.destination.parent.name, "Information")
        self.assertEqual(item.item_type, "Others")

    def test_type_directory_is_explicitly_opt_in(self):
        settings = replace(self.settings, include_type_directory=True)
        ref = self.attachment()
        item, = plan_downloads((ref,), self.manifest, settings)
        self.assertEqual(item.destination.parts[-3:], ("Week 01", "Slides", ref.name))

    def test_automatic_classification_is_recomputed_and_old_file_is_only_identified(self):
        ref = self.attachment()
        old = self.settings.output_dir / "old-course" / "Week 09" / "Others" / ref.name
        old.parent.mkdir(parents=True)
        old.write_bytes(b"student annotation")
        self.record(ref, old, week="Week 09", type="Others", classification_source="automatic")
        before = deepcopy(self.manifest.data)
        item, = plan_downloads((ref,), self.manifest, self.settings)
        self.assertEqual(item.week, "Week 01")
        self.assertEqual(item.item_type, "Slides")
        self.assertEqual(item.previous_destination, old)
        self.assertEqual(old.read_bytes(), b"student annotation")
        self.assertFalse(item.destination.exists())
        self.assertEqual(self.manifest.data, before)

    def test_explicit_manual_classification_and_path_are_preserved(self):
        ref = self.attachment()
        manual = self.settings.output_dir / "My course" / "Exam preparation" / "my-slides.pdf"
        self.record(ref, manual, week="Exam preparation", type="Readings", classification_source="manual")
        item, = plan_downloads((ref,), self.manifest, self.settings)
        self.assertEqual(item.destination, manual)
        self.assertEqual((item.week, item.item_type), ("Exam preparation", "Readings"))
        self.assertIsNone(item.previous_destination)

    def test_missing_old_file_is_not_scheduled_for_migration(self):
        ref = self.attachment()
        self.record(ref, self.settings.output_dir / "missing.pdf", week="Week 09", type="Others")
        item, = plan_downloads((ref,), self.manifest, self.settings)
        self.assertIsNone(item.previous_destination)
        self.assertEqual(item.week, "Week 01")

    def test_same_named_courses_have_separate_stable_directories(self):
        first = self.attachment(course_id="course-a")
        second = self.attachment(course_id="course-b", attachment_id="attachment-b")
        forward = plan_downloads((first, second), self.manifest, self.settings)
        backward = plan_downloads((second, first), self.manifest, self.settings)
        folders = {item.attachment.course_id: item.destination.relative_to(self.settings.output_dir).parts[0]
                   for item in forward}
        self.assertNotEqual(folders["course-a"], folders["course-b"])
        self.assertTrue(all(name.startswith("51.001 ML [") for name in folders.values()))
        self.assertEqual({item.attachment.url: item.destination for item in forward},
                         {item.attachment.url: item.destination for item in backward})

    def test_unselected_recorded_course_still_reserves_its_name_and_identity(self):
        old = self.attachment(course_id="course-old")
        self.record(old, self.settings.output_dir / "51.001 ML" / "Week 01" / old.name)
        fresh = self.attachment(course_id="course-new")
        item, = plan_downloads((fresh,), self.manifest, self.settings)
        self.assertNotEqual(item.destination.relative_to(self.settings.output_dir).parts[0], "51.001 ML")

    def test_same_filename_from_different_attachments_never_shares_destination(self):
        first = self.attachment()
        second = self.attachment(content_id="content-b", attachment_id="attachment-b")
        forward = plan_downloads((first, second), self.manifest, self.settings)
        backward = plan_downloads((second, first), self.manifest, self.settings)
        self.assertEqual(len({item.destination for item in forward}), 2)
        self.assertEqual({item.attachment.url: item.destination for item in forward},
                         {item.attachment.url: item.destination for item in backward})

    def test_same_url_cannot_claim_two_source_identities(self):
        ref = self.attachment()
        impostor = replace(ref, attachment_id="different")
        with self.assertRaises(SyncError):
            plan_downloads((ref, impostor), self.manifest, self.settings)

    def test_two_manual_sources_cannot_share_one_path(self):
        first = self.attachment()
        second = self.attachment(content_id="content-b", attachment_id="attachment-b")
        path = self.settings.output_dir / "manual.pdf"
        self.record(first, path, classification_source="manual")
        self.record(second, path, classification_source="manual")
        with self.assertRaises(SyncError):
            plan_downloads((first, second), self.manifest, self.settings)

    def test_record_claiming_current_root_cannot_escape_it(self):
        ref = self.attachment()
        self.record(ref, self.root / "outside.pdf")
        with self.assertRaises(SyncError) as caught:
            plan_downloads((ref,), self.manifest, self.settings)
        self.assertEqual(caught.exception.status.code, "UNSAFE_PATH")

    def test_known_directory_is_not_an_old_attachment_file(self):
        ref = self.attachment()
        directory = self.settings.output_dir / "not-a-file"
        directory.mkdir(parents=True)
        self.record(ref, directory)
        with self.assertRaises(SyncError):
            plan_downloads((ref,), self.manifest, self.settings)

    def test_symlinked_parent_is_rejected_even_before_download(self):
        ref = self.attachment()
        linked = self.settings.output_dir / "51.001 ML"
        actual_is_symlink = Path.is_symlink
        # Model the filesystem's link report without requiring Windows admin rights.
        with patch.object(Path, "is_symlink", lambda path: path == linked or actual_is_symlink(path)):
            with self.assertRaises(SyncError) as caught:
                plan_downloads((ref,), self.manifest, self.settings)
        self.assertEqual(caught.exception.status.code, "UNSAFE_PATH")

    def test_cross_root_record_does_not_move_or_adopt_old_path(self):
        ref = self.attachment()
        outside = self.root / "different-root" / "manual.pdf"
        self.manifest.record(ref.url, output_root=str(outside.parent), local_path=str(outside),
                             classification_source="manual", week="Week 09", type="Readings")
        item, = plan_downloads((ref,), self.manifest, self.settings)
        self.assertTrue(item.destination.is_relative_to(self.settings.output_dir))
        self.assertEqual(item.week, "Week 01")
        self.assertIsNone(item.previous_destination)


if __name__ == "__main__":
    unittest.main()
