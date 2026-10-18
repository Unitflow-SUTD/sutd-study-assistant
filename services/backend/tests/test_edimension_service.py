"""Connection failures must remain distinguishable to automatic scan callers."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from unitflow.adapters.edimension import ConnectionState, ConnectionStatus, Settings, SyncClient, SyncError


class ServiceFailureTests(unittest.TestCase):
    def test_authentication_failure_is_preserved_in_sync_report(self):
        temporary_root = Path(__file__).resolve().parents[3] / ".local" / "tests"
        temporary_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=temporary_root) as directory:
            settings = Settings(data_dir=Path(directory) / "state", output_dir=Path(directory) / "courses")
            client = SyncClient(settings)
            expected = ConnectionStatus(ConnectionState.NEEDS_LOGIN, "SESSION_EXPIRED", "需要学校验证。")
            with client, patch.object(client, "plan", side_effect=SyncError(expected)):
                report = client.sync(("invented-course",))
            self.assertEqual(report.status, "FAILED")
            self.assertEqual(report.connection_status, expected)
            self.assertEqual(report.items, ())


if __name__ == "__main__":
    unittest.main()
