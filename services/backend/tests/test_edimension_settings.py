"""Application-owned paths and bounded download options without filesystem writes."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from unitflow.adapters.edimension import Settings


class PortableSettingsTests(unittest.TestCase):
    def setUp(self):
        self.scratch = Path(__file__).resolve().parents[3] / ".local" / "settings-tests"
        self.scratch.mkdir(parents=True, exist_ok=True)

    def test_launcher_home_controls_both_defaults_without_creating_them(self):
        root = Path(__file__).resolve().parents[3] / ".local" / "settings-tests"
        root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=root) as temporary:
            application = Path(temporary) / "portable app"
            with patch.dict(os.environ, {"UNITFLOW_HOME": str(application)}):
                settings = Settings()
            self.assertEqual(settings.output_dir, application / "Course Materials")
            self.assertEqual(settings.data_dir, application / ".unitflow" / "edimension")
            self.assertFalse(application.exists())

    def test_explicit_application_home_does_not_depend_on_working_directory(self):
        with tempfile.TemporaryDirectory(dir=self.scratch) as temporary:
            home = Path(temporary) / "application"
            settings = Settings(application_dir=home)
            self.assertEqual(settings.output_dir, home / "Course Materials")
            self.assertEqual(settings.data_dir, home / ".unitflow" / "edimension")

    def test_existing_chinese_material_directory_is_reused_without_renaming(self):
        with tempfile.TemporaryDirectory(dir=self.scratch) as temporary:
            home = Path(temporary)
            previous = home / "课程资料"
            previous.mkdir()
            marker = previous / "sample.txt"
            marker.write_text("existing course data", encoding="utf-8")
            self.assertEqual(Settings(application_dir=home).output_dir, previous)
            self.assertEqual(marker.read_text(encoding="utf-8"), "existing course data")
            self.assertFalse((home / "Course Materials").exists())

    def test_existing_english_directory_and_explicit_selection_take_priority(self):
        with tempfile.TemporaryDirectory(dir=self.scratch) as temporary:
            home = Path(temporary)
            (home / "课程资料").mkdir()
            (home / "Course Materials").mkdir()
            self.assertEqual(Settings(application_dir=home).output_dir, home / "Course Materials")
            selected = home / "My courses"
            self.assertEqual(Settings(application_dir=home, output_dir=selected).output_dir, selected)
            self.assertFalse(selected.exists())

    def test_default_download_limit_is_four_and_allows_five_or_one(self):
        self.assertEqual(Settings().download_concurrency, 4)
        for count in (1, 4, 5):
            self.assertEqual(Settings(download_concurrency=count).download_concurrency, count)
        for count in (0, 6, True, 2.5, "4"):
            with self.subTest(value=count), self.assertRaises(ValueError):
                Settings(download_concurrency=count)

    def test_two_level_layout_is_default_and_type_layer_is_explicit(self):
        self.assertFalse(Settings().include_type_directory)
        self.assertTrue(Settings(include_type_directory=True).include_type_directory)
        with self.assertRaises(ValueError):
            Settings(include_type_directory="yes")


if __name__ == "__main__":
    unittest.main()
