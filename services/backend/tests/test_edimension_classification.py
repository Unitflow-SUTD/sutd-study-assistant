"""Week classification regressions using invented filenames and folders only."""

import re
import unittest

from unitflow.adapters.edimension.classify import week_folder, week_number
from unitflow.adapters.edimension.settings import Settings


class WeekClassificationTests(unittest.TestCase):
    def setUp(self):
        self.config = Settings().classification_config()
        self.config["_week_patterns"] = [
            re.compile(pattern, re.IGNORECASE)
            for pattern in self.config["week_patterns"]
        ]

    def test_week_filename_with_underscore_is_recognised(self):
        areas = ("Content", "Lecture Notes")
        filename = "Week3_notes-demo.pdf"
        self.assertEqual(week_number(areas, "", filename, self.config), 3)
        self.assertEqual(week_folder(areas, "", filename, self.config), "Week 03")

    def test_letters_immediately_after_week_number_do_not_match(self):
        areas = ("Content",)
        filename = "Week3extra.pdf"
        self.assertIsNone(week_number(areas, "", filename, self.config))
        self.assertEqual(week_folder(areas, "", filename, self.config), "_Unsorted")

    def test_nearest_explicit_week_folder_takes_precedence_over_filename(self):
        areas = ("Content", "Week 01", "Week 02")
        filename = "Week3_notes-demo.pdf"
        self.assertEqual(week_number(areas, "", filename, self.config), 2)
        self.assertEqual(week_folder(areas, "", filename, self.config), "Week 02")

    def test_short_w_filename_with_underscore_stays_supported(self):
        areas = ("Content",)
        filename = "W_03_doc.pdf"
        self.assertEqual(week_number(areas, "", filename, self.config), 3)
        self.assertEqual(week_folder(areas, "", filename, self.config), "Week 03")


if __name__ == "__main__":
    unittest.main()
