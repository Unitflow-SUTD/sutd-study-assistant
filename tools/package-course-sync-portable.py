"""Freeze a controlled Windows runtime; never install browsers or read user state.

Build in a dedicated environment prepared with requirements-portable.lock.
Official workflow: https://playwright.dev/python/docs/library#pyinstaller
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import importlib.util
import json
import os
from pathlib import Path
import posixpath
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import tomllib
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PORTABLE_DOCS = {
    "USER_GUIDE.md": "docs/downloader/USER_GUIDE.md",
    "TESTING.en.md": "docs/downloader/TESTING.md",
    "CHANGELOG.en.md": "CHANGELOG.md",
}
REQUIRED_RUNTIME = (
    "Unitflow.exe", "_internal/python312.dll", "_internal/base_library.zip",
    "_internal/playwright/driver/node.exe", "_internal/playwright/driver/package/cli.js",
)
FREEZER_TOOLS = {
    "pyinstaller": "6.22.3", "pyinstaller-hooks-contrib": "2026.8", "setuptools": "80.9.0",
    "altgraph": "0.17.5", "packaging": "26.3", "pefile": "2024.8.26", "pywin32-ctypes": "0.2.3",
}
RUNTIME_TOOLS = {"playwright": "1.64.0", "greenlet": "3.5.6", "pyee": "14.0.0", "typing_extensions": "4.16.0"}
PRIVATE_PARTS = {".unitflow", "课程资料", "course materials", "browser-profile", ".git", ".venv", ".local", ".local-browsers", "ms-playwright"}
PRIVATE_FILES = {"storage_state.json", "sync-job.json", "scan-runs.jsonl", ".unitflow-sync.lock"}


def _link(path):
    return path.is_symlink() or path.is_junction()


def check_freezer_tools(version=importlib.metadata.version):
    for name, expected in FREEZER_TOOLS.items():
        try:
            actual = version(name)
        except importlib.metadata.PackageNotFoundError:
            actual = None
        if actual != expected:
            raise RuntimeError(f"Portable build requires {name}=={expected}; prepare requirements-portable.lock first.")


def collect_runtime(bundle):
    """Only a fresh one-folder freezer result and explicit notices may qualify."""
    bundle = Path(bundle)
    if not bundle.is_dir() or _link(bundle):
        raise ValueError("Invalid portable runtime directory")
    result = {}
    for directory, directories, files in os.walk(bundle, followlinks=False):
        parent = Path(directory)
        for name in [*directories, *files]:
            path = parent / name
            parts = path.relative_to(bundle).parts
            if _link(path) or any(part.casefold() in PRIVATE_PARTS for part in parts) or name.casefold() in PRIVATE_FILES:
                raise ValueError("Private data or links are not permitted in a portable bundle")
            if parts[0] not in {"Unitflow.exe", "_internal", "licenses", "THIRD_PARTY_NOTICES.txt"}:
                raise ValueError("Unexpected file at portable runtime root")
        for name in files:
            path = parent / name
            if not path.is_file() or not path.resolve().is_relative_to(bundle.resolve()):
                raise ValueError("Unsafe runtime member")
            result[path.relative_to(bundle).as_posix()] = path
    if any(name not in result for name in REQUIRED_RUNTIME):
        raise ValueError("Portable runtime is incomplete: interpreter or Playwright driver missing")
    return dict(sorted(result.items()))


def write_portable_bundle(path, bundle, docs, folder):
    if set(docs) != set(PORTABLE_DOCS):
        raise ValueError("Portable user documents are incomplete")
    sources = collect_runtime(bundle)
    for name, document in docs.items():
        document = Path(document)
        if not document.is_file() or _link(document):
            raise ValueError("Invalid portable user document")
        sources[name] = document
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for name, source in sorted(sources.items()):
            if name in PORTABLE_DOCS:
                # Repository docs live together; portable docs retain their released flat names.
                aliases = {relative: alias for alias, relative in PORTABLE_DOCS.items()}
                parent = posixpath.dirname(PORTABLE_DOCS[name])

                def portable_link(match):
                    target, fragment, anchor = match[1].partition("#")
                    relative = posixpath.normpath(posixpath.join(parent, target))
                    replacement = aliases.get(relative)
                    return f"]({replacement}{fragment}{anchor})" if replacement else match[0]

                document = re.sub(r"\]\(([^)]+)\)", portable_link, source.read_text(encoding="utf-8"))
                archive.writestr(f"{folder}/{name}", document.encode("utf-8"))
            else:
                archive.write(source, f"{folder}/{name}")


def _source_builder(root):
    spec = importlib.util.spec_from_file_location("course_source_builder", root / "tools/package-course-sync.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _check_environment():
    if os.name != "nt" or sys.version_info[:2] != (3, 12) or struct.calcsize("P") != 8:
        raise RuntimeError("Portable builds require Windows x64 CPython 3.12")
    check_freezer_tools()
    for name, expected in RUNTIME_TOOLS.items():
        if importlib.metadata.version(name) != expected:
            raise RuntimeError("Prepare the exact requirements.lock runtime before freezing")
    names = {item.metadata["Name"].lower().replace("_", "-") for item in importlib.metadata.distributions()}
    allowed = set(FREEZER_TOOLS) | {name.replace("_", "-") for name in RUNTIME_TOOLS} | {"pip", "unitflow-backend"}
    if names - allowed:
        raise RuntimeError("Use a dedicated build environment; unrelated installed distributions were found")


def _copy_notices(bundle):
    destination = bundle / "licenses"
    destination.mkdir()
    python_license = Path(sys.base_prefix) / "LICENSE.txt"
    if not python_license.is_file():
        raise RuntimeError("Python redistribution license was not found")
    shutil.copyfile(python_license, destination / "Python-LICENSE.txt")
    copied = 1
    for name in (*RUNTIME_TOOLS, "pyinstaller"):
        distribution = importlib.metadata.distribution(name)
        count = 0
        for relative in distribution.files or ():
            filename = Path(relative).name.casefold()
            if not filename.startswith(("license", "copying", "notice")):
                continue
            source = Path(distribution.locate_file(relative)).resolve()
            if not source.is_relative_to(Path(sys.prefix).resolve()) or not source.is_file():
                raise ValueError("Invalid third-party license source")
            relative = Path(relative)
            if ".." in relative.parts or relative.is_absolute():
                raise ValueError("Invalid third-party license path")
            target = destination / name / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
            count += 1
        if not count:
            raise RuntimeError(f"Redistribution license missing for {name}")
        copied += count
    lines = ["Unitflow course downloader: third-party notices", "",
             "Python is redistributed under the license in licenses/Python-LICENSE.txt.",
             "Playwright, its Node driver and vendor notices retain their license files.",
             "PyInstaller includes a bootloader redistribution exception; see its included license.", ""]
    lines.extend(f"{name}=={importlib.metadata.version(name)}" for name in (*RUNTIME_TOOLS, "pyinstaller"))
    (bundle / "THIRD_PARTY_NOTICES.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return copied


def build_portable(root, output):
    root, output = Path(root).resolve(), Path(output).resolve()
    if not any(output.is_relative_to(root / name) for name in ("dist", ".local")):
        raise ValueError("Portable output must stay inside workspace dist/ or .local/")
    _check_environment()
    shared = _source_builder(root)
    sources = shared.collect_sources(root)
    for name in ("tools/package-course-sync-portable.py", "services/backend/requirements-portable.lock"):
        sources[name] = shared._checked_file(root, root / name)
    version = tomllib.loads((root / "services/backend/pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    scratch = root / ".local/portable-build"
    scratch.mkdir(parents=True, exist_ok=True)
    # Retain private compiler diagnostics; do not recursively replace any prior build.
    stage = Path(tempfile.mkdtemp(prefix="build-", dir=scratch))
    wheel, _, _ = shared.build_release(root, stage / "wheel")
    environment = dict(os.environ, PYTHONUTF8="1", TEMP=str(stage), TMP=str(stage),
                       PYINSTALLER_CONFIG_DIR=str(stage / "pyinstaller-cache"))
    environment.pop("PYTHONPATH", None)
    subprocess.run([sys.executable, "-m", "pip", "--isolated", "--disable-pip-version-check", "install",
                    "--no-index", "--no-deps", "--force-reinstall", str(wheel)], env=environment,
                   check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    source_stage = stage / "source"
    for name, source in sources.items():
        target = source_stage / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    command = [sys.executable, "-I", "-X", "utf8", "-m", "PyInstaller", "--onedir", "--console", "--noupx",
               "--name", "Unitflow", "--contents-directory", "_internal", "--python-option", "X utf8",
               "--paths", str(source_stage / "services/backend"), "--copy-metadata", "unitflow-backend",
               "--collect-all", "playwright", "--distpath", str(stage / "frozen"),
               "--workpath", str(stage / "work"), "--specpath", str(stage / "spec"),
               str(source_stage / "services/backend/unitflow/adapters/edimension/portable.py")]
    with (stage / "pyinstaller.log").open("wb") as log:
        subprocess.run(command, cwd=stage, env=environment, check=True, stdout=log, stderr=subprocess.STDOUT)
    bundle = stage / "frozen/Unitflow"
    licenses = _copy_notices(bundle)
    runtime = collect_runtime(bundle)
    output.mkdir(parents=True, exist_ok=True)
    archive = output / f"Unitflow-course-sync-{version}-windows-portable.zip"
    write_portable_bundle(archive, bundle, {name: source_stage / relative for name, relative in PORTABLE_DOCS.items()},
                          f"Unitflow-course-sync-{version}")
    published_wheel = output / wheel.name
    shutil.copyfile(wheel, published_wheel)
    manifest = output / "runtime-manifest.json"
    manifest.write_text(json.dumps({"version": version, "distribution": "windows-x64-portable-onedir", "language": "en",
        "python": sys.version.split()[0], "dependencies": {name: importlib.metadata.version(name)
            for name in (*RUNTIME_TOOLS, *FREEZER_TOOLS)}, "runtime_bytes": sum(path.stat().st_size for path in runtime.values()),
        "runtime_files": len(runtime), "license_files": licenses,
        "runtime_hashes": {name: shared.sha256(path) for name, path in runtime.items()},
        "source_hashes": {name: shared.sha256(path) for name, path in sources.items()}}, ensure_ascii=False, indent=2), encoding="utf-8")
    checksums = output / "SHA256SUMS"
    shared.write_checksums(checksums, [archive, published_wheel, manifest])
    return archive, published_wheel, manifest, checksums


def main(argv=None):
    parser = argparse.ArgumentParser(description="Build a self-contained course downloader; never access school accounts")
    parser.add_argument("--output", type=Path, default=ROOT / "dist/course-sync-v0.3.2")
    args = parser.parse_args(argv)
    try:
        for path in build_portable(ROOT, args.output):
            print(path)
        return 0
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        print(f"Portable build failed ({type(error).__name__}). Check .local/portable-build/ diagnostics and pinned tools.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
