"""Pure filename regressions; no filesystem or authentication access."""

from pathlib import PureWindowsPath
import unittest

from unitflow.adapters.edimension.util import safe_name


class SafeNameTests(unittest.TestCase):
    def test_normal_filenames_and_classification_names_are_unchanged(self):
        for name in ("Week 03", "_Unsorted", "Assignments", "notes.pdf", "archive.tar.gz", "课程讲义.pdf"):
            with self.subTest(name=name):
                self.assertEqual(safe_name(name, 35), name)

    def test_extension_is_included_in_total_length_budget(self):
        for maximum in (35, 60, 65, 100, 120):
            with self.subTest(maximum=maximum):
                actual = safe_name("lecture." + "x" * 300, maximum)
                self.assertLessEqual(len(actual), maximum)
                self.assertTrue(actual)
                self.assertEqual(actual, actual.rstrip(" ."))

    def test_normal_extension_is_preserved_when_stem_is_truncated(self):
        actual = safe_name("lecture" * 100 + ".pptx", 100)
        self.assertEqual(len(actual), 100)
        self.assertTrue(actual.endswith(".pptx"))

    def test_small_length_budgets_do_not_leave_trailing_dots(self):
        for maximum in (1, 2, 3):
            with self.subTest(maximum=maximum):
                actual = safe_name("lecture." + "x" * 300, maximum)
                self.assertTrue(actual)
                self.assertLessEqual(len(actual), maximum)
                self.assertEqual(actual, actual.rstrip(" ."))

    def test_empty_names_still_get_a_bounded_fallback(self):
        self.assertEqual(safe_name(""), "_untitled")
        self.assertEqual(safe_name(" . ", 4), "_unt")

    def test_windows_reserved_names_remain_escaped(self):
        for name in ("CON", "con.pdf", "AUX.tar.gz", "LPT9.txt"):
            with self.subTest(name=name):
                actual = safe_name(name, 100)
                self.assertTrue(actual.startswith("_"))
                self.assertLessEqual(len(actual), 100)

    def test_truncation_does_not_create_a_windows_reserved_name(self):
        actual = safe_name("CON" + "x" * 100 + ".pdf", 7)
        self.assertEqual(actual, "_CO.pdf")
        self.assertLessEqual(len(actual), 7)

    def test_encoded_path_traversal_remains_a_single_filename(self):
        for name in ("../../outside\\notes.pdf", "%2e%2e%2foutside.pdf", "C:\\outside\\notes.pdf", "..", "../.."):
            with self.subTest(name=name):
                actual = safe_name(name, 35)
                self.assertEqual(PureWindowsPath(actual).name, actual)
                self.assertFalse(PureWindowsPath(actual).is_absolute())
                self.assertNotIn("/", actual)
                self.assertNotIn("\\", actual)
                self.assertNotIn(actual, ("", ".", ".."))


if __name__ == "__main__":
    unittest.main()
