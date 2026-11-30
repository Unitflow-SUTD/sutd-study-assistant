"""Plan the prototype's course/week layout without moving files or saving state.

Automatic classifications are recalculated. An explicitly manual classification
may retain its path inside the current output root. Existing ordinary files are
reported as migration sources; the caller owns any later move or copy.
"""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
import re

from . import classify
from .models import ConnectionState, ConnectionStatus, DownloadItem, SyncError
from .util import safe_name, short_hash


TERM_PREFIX_RE = re.compile(r"^\s*\d{4}\s+\w+\s+Term\s*[-–—]\s*", re.IGNORECASE)


def _failure(code, message):
    return SyncError(ConnectionStatus(ConnectionState.UNKNOWN, code, message))


def _path_key(path):
    # Plans target Windows filesystems, including when offline tests run elsewhere.
    return str(path).casefold()


def _course_name(name):
    name = TERM_PREFIX_RE.sub("", name or "")
    return safe_name(name.replace(" : ", " ").replace(":", " "), 65)


def _checked_path(value, root):
    """Reject escaping paths, links/junctions and non-file destinations."""
    try:
        path = Path(value)
        resolved = path.resolve()
        if (not path.is_absolute() or not path.is_relative_to(root)
                or not resolved.is_relative_to(root) or resolved == root):
            raise _failure("UNSAFE_PATH", "The attachment path is outside the material folder. The operation has stopped.")
        for component in (path, *path.parents):
            if component.is_symlink() or (getattr(component, "is_junction", lambda: False)()):
                raise _failure("UNSAFE_PATH", "The attachment path uses a symbolic link or directory junction. The operation has stopped.")
            if component.exists():
                if component == path and not component.is_file():
                    raise _failure("INVALID_DESTINATION", "A folder already uses the attachment's destination name. The operation has stopped.")
                if component != path and not component.is_dir():
                    raise _failure("INVALID_DESTINATION", "A file blocks the attachment's parent folder. The operation has stopped.")
            if component == root:
                break
        return resolved
    except (OSError, RuntimeError, TypeError, ValueError):
        raise _failure("UNSAFE_PATH", "The attachment path could not be verified safely. The operation has stopped.") from None


def _same_root(entry, root):
    value = entry.get("output_root")
    return isinstance(value, str) and _path_key(Path(value)) == _path_key(root)


def _source(ref):
    return ref.course_id, ref.content_id, ref.attachment_id


def _validate_source(ref, entry):
    for field in ("course_id", "content_id", "attachment_id"):
        if entry.get(field) and entry[field] != getattr(ref, field):
            raise _failure("ATTACHMENT_IDENTITY_CONFLICT", "The same attachment URL refers to different sources. The operation has stopped.")


def _manual_label(entry, key, fallback):
    value = entry.get(key)
    return value if isinstance(value, str) and value.strip() else fallback


def plan_downloads(refs, manifest, settings) -> tuple[DownloadItem, ...]:
    """Return deterministic plans; never create, move, delete or save anything.

    Course folders gain a stable ID suffix only when another known course owns
    the same name. Other attachment URLs reserve their recorded destinations.
    Cross-root records are not migration sources and do not carry manual paths
    into the selected root.
    """
    root = settings.output_dir
    refs_by_url = {}
    seen_sources = {}
    for ref in refs:
        if ref.url in refs_by_url and _source(refs_by_url[ref.url]) != _source(ref):
            raise _failure("ATTACHMENT_IDENTITY_CONFLICT", "The same attachment URL refers to different sources. The operation has stopped.")
        if _source(ref) in seen_sources and seen_sources[_source(ref)] != ref.url:
            raise _failure("ATTACHMENT_IDENTITY_CONFLICT", "The same attachment source has different URLs. The operation has stopped.")
        refs_by_url.setdefault(ref.url, ref)
        seen_sources[_source(ref)] = ref.url
        _validate_source(ref, manifest.entry(ref.url) or {})

    course_names = {}
    owners = defaultdict(set)
    for ref in refs_by_url.values():
        name = _course_name(ref.course_name)
        if ref.course_id in course_names and course_names[ref.course_id] != name:
            raise _failure("COURSE_IDENTITY_CONFLICT", "The same course source has different names. The operation has stopped.")
        course_names[ref.course_id] = name
        owners[_path_key(name)].add(ref.course_id)

    reserved = {}
    recorded_paths = {}
    for url, entry in manifest.data["entries"].items():
        if not _same_root(entry, root) or not entry.get("local_path"):
            continue
        previous = _checked_path(entry["local_path"], root)
        key = _path_key(previous)
        if key in reserved and reserved[key] != url:
            raise _failure("PATH_COLLISION", "Different attachments are registered to the same local path. The operation has stopped.")
        reserved[key] = url
        recorded_paths[url] = previous
        ref = refs_by_url.get(url)
        course_id = entry.get("course_id") or (ref.course_id if ref else f"unknown:{url}")
        if isinstance(entry.get("course"), str) and entry["course"].strip():
            owners[_path_key(_course_name(entry["course"]))].add(course_id)
        parts = previous.relative_to(root).parts
        if len(parts) > 1:
            owners[_path_key(parts[0])].add(course_id)

    course_folders = {}
    for course_id, name in sorted(course_names.items()):
        folder = name
        if owners[_path_key(name)] - {course_id}:
            folder = f"{name} [{short_hash(course_id, 8)}]"
        if owners[_path_key(folder)] - {course_id}:
            raise _failure("COURSE_FOLDER_COLLISION", "Course folder names conflict. The operation stopped to preserve source identity.")
        owners[_path_key(folder)].add(course_id)
        course_folders[course_id] = folder

    cfg = settings.classification_config()
    cfg["_week_patterns"] = [re.compile(pattern, re.IGNORECASE) for pattern in cfg["week_patterns"]]
    planned = []
    for ref in sorted(refs_by_url.values(), key=lambda item: (*_source(item), item.url)):
        week = safe_name(classify.week_folder(ref.context, ref.title, ref.name, cfg), 60)
        kind = safe_name(classify.item_type(ref.context, ref.title, ref.name, cfg, ref.hint), 35)
        entry = manifest.entry(ref.url) or {}
        previous = recorded_paths.get(ref.url)
        manual = entry.get("classification_source") == "manual" and previous is not None
        if manual:
            destination = previous
            week = _manual_label(entry, "week", week)
            kind = _manual_label(entry, "type", kind)
        else:
            parent = root / course_folders[ref.course_id] / week
            if settings.include_type_directory:
                parent /= kind
            filename = safe_name(ref.name, 100)
            destination = parent / filename
            key = _path_key(destination)
            if key in reserved and reserved[key] != ref.url:
                name = Path(filename)
                destination = parent / f"{name.stem}_{short_hash(ref.url, 12)}{name.suffix}"
        destination = _checked_path(destination, root)
        key = _path_key(destination)
        if key in reserved and reserved[key] != ref.url:
            raise _failure("PATH_COLLISION", "Attachment destination paths conflict. The operation stopped to protect existing files.")
        reserved[key] = ref.url
        previous_destination = None
        if previous is not None and _path_key(previous) != key and previous.is_file():
            previous_destination = previous
        planned.append(DownloadItem(ref, destination, week, kind,
                                    previous_destination=previous_destination))
    return tuple(planned)
