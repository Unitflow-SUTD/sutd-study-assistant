"""Control-flow checks using only in-memory state and mocked school probes."""

from contextlib import ExitStack
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools"))

import session_experiment as control


class SessionExperimentControlTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 10, 18, 1, tzinfo=timezone.utc)
        self.trial = {
            "index": 0,
            "label": "idle_1h",
            "startedAt": "2026-10-18T00:00:00+00:00",
            "dueAt": "2026-10-18T01:00:00+00:00",
            "minimumSeconds": 3600,
            "condition": "MODULE_AND_BROWSER_CLOSED",
        }
        self.state = {
            "status": "RUNNING_TRIAL",
            "trial": deepcopy(self.trial),
            "trials": [],
            "expectedSnapshotStamp": 123,
            "bootMarker": 1000,
            "rebootObserved": False,
        }
        self.saved = []
        patches = ExitStack()
        self.addCleanup(patches.close)
        patches.enter_context(patch.object(control, "read_state", side_effect=lambda: deepcopy(self.state)))
        self.write = patches.enter_context(patch.object(control, "write_state", side_effect=self.save_state))
        self.measure = patches.enter_context(patch.object(control, "measure", return_value={
            "state": "VALID",
            "code": "AUTH_VALID",
            "completedAt": "2026-10-18T01:00:09+00:00",
        }))
        self.snapshot = patches.enter_context(patch.object(control, "snapshot_stamp", return_value=123))
        self.clock = patches.enter_context(patch.object(control, "utc_now", return_value=self.now))
        self.boot = patches.enter_context(patch.object(control, "boot_marker", return_value=1000))

    def save_state(self, state):
        self.state = deepcopy(state)
        self.saved.append(deepcopy(state))

    def test_not_due_never_measures_or_changes_state(self):
        self.clock.return_value = self.now - timedelta(microseconds=1)

        result = control.due()

        self.assertEqual(result["action"], "NOT_DUE_NO_SCHOOL_REQUEST")
        self.measure.assert_not_called()
        self.snapshot.assert_not_called()
        self.boot.assert_not_called()
        self.write.assert_not_called()

    def test_baseline_does_not_invent_a_manual_edge_report(self):
        with patch.object(control, "STATE_FILE") as state_file:
            state_file.exists.return_value = False
            result = control.baseline()

        self.assertEqual(result["status"], "BASELINE_READY")
        self.assertEqual(self.state["manualControls"]["normalEdgeImmediateReentry"], "NOT_RECORDED")
        self.assertIsNone(self.state["lastManualMfaAt"])

    def test_needs_user_login_never_measures(self):
        self.state["status"] = "NEEDS_USER_LOGIN"

        result = control.due()

        self.assertEqual(result["status"], "NEEDS_USER_LOGIN")
        self.assertEqual(result["action"], "NO_SCHOOL_REQUEST")
        self.measure.assert_not_called()
        self.snapshot.assert_not_called()
        self.write.assert_not_called()

    def test_snapshot_change_persists_interruption_without_measuring(self):
        self.snapshot.return_value = 456

        result = control.due()

        self.assertEqual(result["status"], "ACTIVITY_INTERRUPTED")
        self.assertEqual(result["action"], "NO_SCHOOL_REQUEST")
        self.assertEqual(self.state["interruption"], {
            "at": self.now.isoformat(),
            "code": "OWN_SESSION_SNAPSHOT_CHANGED_DURING_IDLE",
        })
        self.assertEqual(self.saved[-1]["status"], "ACTIVITY_INTERRUPTED")
        self.assertEqual(self.state["trials"], [])
        self.measure.assert_not_called()
        self.boot.assert_not_called()

    def test_valid_measurement_starts_next_interval_at_completion(self):
        self.snapshot.side_effect = (123, 456)

        result = control.due()

        self.measure.assert_called_once_with()
        self.assertEqual(result["action"], "MEASURED_ONCE")
        self.assertEqual([state["status"] for state in self.saved], ["CHECK_IN_PROGRESS", "RUNNING_TRIAL"])
        self.assertEqual(self.saved[0]["checkStartedAt"], self.now.isoformat())
        self.assertEqual(self.state["trial"]["index"], 1)
        self.assertEqual(self.state["trial"]["startedAt"], "2026-10-18T01:00:09+00:00")
        self.assertEqual(self.state["trial"]["dueAt"], "2026-10-18T05:00:09+00:00")
        self.assertEqual(self.state["expectedSnapshotStamp"], 456)
        self.assertEqual(self.state["trials"][0]["checkedAt"], "2026-10-18T01:00:09+00:00")
        self.assertEqual(self.state["trials"][0]["elapsedIdleSeconds"], 3600)

    def test_network_failure_is_persisted_and_later_due_does_not_retry(self):
        self.measure.return_value = {
            "state": "NETWORK_ERROR",
            "code": "NETWORK_TIMEOUT",
            "completedAt": "2026-10-18T01:00:09+00:00",
        }

        first = control.due()
        self.clock.return_value = self.now + timedelta(days=1)
        second = control.due()

        self.assertEqual(first["status"], "NETWORK_UNCERTAIN")
        self.assertEqual(second["action"], "NO_SCHOOL_REQUEST")
        self.assertEqual(self.state["status"], "NETWORK_UNCERTAIN")
        self.assertEqual(self.state["trial"], self.trial)
        self.assertEqual(self.saved[-1]["trials"][0]["result"]["state"], "NETWORK_ERROR")
        self.assertEqual(len(self.state["trials"]), 1)
        self.measure.assert_called_once_with()
        self.snapshot.assert_called_once_with()

    def test_measurement_exception_keeps_guard_and_prevents_duplicate_request(self):
        self.measure.side_effect = RuntimeError("invented measurement failure")

        with self.assertRaises(RuntimeError):
            control.due()
        result = control.due()

        self.assertEqual(result["action"], "NO_SCHOOL_REQUEST")
        self.assertEqual(self.state["status"], "CHECK_IN_PROGRESS")
        self.assertEqual(self.state["checkStartedAt"], self.now.isoformat())
        self.assertEqual(len(self.saved), 1)
        self.assertEqual(self.state["trials"], [])
        self.measure.assert_called_once_with()
        self.boot.assert_not_called()


if __name__ == "__main__":
    unittest.main()
