"""Offline command entry checks: saved scope and local history need no browser."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from unitflow.adapters.edimension import cli
from unitflow.adapters.edimension.jobs import SyncJob
from unitflow.adapters.edimension.settings import Settings


class SavedCommandTests(unittest.TestCase):
    def setUp(self):
        root = Path(__file__).resolve().parents[3] / ".local" / "tests"
        root.mkdir(parents=True, exist_ok=True)
        temporary = tempfile.TemporaryDirectory(dir=root)
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.state = self.root / "state"
        self.output = self.root / "courses"

    def test_explicit_configuration_saves_only_selected_course_without_school_request(self):
        with patch("unitflow.adapters.edimension.service.SyncClient.__enter__", side_effect=AssertionError("no school")):
            with contextlib.redirect_stdout(io.StringIO()):
                code = cli.main(["configure", "--course-id", "invented-course", "--output", str(self.output),
                                 "--data-dir", str(self.state), "--non-interactive"])
        self.assertEqual(code, 0)
        saved = json.loads((self.state / "sync-job.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["courseIds"], ["invented-course"])
        self.assertNotIn("cookies", saved)

    def test_missing_saved_configuration_never_opens_browser(self):
        with patch("unitflow.adapters.edimension.service.SyncClient.__enter__", side_effect=AssertionError("no school")):
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                code = cli.main(["run", "--data-dir", str(self.state)])
        self.assertEqual(code, 2)
        self.assertFalse(self.state.exists())

    def test_configure_saves_five_downloads_without_authentication(self):
        with patch("unitflow.adapters.edimension.service.SyncClient") as client:
            with contextlib.redirect_stdout(io.StringIO()):
                code = cli.main(["configure", "--course-id", "fake", "--output", str(self.output),
                    "--data-dir", str(self.state), "--concurrency", "5", "--type-directories"])
        self.assertEqual(code, 0)
        client.assert_not_called()
        job = SyncJob.load(self.state / "sync-job.json")
        self.assertEqual(job.download_concurrency, 5)
        self.assertTrue(job.include_type_directory)

    def test_menu_changes_download_options_without_reselecting_courses(self):
        path = self.state / "sync-job.json"
        original = SyncJob(("fake-course",), self.output)
        original.save(path)
        with patch("builtins.input", side_effect=["5", "", "5", ""]):
            with patch("unitflow.adapters.edimension.service.SyncClient") as client:
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(cli._menu(Settings(data_dir=self.state, output_dir=self.output)), 0)
        client.assert_not_called()
        job = SyncJob.load(path)
        self.assertEqual(job.course_ids, original.course_ids)
        self.assertEqual(job.download_concurrency, 5)
        self.assertFalse(job.include_type_directory)

    def test_run_override_does_not_modify_saved_configuration(self):
        path = self.state / "sync-job.json"
        original = SyncJob(("fake-course",), self.output)
        original.save(path)
        with patch.object(cli, "_run_job", return_value=0) as run:
            self.assertEqual(cli.main(["run", "--data-dir", str(self.state), "--concurrency", "5"]), 0)
        self.assertEqual(run.call_args.args[1].download_concurrency, 5)
        self.assertEqual(SyncJob.load(path), original)

    def test_migration_command_only_imports_explicit_source_without_school_request(self):
        source = self.root / "old-state"
        with patch("unitflow.adapters.edimension.migration.import_legacy",
                   return_value={"files_copied": 2, "missing_files": 0}) as importer:
            with patch("unitflow.adapters.edimension.service.SyncClient") as client:
                with contextlib.redirect_stdout(io.StringIO()):
                    code = cli.main(["migrate", "--from-data-dir", str(source),
                        "--data-dir", str(self.state), "--output", str(self.output)])
        self.assertEqual(code, 0)
        client.assert_not_called()
        self.assertEqual(importer.call_args.args[1], source)

    def test_detected_legacy_data_is_not_imported_when_user_exits(self):
        source = self.root / "old-state"
        source.mkdir()
        (source / "sync-job.json").write_text("opaque test placeholder", encoding="utf-8")
        with patch.object(cli, "legacy_data_dir", return_value=source), patch("builtins.input", return_value="0"):
            with patch("unitflow.adapters.edimension.migration.import_legacy") as importer:
                with patch("unitflow.adapters.edimension.service.SyncClient") as client:
                    with contextlib.redirect_stdout(io.StringIO()):
                        code = cli._menu(Settings(data_dir=self.state, output_dir=self.output))
        self.assertEqual(code, 0)
        importer.assert_not_called()
        client.assert_not_called()
        self.assertFalse(self.state.exists())

    def test_history_displays_only_safe_summary(self):
        self.state.mkdir()
        row = {"event": "RUN_FINISHED", "runId": "demo", "startedAt": "2026-10-18T00:00:00+00:00",
               "completedAt": "2026-10-18T00:00:03+00:00", "status": "SUCCEEDED",
               "summary": {"downloaded": 2}, "code": "OK", "cookie": "PRIVATE_TEST_VALUE"}
        (self.state / "scan-runs.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = cli.main(["history", "--data-dir", str(self.state)])
        self.assertEqual(code, 0)
        self.assertIn("2", output.getvalue())
        self.assertNotIn("PRIVATE_TEST_VALUE", output.getvalue())

    def test_no_command_noninteractive_never_prompts(self):
        with patch("builtins.input", side_effect=AssertionError("must not prompt")):
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                code = cli.main(["--non-interactive", "--data-dir", str(self.state)])
        self.assertEqual(code, 2)

    def test_invalid_scan_interval_is_rejected_before_prompt_or_school_access(self):
        with patch("builtins.input", return_value="") as prompt:
            with patch("unitflow.adapters.edimension.service.SyncClient") as client:
                client.return_value.__enter__.return_value.list_courses.return_value = ()
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    code = cli.main(["configure", "--interval-minutes", "0", "--data-dir", str(self.state)])
        self.assertEqual(code, 2)
        prompt.assert_not_called()
        client.assert_not_called()

    def test_malformed_history_status_does_not_hide_other_runs(self):
        self.state.mkdir()
        rows = [
            {"event": [], "runId": "invalid-event"},
            {"event": "RUN_FINISHED", "runId": "bad", "status": []},
            {"event": "RUN_FINISHED", "runId": "good", "status": "SUCCEEDED", "summary": {"unchanged": 7}},
        ]
        (self.state / "scan-runs.jsonl").write_text("\n".join(json.dumps(row) for row in rows), encoding="utf-8")
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(io.StringIO()):
            code = cli.main(["history", "--data-dir", str(self.state)])
        self.assertEqual(code, 0)
        self.assertIn("7", output.getvalue())

    def test_history_explains_authentication_failure(self):
        self.state.mkdir()
        row = {"event": "RUN_FINISHED", "runId": "expired", "status": "FAILED",
               "connectionState": "NEEDS_LOGIN", "code": "SESSION_EXPIRED"}
        (self.state / "scan-runs.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = cli.main(["history", "--data-dir", str(self.state)])
        self.assertEqual(code, 0)
        self.assertIn("School sign-in is required", output.getvalue())

    def test_help_and_saved_menu_are_english_without_school_requests(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), self.assertRaises(SystemExit) as stopped:
            cli._parser().parse_args(["--help"])
        self.assertEqual(stopped.exception.code, 0)
        self.assertIn("Download and organise eDimension course materials", output.getvalue())
        self.assertNotRegex(output.getvalue(), r"[\u4e00-\u9fff]")

        SyncJob(("invented-course",), self.output).save(self.state / "sync-job.json")
        prompts = []
        output = io.StringIO()
        with patch("builtins.input", side_effect=lambda message: prompts.append(message) or "0"):
            with patch("unitflow.adapters.edimension.service.SyncClient") as client:
                with contextlib.redirect_stdout(output):
                    code = cli.main(["--data-dir", str(self.state), "--output", str(self.output)])
        self.assertEqual(code, 0)
        client.assert_not_called()
        self.assertIn("Download settings", "".join(prompts))
        self.assertNotRegex(output.getvalue() + "".join(prompts), r"[\u4e00-\u9fff]")

    def test_english_progress_preserves_unicode_file_name_and_translates_status(self):
        from unitflow.adapters.edimension.models import Progress

        for separator in (": ", "："):
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                cli._progress(Progress("download", 1, 2, f"downloaded{separator}课程说明.pdf"))
            self.assertIn("Downloading materials 1/2", output.getvalue())
            self.assertIn("Downloaded: 课程说明.pdf", output.getvalue())

    def test_course_selection_still_accepts_chinese_comma(self):
        from unitflow.adapters.edimension.models import Course

        courses = (Course("first", "First"), Course("second", "第二门课程"))
        with patch("builtins.input", return_value="2，1，2"):
            self.assertEqual(cli._select_courses(courses), ("second", "first"))


if __name__ == "__main__":
    unittest.main()
