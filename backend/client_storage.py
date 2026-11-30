"""Durable school client settings and preflight checks for the material directory."""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime
from pathlib import Path
import tempfile

from . import bootstrap  # noqa: F401
from unitflow.adapters.edimension.models import SyncError
from unitflow.adapters.edimension.session import DirectoryLock


class DownloadFolderError(ValueError):
    pass


SCAN_INTERVALS = (1440, 4320, 10080)


def check_download_folder(directory: Path) -> None:
    try:
        with DirectoryLock(directory):
            # Being able to open an old lock does not imply new files can be created.
            with tempfile.NamedTemporaryFile(dir=directory, prefix=".unitflow-layout-", suffix=".tmp"):
                pass
    except SyncError as error:
        raise DownloadFolderError("资料保存位置正被其他任务使用。请等任务结束，或更改资料保存位置。") from error
    except OSError as error:
        raise DownloadFolderError("无法写入资料保存位置。请确认磁盘已连接、目录和同步锁可写，或更换文件夹。") from error


def _decode_state(raw: bytes) -> dict:
    saved = json.loads(raw)
    if not isinstance(saved, dict):
        raise ValueError("Invalid client settings")
    for key in ("account", "pendingAccount", "authRoot", "outputDir"):
        value = saved.get(key)
        if value is None or value == "":
            saved.pop(key, None)
        elif not isinstance(value, str):
            raise ValueError("Invalid client setting: " + key)
        elif key in ("outputDir", "authRoot") and not Path(value).is_absolute():
            raise ValueError("Invalid directory in client settings")
    interval = saved.get("intervalMinutes", 1440)
    if type(interval) is not int or not (1 <= interval <= 1440 or interval in SCAN_INTERVALS):
        raise ValueError("Invalid scan interval")
    for key in ("autoScan", "autoScanPaused"):
        if key in saved and type(saved[key]) is not bool:
            raise ValueError("Invalid scan setting: " + key)
    anchor = saved.get("scanScheduleAnchor")
    if anchor is not None and (not isinstance(anchor, str) or datetime.fromisoformat(anchor).tzinfo is None):
        raise ValueError("Invalid scan schedule timestamp")
    for key in ("courses", "selectedCourseIds", "disabledPasswordAccounts", "history"):
        if key in saved and not isinstance(saved[key], list):
            raise ValueError("Invalid client setting: " + key)
    if any(not isinstance(row, dict) or not isinstance(row.get("id"), str) or not isinstance(row.get("name"), str)
           for row in saved.get("courses", [])):
        raise ValueError("Invalid course list")
    for key in ("selectedCourseIds", "disabledPasswordAccounts"):
        if any(not isinstance(item, str) for item in saved.get(key, [])):
            raise ValueError("Invalid client list: " + key)
    if any(not isinstance(row, dict) or not {"time", "mode", "status", "summary"} <= row.keys()
           or not isinstance(row["summary"], dict) for row in saved.get("history", [])):
        raise ValueError("Invalid scan history")
    return saved


def read_client_state(path: Path) -> tuple[dict, str]:
    try:
        return _decode_state(path.read_bytes()), ""
    except FileNotFoundError:
        primary_missing = True
    except (ValueError, OSError):
        primary_missing = False
    try:
        return _decode_state(path.with_suffix(".json.bak").read_bytes()), "已从上一次可用的备份恢复学校设置。请核对课程选择和资料保存位置。"
    except FileNotFoundError:
        if primary_missing:
            return {}, ""
    except (ValueError, OSError):
        pass
    return {}, "无法读取原学校设置，已使用默认设置启动。原资料和绑定仍保存在本机。"


def _atomic_write(path: Path, content: bytes) -> None:
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".client-", suffix=".tmp", delete=False) as file:
            temporary = Path(file.name)
            file.write(content)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def write_client_state(path: Path, saved: dict) -> None:
    content = json.dumps(saved, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        previous = path.read_bytes()
    except FileNotFoundError:
        previous = None
    if previous is not None:
        try:
            _decode_state(previous)
        except ValueError:
            suffix = hashlib.sha256(previous).hexdigest()[:16]
            damaged = path.with_name(f"client.damaged-{suffix}.json")
            if not damaged.exists():
                _atomic_write(damaged, previous)
        else:
            _atomic_write(path.with_suffix(".json.bak"), previous)
    _atomic_write(path, content)
