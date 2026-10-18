"""Offline release guards: only source and explicit launch files may be shared."""

from pathlib import Path
import importlib.util
import tempfile
import os
import subprocess
import sys
import unittest
import zipfile


ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location("course_packaging", ROOT / "tools/package-course-sync.py")
packaging = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(packaging)


class PackagingTests(unittest.TestCase):
    def setUp(self):
        scratch = ROOT / ".local" / "packaging-tests"
        scratch.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=scratch)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for name in packaging.REQUIRED_FILES:
            self.write(name, "public source")
        self.write("services/backend/unitflow/__init__.py", "")
        self.write("services/backend/unitflow/adapters/edimension/jobs.py", "# new job API")

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def test_sources_include_new_module_and_launchers(self):
        names = packaging.collect_sources(self.root)
        self.assertIn("services/backend/unitflow/adapters/edimension/jobs.py", names)
        self.assertIn("run-course-sync.cmd", names)
        self.assertIn("watch-course-sync.cmd", names)

    def test_sources_exclude_runtime_even_when_below_source_tree(self):
        for name in (".local/storage_state.json", "services/backend/.venv/private.py",
                     "services/backend/unitflow/__pycache__/cached.py",
                     "services/backend/unitflow/browser-profile/private.py",
                     "services/backend/unitflow/adapters/edimension/storage_state.json"):
            self.write(name, "PRIVATE SENTINEL")
        names = packaging.collect_sources(self.root)
        self.assertFalse(any("PRIVATE SENTINEL" in path.read_text(encoding="utf-8") for path in names.values()))

    def test_credential_named_python_source_is_rejected(self):
        self.write("services/backend/unitflow/credentials.py", "PRIVATE SENTINEL")
        with self.assertRaisesRegex(ValueError, "sensitive"):
            packaging.collect_sources(self.root)

    def test_missing_launcher_stops_incomplete_delivery(self):
        (self.root / "run-course-sync.cmd").unlink()
        with self.assertRaisesRegex(ValueError, "Missing"):
            packaging.collect_sources(self.root)

    def test_zip_and_checksums_cover_exact_files_in_unicode_path(self):
        target = self.root / "中文 路径" / "starter.zip"
        sources = packaging.collect_sources(self.root)
        packaging.write_bundle(target, sources, "Unitflow-course-sync-0.2.0")
        with zipfile.ZipFile(target) as archive:
            self.assertEqual(len(archive.namelist()), len(sources))
            self.assertTrue(all(name.startswith("Unitflow-course-sync-0.2.0/") for name in archive.namelist()))
        checksum = target.parent / "SHA256SUMS"
        packaging.write_checksums(checksum, [target])
        self.assertEqual(checksum.read_text(encoding="ascii"), f"{packaging.sha256(target)}  starter.zip\n")

    def test_build_tools_missing_has_actionable_offline_failure(self):
        with self.assertRaisesRegex(RuntimeError, "requirements-build.lock"):
            packaging.check_build_tools(lambda name: (_ for _ in ()).throw(LookupError(name)))

    def test_wheel_guard_rejects_private_member(self):
        wheel = self.root / "bad.whl"
        with zipfile.ZipFile(wheel, "w") as archive:
            archive.writestr("unitflow/browser-profile/storage_state.json", "PRIVATE")
        with self.assertRaises(ValueError):
            packaging.verify_wheel(wheel, "0.2.0")

    def test_offline_build_and_clean_install_outside_source_with_unicode_path(self):
        self.write("services/backend/pyproject.toml", (ROOT / "services/backend/pyproject.toml").read_text(encoding="utf-8"))
        self.write("services/backend/unitflow/adapters/edimension/cli.py",
                   "def main():\n    print('synthetic offline CLI')\n    return 0\n")
        wheel, bundle, checksums = packaging.build_release(self.root, self.root / "dist")
        self.assertIn(wheel.name, checksums.read_text(encoding="ascii"))
        with zipfile.ZipFile(bundle) as archive:
            self.assertTrue(any(name.endswith("/wheels/" + wheel.name) for name in archive.namelist()))
        clean = self.root / "中文 空格" / "outside-source"
        clean.mkdir(parents=True)
        environment = dict(os.environ, TEMP=str(clean), TMP=str(clean), PYTHONUTF8="1")
        venv = clean / "environment"
        subprocess.run([sys.executable, "-m", "venv", str(venv)], env=environment, check=True,
                       capture_output=True)
        python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        subprocess.run([str(python), "-m", "pip", "--isolated", "--disable-pip-version-check", "install",
                        "--no-index", "--no-deps", str(wheel)], cwd=clean, env=environment,
                       check=True, capture_output=True)
        imported = subprocess.run([str(python), "-I", "-X", "utf8", "-c",
                                   "import importlib.metadata as m, unitflow; print(m.version('unitflow-backend')); print(unitflow.__file__)"],
                                  cwd=clean, env=environment, check=True, capture_output=True, text=True, encoding="utf-8")
        self.assertIn("0.2.0", imported.stdout)
        self.assertIn("site-packages", imported.stdout)
        entry = venv / ("Scripts/unitflow-course-sync.exe" if os.name == "nt" else "bin/unitflow-course-sync")
        result = subprocess.run([str(entry), "--help"], cwd=clean, env=environment,
                                check=True, capture_output=True, text=True)
        self.assertIn("synthetic offline CLI", result.stdout)


if __name__ == "__main__":
    unittest.main()
