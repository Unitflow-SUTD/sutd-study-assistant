"""Public settings for the standalone eDimension connector.

Constructing settings never creates directories or reads authentication state.
The browser profile and downloads must live in separate directory trees.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from math import isfinite
import os
from pathlib import Path
import sys


def legacy_data_dir() -> Path:
    if os.name == "nt":
        local_app_data = os.environ.get("LOCALAPPDATA")
        root = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
    else:
        root = Path.home() / ".local" / "share"
    return root / "Unitflow" / "edimension"


def _default_application_dir() -> Path:
    if getattr(sys, "frozen", False):
        # Frozen sources and dependencies live under _internal; user data must
        # remain next to the executable even when an old launcher set HOME.
        return Path(sys.executable).resolve().parent
    explicit = os.environ.get("UNITFLOW_HOME")
    if explicit:
        return Path(explicit).expanduser().resolve()
    source_root = Path(__file__).resolve().parents[5]
    if (source_root / "services" / "backend" / "pyproject.toml").is_file():
        return source_root
    for parent in Path(sys.executable).resolve().parents:
        if (parent / "tools" / "start-course-sync.ps1").is_file():
            return parent
    # Library callers outside the starter can pass application_dir explicitly.
    # Do not silently make storage depend on the command's working directory.
    return Path(sys.executable).resolve().parent


@dataclass(frozen=True)
class Settings:
    output_dir: Path | None = None
    data_dir: Path | None = None
    base_url: str = field(default="https://edimension.sutd.edu.sg", init=False)
    browser_channel: str = "msedge"
    login_timeout_s: float = 300
    request_timeout_s: float = 45
    interactive: bool = True
    download_retries: int = 3
    delay_min_s: float = 0.3
    delay_max_s: float = 1.0
    application_dir: Path = field(default_factory=_default_application_dir)
    download_concurrency: int = 4
    include_type_directory: bool = False

    def __post_init__(self) -> None:
        application_dir = Path(self.application_dir).expanduser().resolve()
        default_output = application_dir / "Course Materials"
        previous_output = application_dir / "课程资料"
        if not default_output.exists() and previous_output.is_dir():
            default_output = previous_output
        output_dir = Path(self.output_dir).expanduser().resolve() if self.output_dir is not None else default_output
        data_dir = Path(self.data_dir).expanduser().resolve() if self.data_dir is not None else application_dir / ".unitflow" / "edimension"
        if output_dir.is_relative_to(data_dir) or data_dir.is_relative_to(output_dir):
            raise ValueError("output_dir and data_dir must be separate, non-nested directories")
        object.__setattr__(self, "output_dir", output_dir)
        object.__setattr__(self, "data_dir", data_dir)
        object.__setattr__(self, "application_dir", application_dir)

        if type(self.download_concurrency) is not int or not 1 <= self.download_concurrency <= 5:
            raise ValueError("download_concurrency must be an integer between 1 and 5")
        if not isinstance(self.include_type_directory, bool):
            raise ValueError("include_type_directory must be a boolean")

        if self.browser_channel not in {"msedge", "chromium"}:
            raise ValueError("browser_channel must be msedge or chromium")
        # Chromium is an explicit alternative; its browser installation is not prepared here.
        if not isinstance(self.interactive, bool):
            raise ValueError("interactive must be a boolean")
        if (
            isinstance(self.download_retries, bool)
            or not isinstance(self.download_retries, int)
            or not 0 <= self.download_retries <= 10
        ):
            raise ValueError("download_retries must be an integer between 0 and 10")
        for name, minimum, maximum in (
            ("login_timeout_s", 1, 1800),
            ("request_timeout_s", 1, 300),
            ("delay_min_s", 0, 30),
            ("delay_max_s", 0, 30),
        ):
            value = getattr(self, name)
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not minimum <= value <= maximum
                or not isfinite(value)
            ):
                raise ValueError(f"{name} must be finite and between {minimum} and {maximum}")
        if self.delay_min_s > self.delay_max_s:
            raise ValueError("delay_min_s must not exceed delay_max_s")

    def classification_config(self) -> dict:
        """Return a fresh copy of the prototype's public classification defaults."""
        return {
            "type_keywords": {
                "Notes": ["lecture notes", "notes", "note", "tutorial", "lab"],
                "Slides": ["slides", "slide", "lecture"],
                "Assignments": ["assignment", "homework", "problem set", "pset", "hw"],
                "Exams": ["exam", "quiz", "midterm", "final"],
                "Readings": ["reading", "paper", "textbook", "reference"],
                "Videos": ["video", "recording"],
            },
            "generic_area_names": ["Content", "Course Content", "Learning Materials", "Materials"],
            "type_by_extension": {
                ".ppt": "Slides",
                ".pptx": "Slides",
                ".key": "Slides",
                ".ipynb": "Notes",
            },
            "unsorted_type": "Others",
            "unsorted_week": "_Unsorted",
            "week_patterns": [
                r"\bweek[ _-]*(\d{1,2})(?:\b|_)",
                r"\bw[ _-]*(\d{1,2})(?:\b|_)",
                r"第\s*(\d{1,2})\s*周",
            ],
            "max_week": 30,
            "week_folder_format": "Week {n:02d}",
        }
