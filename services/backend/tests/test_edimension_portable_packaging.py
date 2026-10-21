"""Offline guards for the self-contained release tree, without real user data."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location("portable_packaging", ROOT / "tools/package-course-sync-portable.py")
packaging = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(packaging)


class PortablePackagingTests(unittest.TestCase):
    def setUp(self):
        scratch = ROOT / ".local/portable-packaging-tests"
        scratch.mkdir(parents=True, exist_ok=True)
        temporary = tempfile.TemporaryDirectory(dir=scratch)
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.bundle = self.root / "Unitflow"
        for name in packaging.REQUIRED_RUNTIME:
            self.write(name)

    def write(self, relative, value=b"synthetic runtime"):
        path = self.bundle / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(value)
        return path

    def test_requires_the_interpreter_and_actual_playwright_driver(self):
        files = packaging.collect_runtime(self.bundle)
        self.assertIn("Unitflow.exe", files)
        self.assertIn("_internal/playwright/driver/node.exe", files)
        self.assertIn("_internal/playwright/driver/package/cli.js", files)
        for name in packaging.REQUIRED_RUNTIME:
            with self.subTest(missing=name):
                path = self.bundle / name
                content = path.read_bytes()
                path.unlink()
                with self.assertRaises(ValueError):
                    packaging.collect_runtime(self.bundle)
                path.write_bytes(content)

    def test_private_files_below_internal_are_rejected(self):
        for name in ("_internal/.unitflow/storage_state.json", "_internal/课程资料/private.pdf",
                     "_internal/COURSE MATERIALS/private.pdf",
                     "_internal/browser-profile/private.dat", "_internal/sync-job.json",
                     "_internal/playwright/driver/package/.local-browsers/chrome.exe",
                     "_internal/MS-PLAYWRIGHT/chrome.exe"):
            with self.subTest(name=name):
                path = self.write(name)
                with self.assertRaises(ValueError):
                    packaging.collect_runtime(self.bundle)
                path.unlink()
                while path.parent != self.bundle and not any(path.parent.iterdir()):
                    path.parent.rmdir()
                    path = path.parent

    def test_unexpected_root_files_are_rejected(self):
        self.write("private-config.json")
        with self.assertRaises(ValueError):
            packaging.collect_runtime(self.bundle)

    def test_third_party_javascript_is_allowed_inside_controlled_internal_tree(self):
        self.write("_internal/playwright/driver/package/lib/server/cookies.js", b"// public implementation")
        self.assertIn("_internal/playwright/driver/package/lib/server/cookies.js", packaging.collect_runtime(self.bundle))

    def test_output_is_a_versioned_zip_with_only_one_executable_entry(self):
        docs = {}
        for name in packaging.PORTABLE_DOCS:
            path = self.root / name
            path.write_text("public user guide", encoding="utf-8")
            docs[name] = path
        target = self.root / "中文 空格" / "portable.zip"
        folder = "Unitflow-course-sync-test"
        packaging.write_portable_bundle(target, self.bundle, docs, folder)
        with zipfile.ZipFile(target) as archive:
            names = archive.namelist()
            self.assertEqual([name for name in names if name.endswith("/Unitflow.exe")],
                             [f"{folder}/Unitflow.exe"])
            self.assertTrue(all(name.startswith(folder + "/") for name in names))
            self.assertIn(f"{folder}/USER_GUIDE.md", names)
            self.assertIn(f"{folder}/TESTING.en.md", names)
            self.assertIn(f"{folder}/CHANGELOG.en.md", names)
            self.assertNotIn(f"{folder}/使用说明.md", names)
            self.assertFalse(any(name.endswith(".cmd") or "/.venv/" in name for name in names))

    def test_canonical_repo_docs_keep_flat_portable_names_and_working_links(self):
        docs = {
            "USER_GUIDE.md": self.root / "docs/downloader/USER_GUIDE.md",
            "TESTING.en.md": self.root / "docs/downloader/TESTING.md",
            "CHANGELOG.en.md": self.root / "CHANGELOG.md",
        }
        content = {
            "USER_GUIDE.md": "[Tests](TESTING.md#first-use) [Changes](../../CHANGELOG.md) [Web](https://example.com/TESTING.md)",
            "TESTING.en.md": "[Guide](USER_GUIDE.md#first-use)",
            "CHANGELOG.en.md": "[Guide](docs/downloader/USER_GUIDE.md)",
        }
        for name, path in docs.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content[name], encoding="utf-8")
        target = self.root / "portable.zip"
        packaging.write_portable_bundle(target, self.bundle, docs, "trial")
        with zipfile.ZipFile(target) as archive:
            self.assertEqual(archive.read("trial/USER_GUIDE.md").decode("utf-8"),
                             "[Tests](TESTING.en.md#first-use) [Changes](CHANGELOG.en.md) [Web](https://example.com/TESTING.md)")
            self.assertEqual(archive.read("trial/TESTING.en.md").decode("utf-8"), content["TESTING.en.md"])
            self.assertEqual(archive.read("trial/CHANGELOG.en.md").decode("utf-8"), "[Guide](USER_GUIDE.md)")
            self.assertFalse(any("docs/downloader" in name for name in archive.namelist()))
        self.assertEqual(docs["USER_GUIDE.md"].read_text(encoding="utf-8"), content["USER_GUIDE.md"])

    def test_changed_freezer_version_is_not_silently_accepted(self):
        packaging.check_freezer_tools(lambda name: packaging.FREEZER_TOOLS[name])
        with self.assertRaises(RuntimeError):
            packaging.check_freezer_tools(lambda name: "0.0.0")


if __name__ == "__main__":
    unittest.main()
