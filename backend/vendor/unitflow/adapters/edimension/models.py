"""Value objects shared by discovery, session management and downloading."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path


class ConnectionState(str, Enum):
    VALID = "VALID"
    NEEDS_LOGIN = "NEEDS_LOGIN"
    NETWORK_ERROR = "NETWORK_ERROR"
    PERMISSION_DENIED = "PERMISSION_DENIED"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True)
class ConnectionStatus:
    state: ConnectionState
    code: str
    message: str
    retryable: bool = False


class SyncError(Exception):
    def __init__(self, status: ConnectionStatus) -> None:
        self.status = status
        super().__init__(status.message)


@dataclass(frozen=True)
class Course:
    id: str
    name: str


@dataclass(frozen=True)
class Attachment:
    course_id: str
    course_name: str
    content_id: str
    attachment_id: str
    url: str
    name: str
    context: tuple[str, ...] = ()
    title: str = ""
    hint: str = ""
    kind: str = ""


@dataclass(frozen=True)
class DownloadItem:
    attachment: Attachment
    destination: Path
    week: str
    item_type: str
    previous_destination: Path | None = None


@dataclass(frozen=True)
class ItemResult:
    item: DownloadItem
    status: str
    details: dict


@dataclass(frozen=True)
class SyncReport:
    status: str
    items: tuple[ItemResult, ...]
    discovery_errors: tuple[dict, ...] = ()
    connection_status: ConnectionStatus | None = None
    refreshed_courses: tuple[Course, ...] | None = None
    removed_course_ids: tuple[str, ...] = ()

    @property
    def summary(self) -> dict[str, int]:
        """Count actual item results without treating discovered links as downloads."""
        counts: dict[str, int] = {}
        for item in self.items:
            counts[item.status] = counts.get(item.status, 0) + 1
        return counts


@dataclass(frozen=True)
class Progress:
    phase: str
    completed: int = 0
    total: int | None = None
    message: str = ""
    saved_path: Path | None = None
