"""Persist and warm local study vectors for files committed by a course download."""
import json
from pathlib import Path
import sqlite3
import threading

from backend.assistant.materials import SUPPORTED, file_stamp
from .library import MAX_FILE_BYTES
from .local_embeddings import MODEL_ID
from .workspace_roots import DEFAULT, PRIVATE_FOLDERS, folder_key


def download_version(root, path):
    try:
        if not path.is_absolute() or path.suffix.lower().lstrip(".") not in SUPPORTED:
            return None
        relative = path.relative_to(root)
        if any(part.casefold() in PRIVATE_FOLDERS for part in relative.parts):
            return None
        if path.resolve(strict=True) != path or not path.is_file():
            return None
        return relative.as_posix(), file_stamp(path.stat())
    except (OSError, ValueError, RuntimeError):
        return None


class DownloadIndex:
    def __init__(self, workspace):
        self.workspace = workspace
        self.lock = threading.Lock()
        self.thread = None
        self.closed = threading.Event()
        with workspace.connection(write=True) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS download_index (
                scope TEXT NOT NULL, path TEXT NOT NULL, stamp TEXT NOT NULL, model TEXT NOT NULL,
                status TEXT NOT NULL, passages INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(scope,path))""")
            db.execute("CREATE INDEX IF NOT EXISTS download_index_pending ON download_index(scope,status)")

    def enqueue(self, output, paths):
        root = Path(output).resolve()
        scope = folder_key(root)
        rows = []
        for path in paths:
            version = download_version(root, Path(path))
            if version:
                rows.append((scope, *version, MODEL_ID))
        if rows:
            with self.workspace.connection(write=True) as db:
                db.executemany("""INSERT INTO download_index(scope,path,stamp,model,status)
                    VALUES (?,?,?,?,'pending') ON CONFLICT(scope,path) DO UPDATE SET
                    stamp=excluded.stamp,model=excluded.model,status='pending',passages=0
                    WHERE stamp!=excluded.stamp OR model!=excluded.model OR status='failed'""", rows)
        self.kick()

    def resume(self):
        root = Path(self.workspace.library_root()).resolve()
        with self.workspace.connection() as db:
            paths = {root / row["path"] for row in db.execute(
                "SELECT path FROM download_index WHERE scope=?", (folder_key(root),))}
        manifest = self.workspace.school_manifest() if self.workspace.school_manifest else None
        if manifest:
            try:
                entries = json.loads(Path(manifest).read_text(encoding="utf-8"))["entries"]
            except (OSError, ValueError, KeyError, TypeError):
                entries = {}
            if isinstance(entries, dict):
                for entry in entries.values():
                    if (isinstance(entry, dict) and isinstance(entry.get("output_root"), str)
                            and Path(entry["output_root"]) == root and isinstance(entry.get("local_path"), str)
                            and (entry.get("status") in ("downloaded", "updated", "unchanged", "baseline-established")
                                 or not entry.get("status") and entry.get("saved_at"))):
                        paths.add(Path(entry["local_path"]))
        self.enqueue(root, paths)

    def kick(self):
        scope = self.workspace.scope()
        with self.lock:
            if self.closed.is_set() or self.thread or not self.can_run(scope):
                return
            with self.workspace.connection() as db:
                pending = db.execute("SELECT 1 FROM download_index WHERE scope=? AND status='pending' LIMIT 1",
                                     (scope,)).fetchone()
            if pending:
                self.thread = threading.Thread(target=self.run, name="unitflow-download-index", daemon=True)
                self.thread.start()

    def can_run(self, scope):
        with self.workspace.lock:
            manual = scope in self.workspace.jobs
        return not manual and self.workspace.model.embedding_settings()["provider"] == "local"

    def retry_failed(self, scope):
        with self.workspace.connection(write=True) as db:
            db.execute("UPDATE download_index SET status='pending' WHERE scope=? AND status='failed'", (scope,))

    def close(self):
        self.closed.set()
        with self.lock:
            thread = self.thread
        if thread and thread != threading.current_thread():
            thread.join(timeout=3)

    def run(self):
        recheck = False
        try:
            while not self.closed.is_set():
                scope = self.workspace.scope()
                if not self.can_run(scope):
                    break
                with self.workspace.connection() as db:
                    row = db.execute("""SELECT path,stamp FROM download_index
                        WHERE scope=? AND status='pending' ORDER BY rowid LIMIT 1""", (scope,)).fetchone()
                if not row:
                    break
                self.build_file(scope, row["path"], row["stamp"])
            recheck = True
        except InterruptedError:
            recheck = True  # The current file stays pending when its scope, settings, or running job changes.
        finally:
            with self.lock:
                self.thread = None
            if recheck and not self.closed.is_set():
                self.kick()  # A new download may have arrived just as this worker drained the queue.

    def build_file(self, scope, relative, stamp):
        root = Path(self.workspace.library_root()).resolve()
        if folder_key(root) != scope:
            raise InterruptedError()
        path = root / relative
        version = download_version(root, path)
        if not version:
            with self.workspace.connection(write=True) as db:
                db.execute("DELETE FROM download_index WHERE scope=? AND path=? AND stamp=?", (scope, relative, stamp))
            return
        if version[1] != stamp:
            self.enqueue(root, [path])
            return

        def progress(_report):
            if self.closed.is_set() or self.workspace.scope() != scope or not self.can_run(scope):
                raise InterruptedError()

        try:
            progress(None)
            file = {"relativePath": relative, "sourcePath": relative, "rootName": root.name or str(root),
                    "rootId": DEFAULT, "stamp": stamp}
            _, source = self.workspace.source_at_root(scope, root, file, refresh=True)
            result = self.workspace.model.index_materials([source], progress=progress, local_only=True)
            progress(None)
            count = result["indexed"]
            status = "ready" if count else "unreadable"
            if not source["hash"] and path.stat().st_size <= MAX_FILE_BYTES:
                status = "failed"
        except InterruptedError:
            raise
        except (OSError, ValueError, RuntimeError, sqlite3.Error):
            count, status = 0, "failed"
        current = download_version(root, path)
        if current and current[1] != stamp:
            self.enqueue(root, [path])
            return
        with self.workspace.connection(write=True) as db:
            db.execute("""UPDATE download_index SET status=?,passages=?
                WHERE scope=? AND path=? AND stamp=? AND model=?""", (status, count, scope, relative, stamp, MODEL_ID))

    def status(self, base, scope, inventory):
        with self.workspace.connection() as db:
            rows = db.execute("SELECT path,stamp,status,passages FROM download_index WHERE scope=? AND model=?",
                              (scope, MODEL_ID)).fetchall()
        if not rows:
            return base
        rows = [row for row in rows if (file := inventory.files.get(row["path"])) and file["stamp"] == row["stamp"]]
        if not rows:
            return base
        counts = {state: sum(row["status"] == state for row in rows)
                  for state in ("ready", "pending", "failed", "unreadable")}
        local = base["provider"] == "local"
        status = ("paused" if not local else "building" if counts["pending"] else "failed" if counts["failed"]
                  else "partial" if counts["unreadable"] else "ready")
        downloads = {"status": status, "total": len(rows), "indexed": counts["ready"], "pending": counts["pending"],
                     "failed": counts["failed"], "unreadable": counts["unreadable"]}
        report = {**base, "downloads": downloads}
        if local and base["status"] not in ("building", "ready", "failed"):
            all_files = sum(1 for _file in inventory.unique_documents())
            count = sum(row["passages"] for row in rows)
            report.update(status=status if status != "ready" or len(rows) == all_files else "partial",
                          indexed=count, total=count)
            if status == "ready" and len(rows) < all_files:
                report["message"] = "已下载课件索引就绪，其他资料可手动建立索引。"
            else:
                report.pop("message", None)
        return report
