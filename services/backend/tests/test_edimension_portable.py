"""Portable executable checks use invented directories and never open a browser."""
import contextlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from unitflow.adapters.edimension import portable
from unitflow.adapters.edimension.settings import Settings


class PortableEntryTests(unittest.TestCase):
    def setUp(self):
        parent = Path(__file__).resolve().parents[3] / ".local" / "portable-entry-tests"
        parent.mkdir(parents=True, exist_ok=True)
        temporary = tempfile.TemporaryDirectory(dir=parent)
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def test_frozen_home_is_executable_parent_despite_inherited_home(self):
        executable = self.root / "便携 程序" / "Unitflow.exe"
        with patch.object(sys, "frozen", True, create=True), patch.object(sys, "executable", str(executable)):
            with patch.dict(os.environ, {"UNITFLOW_HOME": str(self.root / "unrelated")}):
                with patch("unitflow.adapters.edimension.settings.__file__", "C:/_internal/settings.py"):
                    settings = Settings()
                self.assertEqual(settings.application_dir, executable.parent)
                self.assertEqual(portable.application_root(self.root / "ignored"), executable.parent)
                self.assertEqual(settings.data_dir, executable.parent / ".unitflow" / "edimension")
        self.assertFalse(executable.parent.exists())

    def test_source_entry_sets_one_explicit_home_before_calling_cli(self):
        observed = []
        with patch.dict(os.environ, {"UNITFLOW_HOME": str(self.root / "unrelated")}):
            with patch.object(portable.cli, "main", side_effect=lambda args: observed.append(os.environ["UNITFLOW_HOME"]) or 0):
                with patch.object(portable, "find_edge", return_value=None):
                    self.assertEqual(portable.main(["history"], application_dir=self.root), 0)
        self.assertEqual(observed, [str(self.root)])
        self.assertEqual(list(self.root.iterdir()), [])

    def test_missing_edge_never_blocks_offline_commands(self):
        commands = (["history"], ["configure", "--course-id", "invented"], ["migrate"])
        for args in commands:
            with self.subTest(args=args), patch.object(portable, "find_edge", return_value=None):
                with patch.object(portable.cli, "main", return_value=0) as cli_main:
                    self.assertEqual(portable.main(args, application_dir=self.root), 0)
                    cli_main.assert_called_once_with(args)

    def test_missing_edge_blocks_explicit_school_actions_with_safe_guidance(self):
        for args in (["login"], ["courses"], ["preview", "--course-id", "invented"],
                     ["sync", "--course-id", "invented"], ["run"], ["watch"], ["configure"]):
            with self.subTest(args=args), patch.object(portable, "find_edge", return_value=None):
                with patch.object(portable.cli, "main") as cli_main:
                    output = io.StringIO()
                    with contextlib.redirect_stderr(output):
                        self.assertEqual(portable.main(args, application_dir=self.root), 2)
                    cli_main.assert_not_called()
                    self.assertIn("Microsoft Edge", output.getvalue())
        self.assertEqual(list(self.root.iterdir()), [])

    def test_menu_warns_about_missing_edge_without_blocking_offline_choices(self):
        with patch.object(portable, "find_edge", return_value=None):
            with patch.object(portable.cli, "main", return_value=0) as cli_main:
                with patch.object(portable.sys.stdin, "isatty", return_value=False):
                    with contextlib.redirect_stderr(io.StringIO()):
                        self.assertEqual(portable.main([], application_dir=self.root), 0)
                cli_main.assert_called_once_with([])

    def test_help_works_without_edge_and_never_pauses(self):
        output = io.StringIO()
        with patch.object(portable, "find_edge", side_effect=AssertionError("help is offline")):
            with patch("builtins.input", side_effect=AssertionError("help must not pause")):
                with patch.object(sys, "frozen", True, create=True):
                    with contextlib.redirect_stdout(output):
                        self.assertEqual(portable.main(["--help"], application_dir=self.root), 0)
        self.assertIn("Unitflow.exe", output.getvalue())
        self.assertIn("Portable diagnostics", output.getvalue())
        self.assertNotRegex(output.getvalue(), r"[\u4e00-\u9fff]")

    def test_diagnose_only_checks_local_installation_and_leaves_no_files(self):
        output = io.StringIO()
        with patch.object(portable, "find_edge", return_value=self.root / "invented-edge.exe"):
            with patch.object(portable, "package_version", return_value="0.3.1"):
                with patch.object(portable.cli, "main", side_effect=AssertionError("diagnostic must not use CLI")):
                    with patch("builtins.input", side_effect=AssertionError("diagnostic must not pause")):
                        with contextlib.redirect_stdout(output):
                            self.assertEqual(portable.main(["--diagnose"], application_dir=self.root), 0)
        row = json.loads(output.getvalue())
        self.assertEqual(row["version"], "0.3.1")
        self.assertTrue(row["root_writable"])
        self.assertTrue(row["edge_found"])
        self.assertEqual(row["application_root"], str(self.root))
        self.assertEqual(list(self.root.iterdir()), [])

    def test_diagnose_failure_has_fixed_fields_without_exception_details(self):
        output = io.StringIO()
        with patch.object(portable, "find_edge", return_value=None):
            with patch.object(portable.tempfile, "TemporaryFile", side_effect=PermissionError("secret-test-token")):
                with contextlib.redirect_stdout(output):
                    self.assertEqual(portable.main(["--diagnose"], application_dir=self.root), 2)
        row = json.loads(output.getvalue())
        self.assertFalse(row["root_writable"])
        self.assertFalse(row["edge_found"])
        self.assertNotIn("secret-test-token", output.getvalue())

    def test_plain_diagnose_never_starts_playwright(self):
        with patch.object(portable, "sync_playwright", side_effect=AssertionError("local checks only")):
            with patch.object(portable, "find_edge", return_value=self.root / "edge.exe"):
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(portable.main(["--diagnose"], application_dir=self.root), 0)

    def test_driver_probe_starts_and_stops_driver_without_browser(self):
        engine = MagicMock()
        with patch.object(portable, "sync_playwright") as factory:
            factory.return_value.__enter__.return_value = engine
            with patch.object(portable, "find_edge", return_value=self.root / "edge.exe"):
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    self.assertEqual(portable.main(["--diagnose-driver"], application_dir=self.root), 0)
            factory.return_value.__exit__.assert_called_once()
        engine.chromium.launch.assert_not_called()
        engine.chromium.launch_persistent_context.assert_not_called()
        row = json.loads(output.getvalue())
        self.assertTrue(row["driver_ready"])
        self.assertIsNone(row["browser_ready"])

    def test_driver_failure_has_fixed_code_and_never_opens_browser(self):
        with patch.object(portable, "sync_playwright", side_effect=RuntimeError("private-driver-path")):
            with patch.object(portable, "find_edge", return_value=self.root / "edge.exe"):
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    self.assertEqual(portable.main(["--diagnose-driver"], application_dir=self.root), 2)
        row = json.loads(output.getvalue())
        self.assertFalse(row["driver_ready"])
        self.assertIsNone(row["browser_ready"])
        self.assertEqual(row["code"], "DRIVER_UNAVAILABLE")
        self.assertNotIn("private-driver-path", output.getvalue())

    def test_browser_probe_uses_temporary_profile_and_only_about_blank(self):
        engine = MagicMock()
        context = engine.chromium.launch_persistent_context.return_value
        context.pages = []
        profile_paths = []
        engine.chromium.launch_persistent_context.side_effect = lambda **kwargs: profile_paths.append(Path(kwargs["user_data_dir"])) or context
        with patch.object(portable, "sync_playwright") as factory:
            factory.return_value.__enter__.return_value = engine
            with patch.object(portable, "find_edge", return_value=self.root / "edge.exe"):
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    self.assertEqual(portable.main(["--diagnose-browser"], application_dir=self.root), 0)
        launch = engine.chromium.launch_persistent_context.call_args.kwargs
        self.assertEqual(launch["channel"], "msedge")
        self.assertTrue(launch["headless"])
        self.assertFalse(launch["accept_downloads"])
        self.assertTrue(launch["chromium_sandbox"])
        context.new_page.return_value.goto.assert_called_once_with("about:blank")
        context.close.assert_called_once()
        self.assertTrue(profile_paths)
        self.assertTrue(profile_paths[0].is_relative_to(self.root))
        self.assertFalse(profile_paths[0].exists())
        self.assertEqual(list(self.root.iterdir()), [])
        row = json.loads(output.getvalue())
        self.assertTrue(row["driver_ready"])
        self.assertTrue(row["browser_ready"])

    def test_browser_probe_failure_still_closes_context_and_hides_details(self):
        engine = MagicMock()
        context = engine.chromium.launch_persistent_context.return_value
        context.pages = []
        context.new_page.return_value.goto.side_effect = RuntimeError("private-test-cookie")
        with patch.object(portable, "sync_playwright") as factory:
            factory.return_value.__enter__.return_value = engine
            with patch.object(portable, "find_edge", return_value=self.root / "edge.exe"):
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    self.assertEqual(portable.main(["--diagnose-browser"], application_dir=self.root), 2)
        context.close.assert_called_once()
        self.assertEqual(list(self.root.iterdir()), [])
        self.assertNotIn("private-test-cookie", output.getvalue())
        row = json.loads(output.getvalue())
        self.assertTrue(row["driver_ready"])
        self.assertFalse(row["browser_ready"])
        self.assertEqual(row["code"], "BROWSER_UNAVAILABLE")

    def test_edge_detection_checks_installation_only(self):
        install = self.root / "Program Files" / "Microsoft" / "Edge" / "Application"
        install.mkdir(parents=True)
        edge = install / "msedge.exe"
        edge.write_bytes(b"invented executable; never run")
        with patch.dict(os.environ, {"PROGRAMFILES": str(self.root / "Program Files")}, clear=True):
            self.assertEqual(portable.find_edge(), edge)

    def test_no_argument_console_pauses_after_completion_and_keyboard_interrupt(self):
        for outcome, expected in ((0, 0), (KeyboardInterrupt(), 130), (RuntimeError("private-token"), 1)):
            with self.subTest(outcome=type(outcome).__name__), patch.object(portable, "find_edge", return_value=self.root / "edge.exe"):
                with patch.object(portable.cli, "main", side_effect=outcome if isinstance(outcome, BaseException) else None,
                                  return_value=outcome):
                    with patch.object(portable.sys.stdin, "isatty", return_value=True):
                        with patch("builtins.input", return_value="") as prompt:
                            output = io.StringIO()
                            with contextlib.redirect_stderr(output), contextlib.redirect_stdout(io.StringIO()):
                                self.assertEqual(portable.main([], application_dir=self.root), expected)
                            prompt.assert_called_once()
                            self.assertEqual(prompt.call_args.args[0], "\nPress Enter to close this window...")
                            self.assertNotIn("private-token", output.getvalue())


if __name__ == "__main__":
    unittest.main()
