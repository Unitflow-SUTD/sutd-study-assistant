"""Build the internal trial wheel and source starter without copying runtime data.

The build never installs tools or contacts an index. Prepare requirements-build.lock
explicitly first. PEP 517 backend: https://setuptools.pypa.io/en/latest/build_meta.html
"""

from __future__ import annotations

import argparse
from email.parser import BytesParser
import hashlib
import importlib.metadata
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import zipfile


ROOT = Path(__file__).resolve().parents[1]
BUILD_TOOLS = {"setuptools": "80.9.0"}
REQUIRED_FILES = (
    "启动.cmd", "使用说明.md", "TESTING.zh-CN.md", "CHANGELOG.md", "tools/start-course-sync.ps1", "tools/setup-course-sync.ps1",
    "tools/legacy/setup-course-sync.cmd", "tools/legacy/start-course-sync.cmd",
    "tools/legacy/run-course-sync.cmd", "tools/legacy/watch-course-sync.cmd", "services/backend/pyproject.toml",
    "services/backend/requirements.lock", "services/backend/requirements-build.lock",
    "services/backend/README.md",
)
OPTIONAL_FILES = ("tools/package-course-sync.py", "services/backend/examples/course_sync.py", "USER_GUIDE.md", "TESTING.en.md", "CHANGELOG.en.md")
BLOCKED_DIRS = {"__pycache__", "browser-profile", "cache", "state", "data", "downloads", "build", "dist", "venv", "课程资料", "course materials", ".unitflow"}
SENSITIVE = re.compile(r"credentials?|cookies?|storage_state|password|secrets?|tokens?", re.IGNORECASE)


def _checked_file(root: Path, path: Path) -> Path:
    relative = path.relative_to(root)
    if not path.is_file() or not path.resolve().is_relative_to(root.resolve()):
        raise ValueError(f"Invalid source file: {relative.as_posix()}")
    for part in (path, *path.parents):
        if part == root.parent:
            break
        if part.is_symlink() or part.is_junction():
            raise ValueError(f"Source links are not allowed: {relative.as_posix()}")
    return path


def collect_sources(root: Path) -> dict[str, Path]:
    """Only explicit support files and Python files below the package are eligible."""
    result = {}
    for name in REQUIRED_FILES:
        path = root / name
        if not path.is_file():
            raise ValueError(f"Missing release input: {name}")
        result[name] = _checked_file(root, path)
    for name in OPTIONAL_FILES:
        if (root / name).is_file():
            result[name] = _checked_file(root, root / name)
    package = root / "services/backend/unitflow"
    if not (package / "__init__.py").is_file():
        raise ValueError("Missing unitflow package")
    for directory, directories, files in os.walk(package, followlinks=False):
        base = Path(directory)
        for name in list(directories):
            child = base / name
            if child.is_symlink() or child.is_junction():
                raise ValueError("Source directory links are not allowed")
            if name.startswith(".") or name.casefold() in BLOCKED_DIRS or name.endswith(".egg-info"):
                directories.remove(name)
        for name in files:
            if not name.endswith(".py"):
                continue
            path = _checked_file(root, base / name)
            relative = path.relative_to(root).as_posix()
            if SENSITIVE.search(name):
                raise ValueError(f"Potentially sensitive source filename: {relative}")
            result[relative] = path
    return dict(sorted(result.items()))


def check_build_tools(version=importlib.metadata.version) -> None:
    for name, required in BUILD_TOOLS.items():
        try:
            actual = version(name)
        except (importlib.metadata.PackageNotFoundError, LookupError):
            actual = None
        if actual != required:
            raise RuntimeError(
                f"Build needs installed {name}=={required}; prepare "
                "services/backend/requirements-build.lock with hash verification first. "
                "This builder never downloads build tools."
            )


def sha256(path: Path) -> str:
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def write_checksums(path: Path, files: list[Path]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(f"{sha256(item)}  {item.name}\n" for item in sorted(files)), encoding="ascii")


def write_bundle(path: Path, sources: dict[str, Path], folder: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for relative, source in sorted(sources.items()):
            archive.write(source, f"{folder}/{relative}")


def verify_wheel(path: Path, version: str) -> None:
    metadata_root = f"unitflow_backend-{version}.dist-info/"
    allowed_metadata = {"METADATA", "WHEEL", "RECORD", "entry_points.txt", "top_level.txt"}
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        for name in names:
            member = PurePosixPath(name)
            if member.is_absolute() or ".." in member.parts or "\\" in name:
                raise ValueError("Unsafe wheel member path")
            if name.startswith("unitflow/"):
                if (member.suffix != ".py" or SENSITIVE.search(member.name)
                        or any(part.startswith(".") or part.casefold() in BLOCKED_DIRS for part in member.parts)):
                    raise ValueError("Private or unexpected wheel member")
            elif not (name.startswith(metadata_root) and name[len(metadata_root):] in allowed_metadata):
                raise ValueError("Unexpected wheel member")
        required = {"unitflow/__init__.py", metadata_root + "METADATA", metadata_root + "entry_points.txt"}
        if not required.issubset(names):
            raise ValueError("Wheel is missing public entry points or package metadata")
        metadata = BytesParser().parsebytes(archive.read(metadata_root + "METADATA"))
        if metadata["Name"] != "unitflow-backend" or metadata["Version"] != version:
            raise ValueError("Wheel name/version does not match this project")


def build_release(root: Path, output: Path) -> tuple[Path, Path, Path]:
    root, output = root.resolve(), output.resolve()
    if not any(output.is_relative_to(root / allowed) for allowed in ("dist", ".local")):
        raise ValueError("Release output must be inside this workspace's dist/ or .local/")
    check_build_tools()
    sources = collect_sources(root)
    config = tomllib.loads((root / "services/backend/pyproject.toml").read_text(encoding="utf-8"))
    version = config["project"]["version"]
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("This trial builder requires a numeric major.minor.patch version")
    expected_tools = [f"{name}=={value}" for name, value in BUILD_TOOLS.items()]
    if config["build-system"]["requires"] != expected_tools:
        raise ValueError("pyproject build requirements do not match the controlled build tools")
    scratch = root / ".local" / "package-build"
    scratch.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch) as temporary:
        stage = Path(temporary)
        for relative, source in sources.items():
            target = stage / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
        wheels = stage / "services/backend/wheels"
        wheels.mkdir()
        environment = dict(os.environ, PYTHONUTF8="1", TEMP=str(stage), TMP=str(stage))
        command = [sys.executable, "-I", "-X", "utf8", "-c",
                   "import sys; from setuptools.build_meta import build_wheel; build_wheel(sys.argv[1])", str(wheels)]
        subprocess.run(command, cwd=stage / "services/backend", env=environment, check=True,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        built = list(wheels.glob("*.whl"))
        if len(built) != 1:
            raise RuntimeError("The controlled build did not produce exactly one wheel")
        wheel = built[0]
        verify_wheel(wheel, version)
        write_checksums(wheels / "SHA256SUMS", [wheel])
        output.mkdir(parents=True, exist_ok=True)
        published_wheel = output / wheel.name
        shutil.copyfile(wheel, published_wheel)
        # Re-read from staged files: build products and runtime trees are never included.
        bundle_sources = {name: stage / name for name in sources}
        bundle_sources[f"services/backend/wheels/{wheel.name}"] = wheel
        bundle_sources["services/backend/wheels/SHA256SUMS"] = wheels / "SHA256SUMS"
        bundle = output / f"Unitflow-course-sync-{version}-windows-starter.zip"
        write_bundle(bundle, bundle_sources, f"Unitflow-course-sync-{version}")
        checksums = output / "SHA256SUMS"
        write_checksums(checksums, [published_wheel, bundle])
        return published_wheel, bundle, checksums


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Build an internal Unitflow trial release; never publish or access school pages.")
    parser.add_argument("--output", type=Path, default=ROOT / "dist")
    args = parser.parse_args(argv)
    try:
        for artifact in build_release(ROOT, args.output):
            print(artifact)
        return 0
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as error:
        print(f"Packaging failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
