"""从本机 edimension-sync 的公开源码适配的下载清单。

只使用调用方指定的 Unitflow 路径，不读取原工具的运行数据。
使用固定附件 API URL 标识附件，不向不同 URL 继承本地基线。

保留 SHA-256 基线与 HTTP 验证器；JSON 和 CSV 都用临时文件原子替换。
"""

from __future__ import annotations

import csv
import json
import os
import tempfile
from datetime import datetime
from pathlib import Path

CSV_COLUMNS = [
    "course", "week", "type", "filename",
    "local_path", "url", "size", "size_bytes", "status", "saved_at", "checked_at",
    "sha256", "etag", "last_modified", "source_name", "title", "kind",
    "conflict_path", "previous_path", "error",
]


class Manifest:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.data = {"version": 1, "entries": {}, "runs": []}
        if self.path.exists():
            try:
                loaded = json.loads(self.path.read_text(encoding="utf-8"))
                if not isinstance(loaded, dict) or not isinstance(loaded.get("entries"), dict):
                    raise ValueError("entries must be an object")
                if not isinstance(loaded.get("runs", []), list):
                    raise ValueError("runs must be a list")
                if any(not isinstance(item, dict) for item in loaded["entries"].values()):
                    raise ValueError("manifest entries must be objects")
                self.data.update(loaded)
            except Exception as exc:
                raise ValueError(f"The manifest could not be read. Sync stopped and the original file was kept: {exc}") from exc
        self.data.setdefault("version", 1)
        self.data.setdefault("entries", {})
        self.data.setdefault("runs", [])

    def entry(self, url: str) -> dict | None:
        return self.data["entries"].get(url)

    def baseline(self, url: str, local_path: str) -> dict:
        record = self.entry(url)
        if record and record.get("local_path") == local_path:
            return dict(record)
        return {}

    def record(self, url: str, **fields) -> None:
        record = self.data["entries"].setdefault(url, {})
        record.update(fields)

    def add_run(self, run: dict) -> None:
        run.setdefault("at", datetime.now().isoformat(timespec="seconds"))
        self.data["runs"].append(run)
        self.data["runs"] = self.data["runs"][-50:]

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.data["version"] = 2
        descriptor, name = tempfile.mkstemp(prefix=f".{self.path.name}.", suffix=".tmp", dir=self.path.parent)
        tmp = Path(name)
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                json.dump(self.data, handle, ensure_ascii=False, indent=2)
                handle.flush()
                os.fsync(handle.fileno())
            tmp.replace(self.path)
        finally:
            tmp.unlink(missing_ok=True)

    def export_csv(self, path: str | Path) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        rows = sorted(
            self.data["entries"].items(),
            key=lambda kv: (kv[1].get("local_path") or ""),
        )
        # utf-8-sig 让 Excel 直接双击打开不乱码
        descriptor, name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
        tmp = Path(name)
        try:
            with os.fdopen(descriptor, "w", newline="", encoding="utf-8-sig") as handle:
                writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS, extrasaction="ignore")
                writer.writeheader()
                for url, record in rows:
                    writer.writerow({**record, "url": url})
                handle.flush()
                os.fsync(handle.fileno())
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)
        return path
