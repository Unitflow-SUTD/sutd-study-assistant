"""Application-owned paths and bounded download options without filesystem writes."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from unitflow.adapters.edimension import Settings


class PortableSettingsTests(unittest.TestCase):
    def test_launcher_home_controls_both_defaults_without_creating_them(self):
        root = Path(__file__).resolve().parents[3] / ".local" / "settings-tests"
        root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=root) as temporary:
            application = Path(temporary) / "portable app"
            with patch.dict(os.environ, {"UNITFLOW_HOME": str(application)}):
                settings = Settings()
            self.assertEqual(settings.output_dir, application / "课程资料")
            self.assertEqual(settings.data_dir, application / ".unitflow" / "edimension")
            self.assertFalse(application.exists())

    def test_explicit_application_home_does_not_depend_on_working_directory(self):
        home = Path(__file__).resolve().parents[3]
        settings = Settings(application_dir=home)
        self.assertEqual(settings.output_dir, home / "课程资料")
        self.assertEqual(settings.data_dir, home / ".unitflow" / "edimension")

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
