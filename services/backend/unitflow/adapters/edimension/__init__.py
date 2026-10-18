"""Standalone, reusable eDimension course-download and classification module."""

from .models import Attachment, ConnectionState, ConnectionStatus, Course, DownloadItem, ItemResult, Progress, SyncError, SyncReport
from .service import SyncClient
from .settings import Settings
from .jobs import ScanResult, ScanRunner, SyncJob

__all__ = ["Settings", "SyncClient", "SyncError", "SyncReport", "Progress", "ConnectionState", "ConnectionStatus",
           "Course", "Attachment", "DownloadItem", "ItemResult", "SyncJob", "ScanRunner", "ScanResult"]
