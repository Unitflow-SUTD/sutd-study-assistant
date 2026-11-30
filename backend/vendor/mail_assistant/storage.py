import json
import os
import sqlite3
import uuid
from contextlib import contextmanager

from .mail import utc_now
from .models import SyncJob


class BusyError(Exception):
    pass


class AccountMismatch(Exception):
    pass


class Store:
    def __init__(self, data_dir):
        data_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(data_dir, 0o700)
        self.path = data_dir / "mail.sqlite3"
        with self.connect() as db:
            db.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS emails (
                    id TEXT PRIMARY KEY, metadata TEXT NOT NULL,
                    content_hash TEXT NOT NULL, extraction TEXT,
                    extraction_status TEXT NOT NULL, error_code TEXT,
                    in_inbox INTEGER NOT NULL DEFAULT 1, updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY, status TEXT NOT NULL, payload TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS item_reviews (
                    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                    item_id TEXT NOT NULL, payload TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS reviews_by_item ON item_reviews(item_id, sequence);
                CREATE UNIQUE INDEX IF NOT EXISTS one_active_job
                    ON jobs((1)) WHERE status IN ('queued', 'running');
            """)
        os.chmod(self.path, 0o600)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def get_meta(self, key):
        with self.connect() as db:
            row = db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else None

    def set_meta(self, key, value):
        with self.connect() as db:
            db.execute("INSERT OR REPLACE INTO meta VALUES (?,?)", (key, json.dumps(value)))

    def bind_account(self, key):
        with self.connect() as db:
            row = db.execute("SELECT value FROM meta WHERE key='account' ").fetchone()
            if row and json.loads(row[0]) != key:
                raise AccountMismatch("Use a separate DATA_DIR for another mailbox or mode.")
            db.execute("INSERT OR REPLACE INTO meta VALUES ('account',?)", (json.dumps(key),))

    def create_job(self):
        job = SyncJob(id=uuid.uuid4().hex, status="queued", created_at=utc_now())
        try:
            with self.connect() as db:
                db.execute("INSERT INTO jobs VALUES (?,?,?)", (job.id, job.status, job.model_dump_json()))
        except sqlite3.IntegrityError:
            raise BusyError() from None
        return job

    def save_job(self, job):
        with self.connect() as db:
            db.execute("UPDATE jobs SET status=?,payload=? WHERE id=?",
                       (job.status, job.model_dump_json(), job.id))

    def get_job(self, job_id):
        with self.connect() as db:
            row = db.execute("SELECT payload FROM jobs WHERE id=?", (job_id,)).fetchone()
        return SyncJob.model_validate_json(row[0]) if row else None

    def recover_jobs(self):
        with self.connect() as db:
            rows = db.execute("SELECT payload FROM jobs WHERE status IN ('queued','running')").fetchall()
            for row in rows:
                job = SyncJob.model_validate_json(row[0])
                job.status, job.error_code, job.finished_at = "failed", "process_interrupted", utc_now()
                db.execute("UPDATE jobs SET status=?,payload=? WHERE id=?",
                           (job.status, job.model_dump_json(), job.id))

    def email(self, email_id):
        with self.connect() as db:
            row = db.execute("SELECT * FROM emails WHERE id=?", (email_id,)).fetchone()
        return self._decode(row) if row else None

    @staticmethod
    def _decode(row):
        result = json.loads(row["metadata"])
        result.update(extraction=json.loads(row["extraction"]) if row["extraction"] else None,
                      extraction_status=row["extraction_status"], error_code=row["error_code"],
                      in_inbox=bool(row["in_inbox"]), updated_at=row["updated_at"])
        return result

    def emails(self, db=None):
        if db is not None:
            return [self._decode(row) for row in db.execute("SELECT * FROM emails ORDER BY id")]
        with self.connect() as db:
            rows = db.execute("SELECT * FROM emails ORDER BY id").fetchall()
        return [self._decode(row) for row in rows]

    def reviews(self, db=None):
        if db is None:
            with self.connect() as connection:
                return self.reviews(connection)
        latest = {}
        for row in db.execute("SELECT item_id,payload FROM item_reviews ORDER BY sequence"):
            latest[row["item_id"]] = json.loads(row["payload"])
        return latest

    def save_email(self, mail, extraction=None, error=None, reuse=False):
        prior = self.email(mail.id)
        data = extraction.model_dump(mode="json") if extraction is not None else None
        if (error or reuse) and prior:
            data = prior["extraction"]
        status = "failed" if error else "succeeded"
        with self.connect() as db:
            db.execute("""INSERT INTO emails VALUES (?,?,?,?,?,?,1,?)
                ON CONFLICT(id) DO UPDATE SET metadata=excluded.metadata,
                    content_hash=excluded.content_hash, extraction=excluded.extraction,
                    extraction_status=excluded.extraction_status, error_code=excluded.error_code,
                    in_inbox=1, updated_at=excluded.updated_at""",
                       (mail.id, json.dumps(mail.metadata()), mail.content_hash,
                        json.dumps(data) if data is not None else None, status, error, utc_now()))

    def mark_removed(self, email_id):
        # Folder removal is NOT evidence that an activity was cancelled.
        with self.connect() as db:
            db.execute("UPDATE emails SET in_inbox=0 WHERE id=?", (email_id,))
