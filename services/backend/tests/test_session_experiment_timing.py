"""Offline timing checks using invented timestamps only."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools"))

from session_experiment_timing import (
    elapsed_seconds,
    is_due,
    make_trial,
    parse_utc,
    utc_now,
)


UTC = timezone.utc
SINGAPORE = timezone(timedelta(hours=8))


class SessionExperimentTimingTests(unittest.TestCase):
    def test_parse_normalises_offset_and_z_timestamps_to_utc(self):
        expected = datetime(2026, 10, 18, 1, 30, tzinfo=UTC)
        for text in ("2026-10-18T09:30:00+08:00", "2026-10-18T01:30:00Z"):
            with self.subTest(text=text):
                actual = parse_utc(text)
                self.assertEqual(actual, expected)
                self.assertIs(actual.tzinfo, UTC)

    def test_parse_rejects_naive_or_invalid_timestamps(self):
        for text in ("2026-10-18T01:30:00", "2026-10-18", "", "invalid"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_utc(text)

    def test_now_is_aware_utc_and_within_call_interval(self):
        before = datetime.now(UTC)
        actual = utc_now()
        after = datetime.now(UTC)
        self.assertIs(actual.tzinfo, UTC)
        self.assertLessEqual(before, actual)
        self.assertLessEqual(actual, after)

    def test_fixed_gaps_use_elapsed_time_and_emit_utc(self):
        started = datetime(2026, 10, 18, 23, 30, tzinfo=SINGAPORE)
        for index, label, hours in ((0, "idle_1h", 1), (1, "idle_4h", 4), (3, "idle_24h", 24)):
            with self.subTest(index=index):
                trial = make_trial(index, started)
                self.assertEqual(trial, {
                    "index": index,
                    "label": label,
                    "startedAt": "2026-10-18T15:30:00+00:00",
                    "dueAt": (started.astimezone(UTC) + timedelta(hours=hours)).isoformat(),
                    "minimumSeconds": hours * 3600,
                    "condition": "MODULE_AND_BROWSER_CLOSED",
                })

    def test_overnight_ends_at_next_local_date_nine_am(self):
        started = datetime(2026, 10, 18, 23, 30, tzinfo=SINGAPORE)
        trial = make_trial(2, started)
        self.assertEqual(trial["label"], "overnight")
        self.assertEqual(trial["dueAt"], "2026-10-19T01:00:00+00:00")
        self.assertEqual(trial["minimumSeconds"], 8 * 3600)
        self.assertGreaterEqual(elapsed_seconds(trial, parse_utc(trial["dueAt"])), 8 * 3600)

    def test_overnight_uses_singapore_date_across_utc_date_boundary(self):
        started = datetime(2026, 10, 18, 17, 30, tzinfo=UTC)
        trial = make_trial(2, started)
        self.assertEqual(trial["dueAt"], "2026-10-20T01:00:00+00:00")

    def test_finished_index_returns_none(self):
        self.assertIsNone(make_trial(4, datetime(2026, 10, 18, tzinfo=UTC)))

    def test_out_of_range_indexes_are_rejected(self):
        for index in (-1, 5, 100):
            with self.subTest(index=index), self.assertRaises(ValueError):
                make_trial(index, datetime(2026, 10, 18, tzinfo=UTC))

    def test_non_integer_indexes_are_rejected(self):
        for index in (False, True, 0.0, "0", None):
            with self.subTest(index=index), self.assertRaises(TypeError):
                make_trial(index, datetime(2026, 10, 18, tzinfo=UTC))

    def test_naive_start_and_now_are_rejected(self):
        with self.assertRaises(ValueError):
            make_trial(0, datetime(2026, 10, 18))
        trial = make_trial(0, datetime(2026, 10, 18, tzinfo=UTC))
        for operation in (is_due, elapsed_seconds):
            with self.subTest(operation=operation.__name__), self.assertRaises(ValueError):
                operation(trial, datetime(2026, 10, 18))

    def test_due_comparison_handles_timezones_and_exact_boundary(self):
        trial = make_trial(0, datetime(2026, 10, 18, 0, tzinfo=UTC))
        self.assertFalse(is_due(trial, datetime(2026, 10, 18, 8, 59, 59, tzinfo=SINGAPORE)))
        self.assertTrue(is_due(trial, datetime(2026, 10, 18, 9, tzinfo=SINGAPORE)))
        self.assertTrue(is_due(trial, datetime(2026, 10, 18, 2, tzinfo=UTC)))

    def test_elapsed_seconds_preserves_fraction_and_sign(self):
        trial = make_trial(0, datetime(2026, 10, 18, 0, tzinfo=UTC))
        self.assertEqual(elapsed_seconds(trial, datetime(2026, 10, 18, 8, 0, 1, 500000, tzinfo=SINGAPORE)), 1.5)
        self.assertEqual(elapsed_seconds(trial, datetime(2026, 10, 17, 23, 59, 59, tzinfo=UTC)), -1.0)


if __name__ == "__main__":
    unittest.main()
