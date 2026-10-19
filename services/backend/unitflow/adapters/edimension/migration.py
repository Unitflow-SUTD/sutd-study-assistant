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
            raise _failure("UNSAFE_PATH", "迁移路径经过链接或目录联接，已停止。")


def _contained(value, root, *, file=False):
    path = Path(value)
    _no_links(path)
    resolved = path.resolve()
    if (not path.is_absolute() or not path.is_relative_to(root)
            or not resolved.is_relative_to(root) or resolved == root):
        raise _failure("UNSAFE_PATH", "迁移文件超出已选择的资料目录，已停止。")
    if path.exists() and file and not path.is_file():
        raise _failure("UNSAFE_PATH", "迁移记录指向非普通文件，已停止。")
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
        raise _failure("MIGRATION_SOURCE_CHANGED", "复制期间原文件发生变化，已停止并保留原件。")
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
            raise _failure("MIGRATION_CONFLICT", "新旧分类路径存在不同内容，已保留两处文件并停止。")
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
                raise _failure("MIGRATION_CONFLICT", "迁移目标出现不同内容，已保留原件并停止。") from None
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
            raise _failure("MIGRATION_UNREGISTERED", "旧分类路径未登记为当前附件，已停止。")
        for field in ("course_id", "content_id", "attachment_id"):
            if entry.get(field) and entry[field] != getattr(item.attachment, field):
                raise _failure("MIGRATION_UNREGISTERED", "本地迁移记录对应其他附件来源，已停止。")
        registered = _contained(entry.get("local_path", ""), settings.output_dir, file=True)
        if _key(registered) == _key(destination):
            if not destination.is_file():
                raise _failure("MIGRATION_SOURCE_MISSING", "已迁移的目标文件不在原位，请重新预览后再同步。")
            # Auth recovery and request gates may prepare the same frozen item
            # again. Its old backup must never overwrite edits at the new path.
            return
        if _key(registered) != _key(source):
            raise _failure("MIGRATION_UNREGISTERED", "旧分类路径未登记为当前附件，已停止。")
        if not source.is_file():
            raise _failure("MIGRATION_SOURCE_MISSING", "原分类文件已不存在，请重新预览后再同步。")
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
        raise _failure("MIGRATION_FAILED", "分类迁移未完成，原文件和原同步记录已保留。") from None


def _empty_target(directory):
    _no_links(directory)
    if not directory.exists():
        return
    if not directory.is_dir():
        raise _failure("MIGRATION_TARGET_NOT_EMPTY", "导入目标已存在资料，请选择空目录。")
    for child in directory.iterdir():
        _no_links(child)
        if child.name == ".unitflow-sync.lock" and child.is_file():
            continue
        if child.name == "scan-runner" and child.is_dir():
            remaining = list(child.iterdir())
            if all(node.name == ".unitflow-sync.lock" and node.is_file() and not node.is_symlink()
                   for node in remaining):
                continue
        raise _failure("MIGRATION_TARGET_NOT_EMPTY", "导入目标已有资料或配置，已停止，原数据保持不变。")


def _opaque_copy(source, target):
    """Copy only the explicitly selected Unitflow-owned profile, without parsing."""
    _no_links(source)
    if source.is_dir():
        target.mkdir(parents=True, exist_ok=True)
        return sum(_opaque_copy(child, target / child.name) for child in source.iterdir())
    if not source.is_file():
        raise _failure("UNSAFE_PATH", "旧私有目录包含非普通文件，已停止。")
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
            raise _failure("MIGRATION_TARGET_NOT_EMPTY", "导入目标出现新文件，已停止以保留原数据。")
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
        raise _failure("MIGRATION_SOURCE_INVALID", "所选目录没有可识别的 Unitflow 配置或清单。")
    job = None
    if config_path.is_file():
        raw_job = json.loads(config_path.read_text(encoding="utf-8"))
        if not isinstance(raw_job, dict) or not isinstance(raw_job.get("outputDir"), str):
            raise _failure("MIGRATION_SOURCE_INVALID", "旧同步配置不能确认资料目录，已停止。")
        # Check the original spelling before SyncJob resolves aliases/junctions.
        _no_links(Path(raw_job["outputDir"]))
        job = SyncJob.load(config_path)
    manifest = Manifest(manifest_path)
    if job is None:
        entries = tuple(manifest.data["entries"].values())
        roots = {entry.get("output_root") for entry in entries if isinstance(entry.get("output_root"), str)}
        course_ids = {entry.get("course_id") for entry in entries if isinstance(entry.get("course_id"), str)}
        if not entries or len(roots) != 1 or not course_ids or not all(entry.get("course_id") for entry in entries):
            raise _failure("MIGRATION_SOURCE_INVALID", "旧清单缺少明确的 Unitflow 课程或资料目录，请勿猜测导入。")
        output = Path(next(iter(roots)))
        if not output.is_absolute():
            raise _failure("MIGRATION_SOURCE_INVALID", "旧资料目录必须是明确的绝对路径。")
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
            raise _failure("MIGRATION_SOURCE_INVALID", "请明确选择已有的 Unitflow 私有目录。")
        source = source.resolve()
        if not (source / "sync-job.json").exists() and not (source / "manifest.json").exists():
            raise _failure("MIGRATION_SOURCE_INVALID", "所选目录没有可识别的 Unitflow 配置或清单。")
        for target in (settings.data_dir, settings.output_dir):
            if target.is_relative_to(source) or source.is_relative_to(target):
                raise _failure("MIGRATION_OVERLAP", "新旧私有目录或资料目录不能互相包含。")
            _empty_target(target)
        with ExitStack() as locks:
            locks.enter_context(DirectoryLock(source))
            locks.enter_context(DirectoryLock(source / "scan-runner"))
            job, original = _legacy_metadata(source)
            old_output = job.output_dir
            if source.is_relative_to(old_output) or old_output.is_relative_to(source):
                raise _failure("MIGRATION_OVERLAP", "旧私有目录与旧资料目录不能互相包含，已停止。")
            for target in (settings.data_dir, settings.output_dir):
                if target.is_relative_to(old_output) or old_output.is_relative_to(target):
                    raise _failure("MIGRATION_OVERLAP", "新旧资料目录不能互相包含，已停止。")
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
                        raise _failure("UNSAFE_PATH", "旧清单包含其他资料目录，已停止，未扩大导入范围。")
                    for field in ("local_path", "conflict_path", "previous_path"):
                        value = entry.get(field)
                        if not value:
                            continue
                        path = _contained(value, old_output, file=True)
                        relative = path.relative_to(old_output)
                        key = _key(relative)
                        if field == "local_path":
                            if key in local_owners and local_owners[key] != url:
                                raise _failure("MIGRATION_CONFLICT", "不同附件登记了同一个本地文件，已停止。")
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
        raise _failure("MIGRATION_FAILED", "导入未完成，旧目录保持不变；请检查目标目录后再明确重试。") from None
