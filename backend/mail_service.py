"""Mail collection, local review and planning within Unitflow's backend."""
from __future__ import annotations

import asyncio
import copy
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import secrets
import threading
from uuid import uuid4
from zoneinfo import ZoneInfo

from . import bootstrap  # noqa: F401
from .mail_auth import MailAuth
from mail_assistant.auth import AuthError
from mail_assistant.config import Settings
from mail_assistant.demo import DemoExtractor, DemoProvider
from mail_assistant.extractor import DeepSeekExtractor
from mail_assistant.models import Temporal
from mail_assistant.providers import GraphProvider
from mail_assistant.reconcile import apply_review, build_items, email_view
from mail_assistant.service import SyncService
from mail_assistant.storage import Store


class MailBusy(Exception):
    pass


class MailConflict(Exception):
    pass


class MailModule:
    def __init__(self, root: Path):
        self.root = Path(root).resolve()
        self.directory = self.root / ".unitflow" / "mail"
        self.state_file = self.directory / "client.json"
        self.lock = threading.RLock()
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="unitflow-mail")
        self.auth = MailAuth(self.root)
        self.cancel_auth = threading.Event()
        self.timer = None
        self.future = None
        self.closed = False
        self.busy = False
        self.store = None
        self.config = {"mode": "none", "account": None, "graphId": None, "autoSync": False,
                       "intervalMinutes": 15, "manualTodos": [], "completed": {}}
        if self.state_file.exists():
            self.config.update(json.loads(self.state_file.read_text(encoding="utf-8")))
        self.status, self.message = "disconnected", "连接邮箱后，邮件会自动整理成日程与待办。"
        self.binding = None
        self.next_sync = None
        if self.config["mode"] != "none":
            self._open_store()
            self.status, self.message = "ready", "已读取本机保存的邮件与事项。"
            if self.config["mode"] == "graph" and not self.auth.configured:
                self.status, self.message = "needs_auth", "邮箱连接需要重新授权；本机已有事项仍可查看。"
            elif self.config["autoSync"]:
                self.sync()

    def snapshot(self):
        with self.lock:
            records, items = self._items()
            todos = self._todos(items)
            events = self._events(items, todos)
            last_job_id = self.store.get_meta("last_job_id") if self.store else None
            job = self.store.get_job(last_job_id) if last_job_id else None
            return {
                "mode": self.config["mode"], "account": self.config["account"],
                "status": self.status, "message": self.message,
                "autoSync": self.config["autoSync"], "intervalMinutes": self.config["intervalMinutes"],
                "timezone": "Asia/Singapore", "nextSync": self.next_sync,
                "lastSync": self.store.get_meta("last_successful_sync") if self.store else None,
                "liveAvailable": self.auth.available, "binding": copy.deepcopy(self.binding),
                "lastJob": job.model_dump(mode="json") if job else None,
                "stats": {"emails": len(records), "events": len(events),
                          "todos": sum(not todo["completed"] and todo["status"] == "active" for todo in todos),
                          "pending": sum(item["needs_confirmation"] and item["status"] != "cancelled" for item in items)},
                "emails": [email_view(record, items) for record in records],
                "items": items, "events": events, "todos": todos,
            }

    def connect_demo(self):
        with self.lock:
            self._require_idle()
            self._stop_timer()
            self.config.update(mode="demo", account="示例邮箱", autoSync=True)
            self.binding = None
            self._open_store()
            self._save()
            return self.sync()

    def connect_graph(self):
        with self.lock:
            self._require_idle()
            if not self.auth.available:
                raise ValueError("真实邮箱暂未启用，请先体验示例自动整理。")
            self._stop_timer()
            self.cancel_auth.clear()
            self.busy = True
            self.status, self.message = "binding", "正在准备微软邮箱授权。"
            self.future = self.worker.submit(self._authorize)
            return self.future

    def disconnect(self):
        with self.lock:
            if self.busy:
                if self.status == "binding":
                    self.cancel_auth.set()
                    self.binding = None
                    self.message = "正在取消邮箱授权。"
                    return
                raise MailBusy("请等待邮件整理结束后再断开。")
            self._stop_timer()
            self.config.update(mode="none", account=None, autoSync=False)
            self.store, self.binding = None, None
            self.status, self.message = "disconnected", "邮箱自动整理已断开，手动待办会保留。"
            self._save()

    def sync(self):
        with self.lock:
            self._require_idle()
            if self.config["mode"] == "none":
                raise ValueError("请先连接邮箱或开启示例体验。")
            if self.config["mode"] == "graph" and not self.auth.available:
                raise ValueError("真实邮箱暂未启用，本机缓存仍可查看。")
            self._stop_timer()
            self.busy = True
            self.status, self.message = "syncing", "正在后台获取邮件并整理事项。"
            self.future = self.worker.submit(self._run_sync)
            return self.future

    def settings(self, changes: dict):
        with self.lock:
            if changes.get("autoSync") and self.config["mode"] == "none":
                raise ValueError("连接邮箱后才能开启自动整理。")
            self.config.update(changes)
            self._save()
            self._schedule()

    def add_todo(self, title: str, due_date: str | None = None):
        with self.lock:
            todo = {"id": "manual:" + uuid4().hex, "title": title, "dueDate": due_date, "completed": False}
            self.config["manualTodos"].append(todo)
            self._save()
            return todo["id"]

    def update_todo(self, todo_id: str, changes: dict):
        with self.lock:
            todo = next((todo for todo in self._todos(self._items()[1]) if todo["id"] == todo_id), None)
            if todo is None:
                raise ValueError("待办已不存在，请刷新列表。")
            if todo["origin"] == "manual":
                record = next(record for record in self.config["manualTodos"] if record["id"] == todo_id)
                record.update(changes)
            else:
                if set(changes) != {"completed"}:
                    raise ValueError("邮件待办的标题和日期来自邮件；请在事项详情中核对日期。")
                self.config["completed"][self._completion_key(todo_id)] = changes["completed"]
            self._save()

    def delete_todo(self, todo_id: str):
        with self.lock:
            if not any(todo["id"] == todo_id for todo in self.config["manualTodos"]):
                raise ValueError("只能删除手动添加的待办，邮件待办可标记为完成。")
            self.config["manualTodos"] = [todo for todo in self.config["manualTodos"] if todo["id"] != todo_id]
            self._save()

    def review_item(self, item_id: str, expected_revision: str, field: str, date: str):
        with self.lock:
            if self.store is None:
                raise ValueError("请先连接邮箱。")
            with self.store.connect() as db:
                db.execute("BEGIN IMMEDIATE")
                records, reviews = self.store.emails(db), self.store.reviews(db)
                base = next((item for item in build_items(records) if item["id"] == item_id), None)
                if base is None:
                    raise ValueError("事项已不存在，请刷新列表。")
                current = apply_review(base, reviews.get(item_id))
                if current["revision"] != expected_revision:
                    raise MailConflict("邮件事项已更新，请刷新后重新核对日期。")
                corrections = dict(current["review"].get("corrections", {})) if current["review"]["status"] in {"confirmed", "needs_review"} else {}
                corrections[field] = Temporal(status="confirmed", value=date, precision="date",
                                               timezone="Asia/Singapore", evidence="用户在 Unitflow 核对日期").model_dump(mode="json")
                record = {"id": uuid4().hex, "base_revision": base["revision"], "action": "confirm",
                          "corrections": corrections, "reviewed_at": datetime.now(timezone.utc).isoformat(),
                          "note": "用户在 Unitflow 核对日期"}
                reviewed = apply_review(base, record)
                start, end = reviewed["event_start"], reviewed["event_end"]
                reversed_dates = (start["status"] == end["status"] == "confirmed"
                                  and start["precision"] != end["precision"]
                                  and self._day(end) < self._day(start))
                if "end_before_start" in reviewed["review_reasons"] or reversed_dates:
                    raise ValueError("结束日期不能早于开始日期。")
                db.execute("INSERT INTO item_reviews(item_id,payload) VALUES (?,?)", (item_id, json.dumps(record)))

    def close(self):
        with self.lock:
            if self.closed:
                return
            self.closed = True
            self.cancel_auth.set()
            self._stop_timer()
        self.worker.shutdown(wait=True)

    def _authorize(self):
        try:
            account = self.auth.authorize(self._binding_event, self.cancel_auth)
            if self.cancel_auth.is_set():
                raise AuthError("authorization_cancelled")
            _, identity = self.auth.token_and_account()
            with self.lock:
                self.config.update(mode="graph", account=account, autoSync=True,
                                   graphId=hashlib.sha256(identity.encode()).hexdigest())
                self.binding = None
                self._open_store()
                self._save()
                self.status, self.message = "syncing", "邮箱已授权，正在后台整理邮件。"
            self._run_sync()
        except AuthError:
            with self.lock:
                self.busy, self.binding = False, None
                self.status, self.message = "needs_auth", "邮箱授权尚未完成，请重新连接；已有本机事项会保留。"
        except Exception:
            with self.lock:
                self.busy, self.binding = False, None
                self.status, self.message = "error", "邮箱连接未完成，请稍后重试。"

    def _binding_event(self, binding):
        with self.lock:
            if not self.cancel_auth.is_set():
                self.binding = dict(binding)
                self.message = "请在微软授权页面输入此代码并允许读取邮箱。"

    def _run_sync(self):
        try:
            if self.config["mode"] == "demo":
                settings = Settings(mode="demo", data_dir=self.store.path.parent,
                                    api_token=secrets.token_urlsafe(32))
                provider = DemoProvider()
                extractor = DemoExtractor(provider)
            else:
                settings = self.auth.settings(self.store.path.parent)
                provider = GraphProvider(settings, auth=self.auth)
                extractor = DeepSeekExtractor(settings)
            job = self.store.create_job()
            self.store.set_meta("last_job_id", job.id)
            asyncio.run(SyncService(settings, self.store, provider, extractor).run(job.id))
            job = self.store.get_job(job.id)
            with self.lock:
                if job.status == "succeeded":
                    self.status = "ready"
                    self.message = f"邮件已自动整理：新增整理 {job.processed} 封，复用 {job.skipped} 封。"
                elif job.error_code and (job.error_code.startswith("login_") or job.error_code == "graph_authorization_required"):
                    self.status, self.message = "needs_auth", "邮箱授权已失效，请重新连接；已有日程和待办会保留。"
                else:
                    self.status = "error"
                    self.message = "部分邮件尚未整理完成，下次自动检查会重试。" if job.status == "partial" else "邮件整理未完成，请检查连接后重试。"
        except AuthError:
            with self.lock:
                self.status, self.message = "needs_auth", "邮箱需要重新授权；已有日程和待办会保留。"
        except Exception:
            with self.lock:
                self.status, self.message = "error", "邮件整理未完成，请稍后重试。"
        finally:
            with self.lock:
                self.busy = False
                self._schedule()

    def _open_store(self):
        folder = self.directory / self.config["mode"]
        if self.config["mode"] == "graph":
            folder /= self.config["graphId"]
        self.store = Store(folder)
        self.store.recover_jobs()

    def _items(self):
        if self.store is None:
            return [], []
        with self.store.connect() as db:
            records = self.store.emails(db)
            items = build_items(records, self.store.reviews(db))
        records = sorted((record for record in records if record["in_inbox"]), key=lambda record: record["received_at"], reverse=True)
        return records, items

    def _completion_key(self, todo_id):
        return f"{self.config['mode']}:{self.config['graphId'] if self.config['mode'] == 'graph' else 'demo'}:{todo_id}"

    def _todos(self, items):
        todos = []
        for item in items:
            fields = [field for field in ("registration_deadline", "due_at") if item[field]["status"] != "not_applicable"]
            if not fields and item["kind"] in {"deadline", "other"}:
                fields = [None]
            for field in fields:
                todo_id = f"mail:{item['id']}:{field or 'task'}"
                temporal = item[field] if field else None
                todos.append({"id": todo_id, "title": item["title"] + (" · 报名" if field == "registration_deadline" else ""),
                              "completed": self.config["completed"].get(self._completion_key(todo_id), False),
                              "dueDate": self._day(temporal) if temporal and temporal["status"] == "confirmed" else None,
                              "sourceItemId": item["id"], "sourceUrl": item["source_url"], "origin": "mail",
                              "kind": "registration" if field == "registration_deadline" else "due" if field else "task",
                              "needsConfirmation": item["needs_confirmation"],
                              "status": "cancelled" if item["status"] == "cancelled" else "active"})
        todos.extend({**copy.deepcopy(todo), "sourceItemId": None, "sourceUrl": None, "origin": "manual",
                      "kind": "task", "needsConfirmation": False, "status": "active"} for todo in self.config["manualTodos"])
        return sorted(todos, key=lambda todo: (todo["completed"], todo["dueDate"] is None, todo["dueDate"] or "", todo["id"]))

    def _events(self, items, todos):
        events = []
        for item in items:
            if item["status"] == "cancelled" or item["needs_confirmation"]:
                continue
            for field, kind in (("event_start", "event"), ("registration_deadline", "registration"), ("due_at", "due")):
                temporal = item[field]
                if temporal["status"] != "confirmed" or not temporal["value"]:
                    continue
                todo_id = f"mail:{item['id']}:{field}"
                events.append({"id": f"item:{item['id']}:{field}", "itemId": item["id"], "sourceTodoId": None,
                               "title": item["title"], "kind": kind, "start": temporal,
                               "end": item["event_end"] if field == "event_start" and item["event_end"]["status"] == "confirmed" else None,
                               "sourceUrl": item["source_url"],
                               "completed": self.config["completed"].get(self._completion_key(todo_id), False)})
        for todo in todos:
            if todo["origin"] == "manual" and todo["dueDate"]:
                events.append({"id": "todo:" + todo["id"], "itemId": None, "sourceTodoId": todo["id"],
                               "title": todo["title"], "kind": "due",
                               "start": {"status": "confirmed", "value": todo["dueDate"], "precision": "date",
                                         "timezone": "Asia/Singapore", "evidence": "手动待办日期"},
                               "end": None, "sourceUrl": None, "completed": todo["completed"]})
        return sorted(events, key=lambda event: (self._day(event["start"]), event["id"]))

    @staticmethod
    def _day(temporal):
        if not temporal["value"]:
            return None
        if temporal["precision"] == "date":
            return temporal["value"]
        return datetime.fromisoformat(temporal["value"].replace("Z", "+00:00")).astimezone(ZoneInfo("Asia/Singapore")).date().isoformat()

    def _require_idle(self):
        if self.busy:
            raise MailBusy("邮件正在后台处理，请稍候。")

    def _save(self):
        self.directory.mkdir(parents=True, exist_ok=True)
        self.state_file.write_text(json.dumps(self.config, ensure_ascii=False, indent=2), encoding="utf-8")

    def _stop_timer(self):
        if self.timer is not None:
            self.timer.cancel()
            self.timer = None
        self.next_sync = None

    def _schedule(self):
        self._stop_timer()
        if self.closed or self.busy or not self.config["autoSync"] or self.config["mode"] == "none" or self.status == "needs_auth":
            return
        seconds = self.config["intervalMinutes"] * 60
        self.next_sync = (datetime.now(timezone.utc) + timedelta(seconds=seconds)).isoformat()
        self.timer = threading.Timer(seconds, self._scheduled_sync)
        self.timer.daemon = True
        self.timer.start()

    def _scheduled_sync(self):
        with self.lock:
            if not self.closed and not self.busy and self.config["autoSync"]:
                self.sync()
