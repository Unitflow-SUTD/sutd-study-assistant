"""从本机 edimension-sync 的公开源码适配的无状态辅助函数。

仅处理调用方提供的文本，不读取原工具配置或任何运行数据。
"""

from __future__ import annotations

import re
import sys
from urllib.parse import unquote, urlparse

_ILLEGAL = re.compile(r'[<>:"/\\|?*\x00-\x1f]')

_RESERVED = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


def setup_console() -> None:
    """让中文在 Windows 控制台和管道里都能正常输出。"""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def log(msg: str = "") -> None:
    print(msg, flush=True)


def safe_name(name: str, max_len: int = 120) -> str:
    """把任意字符串变成 Windows 上合法的文件/目录名。"""
    max_len = max(1, max_len)
    name = unquote(name or "").strip()
    name = _ILLEGAL.sub("_", name)
    name = re.sub(r"\s+", " ", name).strip(" .")
    if not name:
        return "_untitled"[:max_len]

    stem, dot, ext = name.rpartition(".")
    if not dot:
        stem, ext = name, ""
    else:
        ext = "." + ext

    if stem.split(".", 1)[0].upper() in _RESERVED:
        stem = "_" + stem

    # Include even unusually long extensions in the total filename budget.
    ext = ext[:max_len - 1].rstrip(" .")
    keep = max(1, max_len - len(ext))
    if len(stem) > keep:
        stem = stem[:keep].rstrip(" .") or "_"
    # Truncation itself can turn a normal stem into e.g. CON or LPT1.
    if stem.split(".", 1)[0].upper() in _RESERVED:
        stem = ("_" + stem)[:keep]
    return stem + ext


def filename_from_url(url: str) -> str:
    path = urlparse(url or "").path
    return unquote(path.rsplit("/", 1)[-1])


def human_size(num: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if num < 1024:
            return f"{num:.0f}{unit}" if unit == "B" else f"{num:.1f}{unit}"
        num /= 1024
    return f"{num:.1f}TB"


def short_hash(text: str, length: int = 6) -> str:
    import hashlib

    return hashlib.sha1(text.encode("utf-8", "ignore")).hexdigest()[:length]
