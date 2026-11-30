from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import threading

from pydantic import ValidationError

from .client import AnalysisError, DeepSeekClient
from .models import AnalysisResult, MailInput, SettingsInput, validate_references
from .settings import AssistantSettings


MAX_ANALYSIS_CHARACTERS = 80000


class AssistantError(ValueError):
    pass


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


class AssistantService:
    def __init__(self, root: Path, *, client=None):
        self.directory = Path(root) / ".unitflow" / "assistant"
        self.directory.mkdir(parents=True, exist_ok=True)
        self.config = AssistantSettings(self.directory)
        self.client = client or DeepSeekClient()
        self.lock = threading.RLock()
        self.closed = False
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="unitflow-assistant")
        self.db = sqlite3.connect(self.directory / "assistant.sqlite3", check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("""CREATE TABLE IF NOT EXISTS sources (
            id TEXT PRIMARY KEY, kind TEXT NOT NULL, title TEXT NOT NULL, origin TEXT NOT NULL,
            text TEXT NOT NULL, content_hash TEXT NOT NULL, status TEXT NOT NULL,
            message TEXT NOT NULL, updated_at TEXT NOT NULL, result TEXT,
            analyzed_characters INTEGER NOT NULL DEFAULT 0, truncated INTEGER NOT NULL DEFAULT 0,
            analysis_mode TEXT)""")
        self.db.execute("UPDATE sources SET status='error',message=?,updated_at=? WHERE status IN ('queued','analyzing')",
            ("上次分析被中断，可重新分析。", timestamp()))
        self.db.commit()

    def snapshot(self):
        with self.lock:
            rows = self.db.execute("SELECT * FROM sources ORDER BY updated_at DESC, id").fetchall()
            sources = [{"id": row["id"], "kind": row["kind"], "title": row["title"], "origin": row["origin"],
                "status": row["status"], "message": row["message"], "updatedAt": row["updated_at"],
                "excerpt": row["text"][:360], "characters": len(row["text"]),
                "analyzedCharacters": row["analyzed_characters"], "truncated": bool(row["truncated"]),
                "result": json.loads(row["result"]) if row["result"] else None,
                "analysisMode": row["analysis_mode"]} for row in rows]
            return {"settings": self.config.snapshot(), "sources": sources,
                "busy": any(s["status"] in ("queued", "analyzing") for s in sources)}

    def settings(self, changes: dict):
        try:
            data = SettingsInput.model_validate(changes)
        except ValidationError:
            raise AssistantError("AI 设置格式不正确。") from None
        with self.lock:
            try:
                self.config.update(data)
            except Exception:
                raise AssistantError("无法保存 AI 设置，请检查输入及本机加密权限。") from None
            if not self.config.snapshot()["enabled"]:
                self.db.execute("UPDATE sources SET status='ready',message=?,updated_at=? WHERE status='queued'",
                    ("AI 已关闭，等待再次分析。", timestamp()))
                self.db.commit()
            return self.snapshot()

    def import_mail(self, data: dict):
        try:
            mail = MailInput.model_validate(data)
        except ValidationError:
            raise AssistantError("邮件数据不完整，请重新读取当前邮件。") from None
        message_url = (mail.sourceUrl or "").split("?", 1)[0].split("#", 1)[0]
        # The inbox shell URL can remain unchanged while the selected email changes.
        identity = message_url if re.search(r"/id/[^/]+/?$", message_url) else json.dumps([mail.sender, mail.subject, mail.sentAt,
            None if mail.sentAt else mail.bodyText], ensure_ascii=False)
        with self.lock:
            source_id, changed = self._import("mail", mail.account + "|" + identity,
                mail.subject, mail.sourceUrl or f"{mail.account} · {mail.sender}", mail.bodyText)
            settings = self.config.snapshot()
            if changed and settings["enabled"] and settings["keySaved"] and settings["autoAnalyzeMail"]:
                self._queue(source_id)
            return self.snapshot()

    def import_material(self, output_dir: Path, relative_path: str):
        from .materials import read_material
        material = read_material(output_dir, relative_path)
        with self.lock:
            self._import("material", material["origin"], material["title"], material["origin"], material["text"])
            return self.snapshot()

    def analyze(self, source_id: str):
        with self.lock:
            settings = self.config.snapshot()
            if not settings["enabled"] or not settings["keySaved"]:
                raise AssistantError("请先保存 DeepSeek Key 并开启 AI 分析。")
            self._queue(source_id)
            return {"accepted": True}

    def demo(self):
        examples = [
            ("mail", "示例邮件 · 阅读安排", "请阅读第一章，整理三个学习要点。截止日期尚未公布。",
             {"summary": "这是一封合成课程邮件，要求阅读第一章并整理学习要点。", "keyPoints": ["阅读第一章", "整理三个学习要点"],
              "actions": [{"title": "阅读第一章并整理笔记", "date": None, "evidence": "请阅读第一章，整理三个学习要点。"}],
              "concepts": [], "questions": ["阅读后能概括哪些学习要点？"]}),
            ("material", "示例资料 · 梯度下降", "梯度下降通过沿损失函数梯度的反方向更新参数来减小损失。学习率控制每次更新的步长。",
             {"summary": "这份合成资料介绍梯度下降和学习率。", "keyPoints": ["沿梯度反方向更新参数", "学习率控制更新步长"],
              "actions": [], "concepts": [{"title": "学习率", "explanation": "控制每次参数更新的步长。", "evidence": "学习率控制每次更新的步长。"}],
              "questions": ["为什么沿梯度反方向更新参数？", "学习率会怎样影响更新步长？"]}),
        ]
        with self.lock:
            for kind, title, text, result in examples:
                source_id, changed = self._import(kind, "demo:" + kind, title, "Unitflow 合成示例", text)
                if changed:
                    result = validate_references(AnalysisResult.model_validate(result), text)
                    self.db.execute("""UPDATE sources SET status='done',message=?,result=?,
                        analyzed_characters=?,analysis_mode='demo',updated_at=? WHERE id=?""",
                        ("离线示例结果，未调用 AI。", result.model_dump_json(), len(text), timestamp(), source_id))
            self.db.commit()
            return self.snapshot()

    def close(self):
        with self.lock:
            if self.closed:
                return
            self.closed = True
            self.db.execute("UPDATE sources SET status='error',message=?,updated_at=? WHERE status IN ('queued','analyzing')",
                ("分析已中断，可重新分析。", timestamp()))
            self.db.commit()
            self.db.close()
        self.executor.shutdown(wait=False, cancel_futures=True)

    def _import(self, kind, identity, title, origin, text):
        source_id = hashlib.sha256((kind + "|" + identity).encode()).hexdigest()
        content_hash = hashlib.sha256((title + "\n" + text).encode()).hexdigest()
        prior = self.db.execute("SELECT content_hash FROM sources WHERE id=?", (source_id,)).fetchone()
        changed = not prior or prior["content_hash"] != content_hash
        if changed:
            self.db.execute("""INSERT INTO sources (id,kind,title,origin,text,content_hash,status,message,updated_at)
                VALUES (?,?,?,?,?,?,'ready',?,?) ON CONFLICT(id) DO UPDATE SET title=excluded.title,
                origin=excluded.origin,text=excluded.text,content_hash=excluded.content_hash,status='ready',
                message=excluded.message,updated_at=excluded.updated_at,result=NULL,analyzed_characters=0,
                truncated=0,analysis_mode=NULL""", (source_id, kind, title, origin, text, content_hash,
                    "已导入，等待分析。", timestamp()))
        else:
            self.db.execute("UPDATE sources SET updated_at=? WHERE id=?", (timestamp(), source_id))
        self.db.commit()
        return source_id, changed

    def _queue(self, source_id):
        row = self.db.execute("SELECT * FROM sources WHERE id=?", (source_id,)).fetchone()
        if not row:
            raise AssistantError("未找到这个来源，请重新导入。")
        if row["status"] in ("queued", "analyzing"):
            return
        self.db.execute("UPDATE sources SET status='queued',message=?,updated_at=? WHERE id=?",
            ("等待 AI 分析。", timestamp(), source_id))
        self.db.commit()
        self.executor.submit(self._run, source_id, row["content_hash"])

    def _run(self, source_id, content_hash):
        try:
            with self.lock:
                if self.closed:
                    return
                row = self.db.execute("SELECT * FROM sources WHERE id=?", (source_id,)).fetchone()
                if row["content_hash"] != content_hash or row["status"] != "queued":
                    return
                settings = self.config.snapshot()
                if not settings["enabled"] or not settings["keySaved"]:
                    return
                text = row["text"][:MAX_ANALYSIS_CHARACTERS]
                key = self.config.key()
                self.db.execute("""UPDATE sources SET status='analyzing',message=?,updated_at=?,
                    analyzed_characters=?,truncated=?,result=NULL,analysis_mode=NULL WHERE id=?""",
                    ("正在分析已导入的文本。", timestamp(), len(text), len(text) < len(row["text"]), source_id))
                self.db.commit()
            result = self.client.analyze(row["kind"], row["title"], text, api_key=key, model=settings["model"])
            message = "分析完成。" if len(text) == len(row["text"]) else "仅分析前 80000 字符，其余内容尚未分析。"
            self._finish(source_id, content_hash, "done", message, result.model_dump_json())
        except AnalysisError as error:
            self._finish(source_id, content_hash, "error", str(error))
        except Exception:
            self._finish(source_id, content_hash, "error", "分析未完成，请检查 AI 设置后重试。")

    def _finish(self, source_id, content_hash, status, message, result=None):
        with self.lock:
            if self.closed:
                return
            self.db.execute("""UPDATE sources SET status=?,message=?,result=?,analysis_mode=?,updated_at=?
                WHERE id=? AND content_hash=? AND status IN ('queued','analyzing')""",
                (status, message, result, "deepseek" if result else None, timestamp(), source_id, content_hash))
            self.db.commit()
