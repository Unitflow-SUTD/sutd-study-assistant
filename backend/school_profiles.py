"""Select an app-owned Edge profile without relocating account data or cookies."""
from __future__ import annotations

from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import uuid


_POINTER = "active-browser-profile.json"


def active_profile(data_dir: Path) -> Path:
    """Old installations continue using their original profile until a new proof."""
    data_dir = Path(data_dir).resolve()
    try:
        value = json.loads((data_dir / _POINTER).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return data_dir / "browser-profile"
    except (OSError, ValueError):
        raise ValueError("学校浏览器会话配置无法读取，请重试连接。") from None
    name = value.get("directory") if isinstance(value, dict) else None
    if not isinstance(name, str) or not re.fullmatch(r"(?:p-[0-9a-f]{16}|browser-profile-[0-9a-f]{32})", name):
        raise ValueError("学校浏览器会话配置无效，请重试连接。")
    directory = data_dir / name
    profile = directory / "browser-profile"
    if directory.resolve().parent != data_dir or profile.resolve().parent != directory or not profile.is_dir():
        raise ValueError("学校浏览器会话目录不可用，请重试连接。")
    return profile


class FreshProfile:
    def __init__(self, data_dir):
        self.data_dir = Path(data_dir).resolve()
        # Edge's LevelDB silently drops persistent storage when nested filenames
        # exceed MAX_PATH, even if Python can create the profile directory.
        self.directory = self.data_dir / ("p-" + uuid.uuid4().hex[:16])
        self.path = self.directory / "browser-profile"
        self.path.mkdir(parents=True)
        self.committed = False

    def activate(self):
        # The account's existing DirectoryLock covers proof and this pointer swap.
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.data_dir,
                                             prefix=".profile-", delete=False) as stream:
                temporary = Path(stream.name)
                json.dump({"directory": self.directory.name}, stream)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.data_dir / _POINTER)
            self.committed = True
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)


@contextmanager
def fresh_profile(data_dir: Path):
    profile = FreshProfile(data_dir)
    try:
        yield profile
    finally:
        # Only remove this attempt's newly created directory, never an old profile.
        if not profile.committed and profile.directory.resolve().parent == profile.data_dir:
            shutil.rmtree(profile.directory, ignore_errors=True)
