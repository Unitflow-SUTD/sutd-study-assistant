"""Explicit local copies for layout changes and legacy Unitflow imports.

Original files and old private state are retained as backups. Authentication
files are copied opaquely, never parsed, and no browser or school request runs.
Only manifest-registered materials inside the saved job's output root qualify.
"""

from __future__ import annotations

from contextlib import ExitStack
from copy import deepcopy
from dataclasses import replace
import json
import os
from pathlib import Path
import shutil
import tempfile

from .downloader import file_hash
from .manifest import Manifest
from .models import ConnectionState, ConnectionStatus, SyncError
from .session import DirectoryLock


def _failure(code, message):
    return SyncError(ConnectionStatus(ConnectionState.UNKNOWN, code, message))


def _key(path):
    return str(path).casefold()


def _no_links(path):
    for node in (path, *path.parents):
        if node.is_symlink() or getattr(node, "is_junction", lambda: False)():
            raise _failure("UNSAFE_PATH", "The migration path uses a link or directory junction. The operation has stopped.")


def _contained(value, root, *, file=False):
    path = Path(value)
    _no_links(path)
    resolved = path.resolve()
    if (not path.is_absolute() or not path.is_relative_to(root)
            or not resolved.is_relative_to(root) or resolved == root):
        raise _failure("UNSAFE_PATH", "A migration file is outside the selected material folder. The operation has stopped.")
    if path.exists() and file and not path.is_file():
        raise _failure("UNSAFE_PATH", "A migration record points to a non-regular file. The operation has stopped.")
    return resolved


def _copy_verified(source, target):
    """Copy a stable ordinary material file, checking its actual current hash."""
    _no_links(source)
    digest = file_hash(source)
    target.parent.mkdir(parents=True, exist_ok=True)
    _no_links(target)
    shutil.copyfile(source, target)
    # Windows _commit/fsync requires a writable descriptor.
    with target.open("rb+") as handle:
        os.fsync(handle.fileno())
    _no_links(source)
    if file_hash(source) != digest or file_hash(target) != digest:
        raise _failure("MIGRATION_SOURCE_CHANGED", "The source file changed while being copied. The operation stopped and the original was kept.")
    return digest


def _publish_exclusive(source, destination):
    if os.name == "nt":
        # Windows rename refuses an existing target; no hardlink permission needed.
        source.rename(destination)
    else:
        os.link(source, destination)


def _publish_copy(source, destination):
    """Publish a completed copy exclusively; never replace a user file."""
    digest = file_hash(source)
    if destination.exists():
        if file_hash(destination) != digest:
            raise _failure("MIGRATION_CONFLICT", "The old and new classification paths contain different files. Both were kept and the operation stopped.")
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    _no_links(destination)
    descriptor, name = tempfile.mkstemp(prefix=".unitflow-layout-", suffix=".tmp", dir=destination.parent)
    os.close(descriptor)
    temporary = Path(name)
    try:
        _copy_verified(source, temporary)
        try:
            _publish_exclusive(temporary, destination)
        except FileExistsError:
            _no_links(destination)
            if not destination.is_file() or file_hash(destination) != digest:
                raise _failure("MIGRATION_CONFLICT", "Different content appeared at the migration destination. The original was kept and the operation stopped.") from None
    finally:
        temporary.unlink(missing_ok=True)


def relocate_planned_file(item, manifest, settings) -> None:
    """Copy an old automatic layout into the planned path, keeping the old file.

    The old manifest SHA remains the trusted server baseline. A local edit is
    copied as an edit, so the following download still detects that conflict.
    """
    if item.previous_destination is None:
        return
    try:
        source = _contained(item.previous_destination, settings.output_dir, file=True)
        destination = _contained(item.destination, settings.output_dir, file=True)
        entry = manifest.entry(item.attachment.url)
        if not entry or _key(entry.get("output_root", "")) != _key(settings.output_dir):
            raise _failure("MIGRATION_UNREGISTERED", "The old classification path is not registered to this attachment. The operation has stopped.")
        for field in ("course_id", "content_id", "attachment_id"):
            if entry.get(field) and entry[field] != getattr(item.attachment, field):
                raise _failure("MIGRATION_UNREGISTERED", "The local migration record belongs to a different attachment source. The operation has stopped.")
        registered = _contained(entry.get("local_path", ""), settings.output_dir, file=True)
        if _key(registered) == _key(destination):
            if not destination.is_file():
                raise _failure("MIGRATION_SOURCE_MISSING", "The migrated file is no longer at its recorded destination. Preview again before syncing.")
            # Auth recovery and request gates may prepare the same frozen item
            # again. Its old backup must never overwrite edits at the new path.
            return
        if _key(registered) != _key(source):
            raise _failure("MIGRATION_UNREGISTERED", "The old classification path is not registered to this attachment. The operation has stopped.")
        if not source.is_file():
            raise _failure("MIGRATION_SOURCE_MISSING", "The original classified file no longer exists. Preview again before syncing.")
        previous_entry = deepcopy(entry)
        _publish_copy(source, destination)
        manifest.record(item.attachment.url, local_path=str(destination), output_root=str(settings.output_dir),
                        week=item.week, type=item.item_type, layout_version=2,
                        classification_source="manual" if entry.get("classification_source") == "manual" else "auto")
        try:
            manifest.save()
        except Exception:
            manifest.data["entries"][item.attachment.url] = previous_entry
            raise
    except SyncError:
        raise
    except (OSError, ValueError, TypeError):
        raise _failure("MIGRATION_FAILED", "Classification migration did not finish. Original files and sync records were kept.") from None


def _empty_target(directory):
    _no_links(directory)
    if not directory.exists():
        return
    if not directory.is_dir():
        raise _failure("MIGRATION_TARGET_NOT_EMPTY", "The import destination already contains materials. Choose an empty folder.")
    for child in directory.iterdir():
        _no_links(child)
        if child.name == ".unitflow-sync.lock" and child.is_file():
            continue
        if child.name == "scan-runner" and child.is_dir():
            remaining = list(child.iterdir())
            if all(node.name == ".unitflow-sync.lock" and node.is_file() and not node.is_symlink()
                   for node in remaining):
                continue
        raise _failure("MIGRATION_TARGET_NOT_EMPTY", "The import destination already contains materials or configuration. The operation stopped and existing data was kept.")


def _opaque_copy(source, target):
    """Copy only the explicitly selected Unitflow-owned profile, without parsing."""
    _no_links(source)
    if source.is_dir():
        target.mkdir(parents=True, exist_ok=True)
        return sum(_opaque_copy(child, target / child.name) for child in source.iterdir())
    if not source.is_file():
        raise _failure("UNSAFE_PATH", "The old private folder contains a non-regular file. The operation has stopped.")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    return 1


def _publish_tree(staging, target, published):
    # A saved job is the final item, after materials, profile and manifest exist.
    priority = {"manifest.json": 1, "sync-job.json": 2}
    for child in sorted(staging.iterdir(), key=lambda node: (priority.get(node.name, 0), node.name)):
        destination = target / child.name
        _no_links(destination)
        if destination.exists():
            raise _failure("MIGRATION_TARGET_NOT_EMPTY", "A new file appeared at the import destination. The operation stopped to keep existing data.")
        if child.is_dir():
            child.rename(destination)
        else:
            _publish_exclusive(child, destination)
        published.append((destination, target))


def _rollback(published):
    for path, root in reversed(published):
        try:
            _contained(path, root)
            if path.is_dir():
                # Only a newly published staging subtree is eligible for cleanup.
                shutil.rmtree(path)
            else:
                path.unlink(missing_ok=True)
        except (OSError, SyncError):
            pass  # Never delete outside an owned new subtree to force rollback.


def _legacy_metadata(source):
    # Local import avoids jobs -> service -> migration import cycles.
    from .jobs import SyncJob

    config_path = source / "sync-job.json"
    manifest_path = source / "manifest.json"
    _no_links(config_path)
    _no_links(manifest_path)
    if not config_path.is_file() and not manifest_path.is_file():
        raise _failure("MIGRATION_SOURCE_INVALID", "The selected folder has no recognised Unitflow configuration or manifest.")
    job = None
    if config_path.is_file():
        raw_job = json.loads(config_path.read_text(encoding="utf-8"))
        if not isinstance(raw_job, dict) or not isinstance(raw_job.get("outputDir"), str):
            raise _failure("MIGRATION_SOURCE_INVALID", "The old sync configuration does not identify the material folder. The operation has stopped.")
        # Check the original spelling before SyncJob resolves aliases/junctions.
        _no_links(Path(raw_job["outputDir"]))
        job = SyncJob.load(config_path)
    manifest = Manifest(manifest_path)
    if job is None:
        entries = tuple(manifest.data["entries"].values())
        roots = {entry.get("output_root") for entry in entries if isinstance(entry.get("output_root"), str)}
        course_ids = {entry.get("course_id") for entry in entries if isinstance(entry.get("course_id"), str)}
        if not entries or len(roots) != 1 or not course_ids or not all(entry.get("course_id") for entry in entries):
            raise _failure("MIGRATION_SOURCE_INVALID", "The old manifest does not identify Unitflow courses or a material folder. Confirm the source before importing.")
        output = Path(next(iter(roots)))
        if not output.is_absolute():
            raise _failure("MIGRATION_SOURCE_INVALID", "The old material folder must be specified as an absolute path.")
        _no_links(output)
        job = SyncJob(tuple(sorted(course_ids)), output)
    _no_links(job.output_dir)
    return job, manifest


def import_legacy(settings, source_data_dir) -> dict:
    """Explicitly import a verified old Unitflow directory into empty targets.

    Files stage first. Publication is exclusive and rolls back newly published
    trees on ordinary failures. No source file is removed. An interrupted import
    never resumes itself or triggers authentication; a nonempty target is refused.
    """
    published = []
    try:
        source = Path(source_data_dir).expanduser()
        _no_links(source)
        if not source.is_absolute() or not source.is_dir():
            raise _failure("MIGRATION_SOURCE_INVALID", "Explicitly select an existing Unitflow private folder.")
        source = source.resolve()
        if not (source / "sync-job.json").exists() and not (source / "manifest.json").exists():
            raise _failure("MIGRATION_SOURCE_INVALID", "The selected folder has no recognised Unitflow configuration or manifest.")
        for target in (settings.data_dir, settings.output_dir):
            if target.is_relative_to(source) or source.is_relative_to(target):
                raise _failure("MIGRATION_OVERLAP", "The old and new private or material folders must not contain one another.")
            _empty_target(target)
        with ExitStack() as locks:
            locks.enter_context(DirectoryLock(source))
            locks.enter_context(DirectoryLock(source / "scan-runner"))
            job, original = _legacy_metadata(source)
            old_output = job.output_dir
            if source.is_relative_to(old_output) or old_output.is_relative_to(source):
                raise _failure("MIGRATION_OVERLAP", "The old private and material folders must not contain one another. The operation has stopped.")
            for target in (settings.data_dir, settings.output_dir):
                if target.is_relative_to(old_output) or old_output.is_relative_to(target):
                    raise _failure("MIGRATION_OVERLAP", "The old and new material folders must not contain one another. The operation has stopped.")
            if old_output.exists():
                locks.enter_context(DirectoryLock(old_output))
            locks.enter_context(DirectoryLock(settings.data_dir))
            locks.enter_context(DirectoryLock(settings.data_dir / "scan-runner"))
            locks.enter_context(DirectoryLock(settings.output_dir))
            _empty_target(settings.data_dir)
            _empty_target(settings.output_dir)
            settings.data_dir.parent.mkdir(parents=True, exist_ok=True)
            settings.output_dir.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(prefix=".unitflow-import-", dir=settings.data_dir.parent) as private_temp, \
                    tempfile.TemporaryDirectory(prefix=".unitflow-import-", dir=settings.output_dir.parent) as materials_temp:
                staged_private, staged_materials = Path(private_temp), Path(materials_temp)
                migrated = Manifest(staged_private / "manifest.json")
                migrated.data = deepcopy(original.data)
                copies = {}
                local_owners = {}
                missing = 0
                for url, entry in migrated.data["entries"].items():
                    if entry.get("output_root") and _key(entry["output_root"]) != _key(old_output):
                        raise _failure("UNSAFE_PATH", "The old manifest includes a different material folder. The operation stopped without expanding the import scope.")
                    for field in ("local_path", "conflict_path", "previous_path"):
                        value = entry.get(field)
                        if not value:
                            continue
                        path = _contained(value, old_output, file=True)
                        relative = path.relative_to(old_output)
                        key = _key(relative)
                        if field == "local_path":
                            if key in local_owners and local_owners[key] != url:
                                raise _failure("MIGRATION_CONFLICT", "Different attachments are registered to the same local file. The operation has stopped.")
                            local_owners[key] = url
                        entry[field] = str(settings.output_dir / relative)
                        if path.is_file():
                            copies[key] = (path, staged_materials / relative)
                        else:
                            missing += 1
                    entry["output_root"] = str(settings.output_dir)
                for path, target in copies.values():
                    _copy_verified(path, target)
                private_files = 0
                for name in ("browser-profile", "storage_state.json"):
                    path = source / name
                    if path.exists() or path.is_symlink():
                        private_files += _opaque_copy(path, staged_private / name)
                migrated.save()
                migrated.export_csv(staged_private / "manifest.csv")
                replace(job, output_dir=settings.output_dir).save(staged_private / "sync-job.json")
                try:
                    _publish_tree(staged_materials, settings.output_dir, published)
                    _publish_tree(staged_private, settings.data_dir, published)
                except BaseException:
                    # Keep target ownership locks during cleanup of this attempt.
                    _rollback(published)
                    published.clear()
                    raise
                return {"status": "IMPORTED", "files_copied": len(copies), "private_files_copied": private_files,
                        "entries": len(migrated.data["entries"]), "missing_files": missing}
    except SyncError:
        _rollback(published)
        raise
    except (OSError, ValueError, TypeError):
        _rollback(published)
        raise _failure("MIGRATION_FAILED", "Import did not finish. The old folder was kept unchanged. Check the destination folder before explicitly retrying.") from None
