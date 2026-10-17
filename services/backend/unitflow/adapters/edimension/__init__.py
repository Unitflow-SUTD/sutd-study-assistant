"""Standalone, reusable eDimension course-download and classification module."""

from .models import ConnectionState, ConnectionStatus, Progress, SyncError, SyncReport
from .service import SyncClient
from .settings import Settings

__all__ = ["Settings", "SyncClient", "SyncError", "SyncReport", "Progress", "ConnectionState", "ConnectionStatus"]
