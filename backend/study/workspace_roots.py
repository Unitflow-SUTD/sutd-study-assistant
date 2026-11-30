"""Resolve file identities against the folders attached to the active course workspace."""
from dataclasses import dataclass, replace
from collections import Counter
import hashlib
import json
import os
import re
from pathlib import Path

from backend.assistant.materials import PAGE_FORMATS, SUPPORTED, list_materials


# These include browser profiles, credentials, source control and local app state.
PRIVATE_FOLDERS = {".unitflow", ".local", ".git", ".aws", ".ssh", ".codex", ".venv", "__pycache__", "node_modules"}
DEFAULT = "default"


def folder_key(path):
    return os.path.normcase(str(Path(path).resolve()))


def validate_folder(value, data_dir):
    path = Path(value)
    if not path.is_absolute():
        raise ValueError("请选择本机已有的完整资料文件夹路径。")
    path = path.resolve()
    if not path.is_dir():
        raise ValueError("资料文件夹不存在或当前无法访问。")
    if (any(part.casefold() in PRIVATE_FOLDERS - {".local"} for part in path.parts)
            or path.name.casefold() in PRIVATE_FOLDERS or path.is_relative_to(data_dir)
            or data_dir.parent.name == ".unitflow" and path.is_relative_to(data_dir.parent.parent / ".local")):
        raise ValueError("请选择课程资料文件夹，应用数据目录不能作为学习资料。")
    return path


def file_key(root_id, relative):
    return relative if root_id == DEFAULT else f"uf-folder:{root_id}/{relative}"


def school_folders(manifest, root, inventory):
    """Associate a downloaded folder with its school ID even when the planner shortened its name."""
    try:
        entries = json.loads(manifest.read_text(encoding="utf-8"))["entries"]
    except (OSError, ValueError, KeyError, TypeError):
        return {}
    if not isinstance(entries, dict):
        return {}
    owners = {}
    for entry in entries.values():
        if not isinstance(entry, dict) or not all(isinstance(entry.get(k), str) for k in ("output_root", "local_path", "course_id")):
            continue
        local = Path(entry["local_path"])
        if Path(entry["output_root"]) != root or not local.is_relative_to(root):
            continue
        relative = local.relative_to(root)
        file = inventory.files.get(relative.as_posix())
        if file and file["rootId"] == DEFAULT and len(relative.parts) > 1 and entry["course_id"]:
            owners.setdefault(relative.parts[0], set()).add(entry["course_id"])
    return {folder: ids.pop() for folder, ids in owners.items() if len(ids) == 1}


def snapshot_key(source):
    # The colon cannot collide with a real file name on Windows. A replacement
    # edition receives a new location, keeping citations from earlier turns valid.
    return f"uf-rev:{source['hash']}/{source['workspacePath']}"


WEEK_LABEL = re.compile(r"^(?:(?:week|w)[\s_-]*(\d{1,3})(?=$|[\s_.-])|第\s*(\d{1,3})\s*周)", re.I)


def study_week(relative):
    # Downloaded files use week folders. Flat imported courses can identify a week in the filename.
    for component in relative.split("/")[1:]:
        match = WEEK_LABEL.match(component)
        if match:
            return int(match.group(1) or match.group(2))
    return None


@dataclass
class Inventory:
    roots: list
    files: dict
    directories: list
    stamp: str
    course: str | None = None

    def public_library(self):
        return {"root": self.roots[0]["path"], "directories": self.directories,
                "files": [{k: v for k, v in file.items() if k != "stamp"} for file in self.files.values()]}

    def for_course(self, course, week=None):
        files = {key: item for key, item in self.files.items() if item.get("courseKey") == course
                 and (week is None or item.get("week") == week)}
        return replace(self, files=files, course=course)

    def unique_documents(self):
        seen = set()
        root_paths = {r["id"]: Path(r["path"]) for r in self.roots}
        for file in self.files.values():
            if not file["supported"]:
                continue
            # Overlapping attached folders can expose the same file twice.
            identity = folder_key(root_paths[file["rootId"]] / file["sourcePath"])
            if identity not in seen:
                yield file
                seen.add(identity)


def enumerate_workspace(default, attached):
    roots = [{"id": DEFAULT, "name": default.name or str(default), "path": str(default), "isDefault": True}]
    roots.extend({"id": row["id"], "name": Path(row["path"]).name or row["path"],
                  "path": row["path"], "isDefault": False} for row in attached)
    labels = Counter(r["name"].casefold() for r in roots)
    for root in roots:
        if labels[root["name"].casefold()] > 1:
            root["name"] = str(Path(root["path"]).parent.name) + " / " + root["name"]
    files, directories = {}, []
    stamp = hashlib.sha256()
    for root in roots:
        path = Path(root["path"])
        # Reject a mount that was swapped for an unrelated junction after being added.
        root["available"] = path.is_dir() and Path(os.path.realpath(path)) == path
        root["fileCount"] = 0
        stamp.update(f"{root['id']}:{root['available']}\0".encode("utf-8"))
        if not root["available"]:
            continue
        listing = list_materials(path, omit_folders=PRIVATE_FOLDERS, with_stamp=True, with_file_details=True,
                                 formats=SUPPORTED | PAGE_FORMATS)
        directories.extend(file_key(root["id"], item) for item in listing["directories"])
        for item in listing["files"]:
            relative = item["relativePath"]
            key = file_key(root["id"], relative)
            files[key] = {**item, "relativePath": key, "sourcePath": relative,
                          "rootId": root["id"], "rootName": root["name"]}
            week = study_week(relative)
            if week is not None:
                files[key]["week"] = week
            if item["supported"]:
                if "/" in relative:
                    files[key]["courseKey"] = file_key(root["id"], item["courseName"])
                root["fileCount"] += 1
                stamp.update(f"{key}\0{item['stamp']}\0".encode("utf-8"))
    return Inventory(roots, files, directories, stamp.hexdigest())
