"""从本机 edimension-sync 的公开源码适配的周次、类型分类规则。

不读取原工具的配置、课程文件或运行状态；规则由调用方提供。

把「这条文件属于第几周、属于哪一类」的规则集中在这里。

判定顺序统一是：
    所在目录（**由内往外**，越靠近文件的文件夹越可信）
    → 条目标题
    → 文件名
    → 兜底

两个关键设计：

1. **由内往外搜索目录**。课程树常是 `Content / Lecture Notes / Week1 lecture notes`，
   最里层的 `Lecture Notes` 才说明类型；先扫 `Content` 会一无所获。

2. **关键词表是有序的**。`Lecture Notes` 同时含 `lecture`（Slides）和 `notes`（Notes），
   所以 `Notes` 必须排在 `Slides` 前面，否则会被抢走。
   （踩过这个坑：2026-09-18 用户反馈「Week1 lecture notes 是课前预习，却被归进幻灯片」。）

判不出来就兜底到 `_Unsorted` / `Others` —— 宁可不猜，不做错归类。
"""

from __future__ import annotations

import re

# 短关键词（<=4 个字母）用边界匹配，否则 "lab" 会误命中 "syllabus"，
# "exam" 会误命中 "example"。边界只排除「紧邻字母」，所以 Lab1 / HW1 / pset3 照样命中。
_BOUNDARY_CACHE: dict[str, re.Pattern] = {}


def _keyword_regex(keyword: str) -> re.Pattern:
    pattern = _BOUNDARY_CACHE.get(keyword)
    if pattern is None:
        pattern = re.compile(rf"(?<![a-z]){re.escape(keyword)}(?![a-z])")
        _BOUNDARY_CACHE[keyword] = pattern
    return pattern


def _matches(haystack_lower: str, keyword: str) -> bool:
    key = keyword.lower()
    if len(key) <= 4 and key.isascii() and key.isalpha():
        return _keyword_regex(key).search(haystack_lower) is not None
    return key in haystack_lower


def week_number(areas, title: str, filename: str, cfg) -> int | None:
    """提取周次数字。先看目录（由内往外），再看标题，最后看文件名。"""
    low, high = 1, int(cfg.get("max_week", 30))
    candidates = list(reversed(list(areas or []))) + [title, filename]

    for text in candidates:
        if not text:
            continue
        for pattern in cfg["_week_patterns"]:
            match = pattern.search(text)
            if not match:
                continue
            try:
                value = int(match.group(1))
            except (IndexError, ValueError):
                continue
            if low <= value <= high:
                return value
    return None


def meaningful_area(areas, cfg) -> str | None:
    """取最靠内、又有信息量的目录名（跳过 Content 这类没有区分度的）。"""
    generic = {name.lower() for name in cfg.get("generic_area_names", [])}
    for name in reversed(list(areas or [])):
        cleaned = (name or "").strip()
        if cleaned and cleaned.lower() not in generic:
            return cleaned
    return None


def week_folder(areas, title: str, filename: str, cfg) -> str:
    """返回该文件所在的「时间/板块」目录名。

    - 找得到周次 → `Week 03`
    - 找不到周次但目录有信息量（比如 `Information`）→ 直接用那个目录名，
      比塞进 `_Unsorted` 有用得多
    - 都没有 → 兜底 `_Unsorted`
    """
    value = week_number(areas, title, filename, cfg)
    if value is not None:
        fmt = cfg.get("week_folder_format", "Week {n:02d}")
        try:
            return fmt.format(n=value)
        except Exception:
            return f"Week {value:02d}"

    area = meaningful_area(areas, cfg)
    if area:
        return area
    return cfg.get("unsorted_week", "_Unsorted")


def item_type(areas, title: str, filename: str, cfg, hint: str = "") -> str:
    """返回类型目录名。

    搜索顺序：目录（由内往外）→ 标题 → **描述** → 文件名。

    描述放在标题之后、文件名之前，是因为它常有决定性信息：
    `W1_CTAI.pdf` 从标题和文件名都看不出类型，但描述写着「Lecture 1 slides」。
    """
    keywords: dict = cfg.get("type_keywords", {})
    ordered = [(label, keys) for label, keys in keywords.items() if not label.startswith("_")]

    for text in list(reversed(list(areas or []))) + [title, hint, filename]:
        if not text:
            continue
        haystack = text.lower()
        for label, keys in ordered:
            for key in keys:
                if _matches(haystack, key):
                    return label

    ext_map: dict = cfg.get("type_by_extension", {})
    if filename and "." in filename:
        suffix = "." + filename.rsplit(".", 1)[-1].lower()
        if suffix in ext_map:
            return ext_map[suffix]

    return cfg.get("unsorted_type", "Others")


def explain(areas, title: str, filename: str, cfg, hint: str = "") -> str:
    """一行人类可读的判定依据，排查用。"""
    return (f"week={week_folder(areas, title, filename, cfg)} "
            f"type={item_type(areas, title, filename, cfg, hint)} "
            f"areas={' / '.join(areas or []) or '-'} "
            f"title={title or '-'} file={filename}")
