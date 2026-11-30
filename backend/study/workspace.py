"""Local study conversations, immutable reading editions and workspace folder scopes."""
from contextlib import closing, contextmanager
from datetime import datetime, timezone
import base64
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import threading
import uuid

from backend.assistant.materials import PAGE_FORMATS
from .actions import feedback_anchor, resolve_action, turns_in_scope
from .download_index import DownloadIndex
from .guided import Plan, ends_plan, flow_catalog, opening_files, opening_sections, preview_file_rank, resolve_plan
from .library import MAX_INDEX_CHARS, StudyLibrary
from .model import GENERAL_KNOWLEDGE_LABEL, StudyCitationError, StudyModel, StudyModelError, retrieval_question
from .original_pages import OriginalPages
from .workspace_roots import DEFAULT, PRIVATE_FOLDERS, enumerate_workspace, file_key, folder_key, school_folders, snapshot_key, study_week, validate_folder


MODEL_ERRORS_EN = {
    "authentication": "Check the API key and the provider's access permissions.",
    "budget": "The study request reached its retrieval or context limit. Try a narrower question.",
    "busy": "A reply is still in progress. Wait for it to finish.",
    "citation": "The citation could not be verified against the course material. Try again.",
    "disabled": "Save an API key and enable study AI in Settings first.",
    "embedding_response": "The index service could not process the course materials. Check the index settings and try again.",
    "embedding_auth": "Check the embedding API key and its region in Settings.",
    "embedding_local": "The local index could not calculate the course vectors. Check the local index in Settings.",
    "embedding_network": "Could not reach the embedding service. Check your connection and try again.",
    "embedding_rate": "The embedding service reached its rate or usage limit. Try again later.",
    "key": "Save the API key again in Settings.",
    "length": "The model reached its output limit. Try a shorter question or choose another model.",
    "model": "Select an available model in Settings.",
    "network": "Could not reach the model provider. Check your connection and try again.",
    "provider": "The provider could not complete this request. Check model access or try again later.",
    "quota": "The model account has insufficient credit. Check the provider account.",
    "rate_limit": "The model provider's rate or usage limit was reached. Try again later.",
    "response": "The model returned an incomplete or invalid reply. Try again.",
    "timeout": "The study request timed out. Try again.",
    "vision": "Image recognition is unavailable for this model. Check image support in Settings.",
}


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def model_error_fields(error):
    fields = {"code": error.code}
    if isinstance(error, StudyCitationError):
        fields["citationReason"] = error.reason
    return fields


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def save_edition(db, source):
    content = encode(source)
    edition = hashlib.sha256(content.encode("utf-8")).hexdigest()
    db.execute("INSERT OR IGNORE INTO editions VALUES (?,?)", (edition, content))
    return edition


def topic_source(source, mode):
    if mode in ("workspace", "course"):
        if "workspacePath" not in source:  # Editions created before attached folders used plain paths.
            source = {**source, "workspacePath": source["path"], "sourcePath": source["path"], "rootId": DEFAULT}
        return {**source, "path": snapshot_key(source)}
    if mode == "selected":
        return {**source, "week": study_week(source.get("sourcePath", source["path"]))}
    return source


def source_course(source):
    relative = source.get("sourcePath", source["path"])
    if "/" in relative:
        return file_key(source.get("rootId", DEFAULT), relative.split("/", 1)[0])


def page_location(source, number):
    pdf = Path(source["name"]).suffix.lower() == ".pdf"
    return {"path": source["path"], "id": f"{'page' if pdf else 'slide'}-{number}",
            "label": f"第 {number} {'页' if pdf else '张幻灯片'}"}


CLASS_EXAMPLE = re.compile(r"\b(?:examples?|case stud(?:y|ies)|worked problem|walkthrough)\b|例题|算例|案例|示例", re.I)


def with_class_example(sources, hits, discussion, last_passages):
    # A broad search often finds the objective page again. For a worked example,
    # reserve one excerpt for a matching case from the same scoped handouts.
    examples = []
    for source in sources:
        sections = [section for section in source["sections"]
                    if CLASS_EXAMPLE.search(section["text"].lstrip()[:160].partition("\n")[0])]
        if sections:
            examples.append({"path": source["path"], "sections": sections})
    match = StudyLibrary.search(examples, discussion[:2000], limit=1)
    if not match:
        source_terms = last_passages + [hit["text"][:400] for hit in hits[:2]]
        match = StudyLibrary.search(examples, "\n".join(source_terms)[:2000], limit=1)
    if not match:
        return hits
    example = match[0]
    others = [hit for hit in hits if (hit["path"], hit["id"]) != (example["path"], example["id"])]
    return [example, *others[:5]]


class StudyWorkspace:
    def __init__(self, data_dir, library_root, *, school_manifest=None):
        self.data_dir = Path(data_dir).resolve()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.library_root = library_root
        self.school_manifest = school_manifest
        self.library = StudyLibrary(self.data_dir)
        self.original_pages = OriginalPages(self.data_dir)
        self.model = StudyModel(self.data_dir)
        self.database = self.data_dir / "workspace.sqlite3"
        self.replies = {}
        self.lock = threading.RLock()
        self.jobs = {}
        with self.connection() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS topics (
                    id TEXT PRIMARY KEY, root TEXT NOT NULL, title TEXT NOT NULL,
                    editions TEXT NOT NULL, paths TEXT NOT NULL, progress TEXT NOT NULL,
                    messages TEXT NOT NULL, updated TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS topics_root_updated ON topics(root, updated DESC);
                CREATE TABLE IF NOT EXISTS editions (id TEXT PRIMARY KEY, source TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS folders (
                    scope TEXT NOT NULL,id TEXT NOT NULL,path TEXT NOT NULL,path_key TEXT NOT NULL,
                    PRIMARY KEY(scope,id), UNIQUE(scope,path_key)
                );
                CREATE TABLE IF NOT EXISTS indexed_files (
                    scope TEXT NOT NULL,path TEXT NOT NULL,stamp TEXT NOT NULL,edition TEXT NOT NULL,
                    PRIMARY KEY(scope,path)
                );
                CREATE TABLE IF NOT EXISTS index_reports (
                    scope TEXT PRIMARY KEY, stamp TEXT NOT NULL, report TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS course_reading (
                    scope TEXT NOT NULL, course TEXT NOT NULL, edition TEXT NOT NULL, position TEXT NOT NULL,
                    PRIMARY KEY(scope,course)
                );
                CREATE TABLE IF NOT EXISTS original_page_counts (
                    hash TEXT NOT NULL, format TEXT NOT NULL, pages INTEGER NOT NULL,
                    PRIMARY KEY(hash,format)
                );
            """)
            db.execute("BEGIN IMMEDIATE")
            columns = {row["name"] for row in db.execute("PRAGMA table_info(topics)")}
            if "scope_mode" not in columns:
                db.execute("ALTER TABLE topics ADD COLUMN scope_mode TEXT NOT NULL DEFAULT 'selected'")
            if "course" not in columns:
                db.execute("ALTER TABLE topics ADD COLUMN course TEXT")
            if "week" not in columns:
                db.execute("ALTER TABLE topics ADD COLUMN week INTEGER")
                self.migrate_reading(db)
            if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='course_activity'").fetchone():
                db.execute("""CREATE TABLE course_activity (
                    scope TEXT NOT NULL, course TEXT NOT NULL, studied_at TEXT NOT NULL, PRIMARY KEY(scope,course))""")
                # Old topics have one timestamp. Only use ones with a recorded reading position or conversation.
                db.execute("""INSERT INTO course_activity SELECT scope,course,MAX(studied) FROM (
                    SELECT r.scope,r.course,t.updated AS studied FROM course_reading r
                    JOIN topics t ON t.id=json_extract(r.position,'$.topicId') AND t.root=r.scope
                    UNION ALL SELECT root,course,updated FROM topics WHERE course IS NOT NULL AND messages!='[]'
                    ) GROUP BY scope,course""")
        self.downloads = DownloadIndex(self)

    @contextmanager
    def connection(self, *, write=False):
        with closing(sqlite3.connect(self.database, timeout=10)) as db, db:
            db.row_factory = sqlite3.Row
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db

    def scope(self):
        return folder_key(self.library_root())

    def inventory(self, root=None, *, course=None, week=None):
        root = Path(self.library_root() if root is None else root).resolve()
        with self.connection() as db:
            attached = db.execute("SELECT id,path FROM folders WHERE scope=? ORDER BY rowid", (folder_key(root),)).fetchall()
        inventory = enumerate_workspace(root, attached)
        return inventory.for_course(course, week) if course is not None else inventory

    def state(self):
        root = Path(self.library_root()).resolve()
        scope = folder_key(root)
        inventory = self.inventory(root)
        with self.connection() as db:
            rows = db.execute("SELECT id,title,paths,updated,scope_mode,course,week FROM topics WHERE root=? ORDER BY updated DESC", (scope,))
            sessions = [self.summary(row) for row in rows]
            readings = {row[0]: json.loads(row[1]) for row in db.execute(
                "SELECT course,position FROM course_reading WHERE scope=?", (scope,))}
            activity = dict(db.execute("SELECT course,studied_at FROM course_activity WHERE scope=?", (scope,)))
        manifest = self.school_manifest() if self.school_manifest else None
        return {"settings": self.model.settings(), "embedding": self.model.embedding_settings(), "flowCatalog": flow_catalog(),
                "index": self.index_status(inventory), "library": inventory.public_library(),
                "roots": inventory.roots, "sessions": sessions, "courseReadings": readings, "courseActivity": activity,
                "schoolCourseIdByFolder": school_folders(manifest, root, inventory) if manifest else {}}

    def add_root(self, value):
        path = validate_folder(value, self.data_dir)
        scope, key = self.scope(), folder_key(path)
        if scope != key:
            identifier = hashlib.sha256(key.encode("utf-8")).hexdigest()[:24]
            with self.connection(write=True) as db:
                inserted = db.execute("INSERT OR IGNORE INTO folders VALUES (?,?,?,?)", (scope, identifier, str(path), key))
            if inserted.rowcount:
                self.cancel_index(scope)
        return self.state()

    def remove_root(self, identifier):
        if identifier == DEFAULT:
            raise ValueError("默认目录跟随课程资料保存位置，请在设置中更改。")
        scope = self.scope()
        with self.connection(write=True) as db:
            deleted = db.execute("DELETE FROM folders WHERE scope=? AND id=?", (scope, identifier))
        if deleted.rowcount:
            self.cancel_index(scope)
        return self.state()

    @staticmethod
    def summary(row):
        summary = {"id": row["id"], "title": row["title"], "paths": json.loads(row["paths"]),
                   "updatedAt": row["updated"], "scopeMode": row["scope_mode"]}
        if row["course"] is not None:
            summary.update(course=row["course"], courseName=row["course"].rsplit("/", 1)[-1])
        if row["week"] is not None:
            summary["week"] = row["week"]
        return summary

    def source(self, scope, inventory, file, *, refresh=False):
        root = next(Path(item["path"]) for item in inventory.roots if item["id"] == file["rootId"])
        return self.source_at_root(scope, root, file, refresh=refresh)

    def source_at_root(self, scope, root, file, *, refresh=False):
        relative = file["sourcePath"]
        path = (root / relative).resolve()
        if (not path.is_relative_to(root) or not path.is_file()
                or any(part.casefold() in PRIVATE_FOLDERS for part in path.relative_to(root).parts)):
            raise ValueError("资料已移动或不可用，请刷新工作区。")
        key = file["relativePath"]
        if not refresh:
            with self.connection() as db:
                row = db.execute("""SELECT f.edition,e.source FROM indexed_files f JOIN editions e ON e.id=f.edition
                    WHERE f.scope=? AND f.path=? AND f.stamp=?""", (scope, key, file["stamp"])).fetchone()
            if row:
                return row["edition"], json.loads(row["source"])
        source = self.library.index(root, [relative])["sources"][0]
        source.update(path=key, workspacePath=key, rootId=file["rootId"], rootName=file["rootName"], sourcePath=relative)
        with self.connection(write=True) as db:
            edition = save_edition(db, source)
            db.execute("INSERT OR REPLACE INTO indexed_files VALUES (?,?,?,?)", (scope, key, file["stamp"], edition))
        return edition, source

    def stream(self, scope, inventory, references=None, *, cancelled=None, refresh=False):
        for file in inventory.unique_documents():
            if cancelled is not None and (cancelled.is_set() or self.scope() != scope):
                raise InterruptedError("索引更新已取消。")
            try:
                edition, source = self.source(scope, inventory, file, refresh=refresh)
            except (FileNotFoundError, ValueError):
                continue  # Sync can rename a document between enumeration and opening.
            source = topic_source(source, "workspace")
            if references is not None:
                references[source["path"]] = edition
            yield source

    def start(self, title="新对话", paths=None, course=None, week=None):
        title = title.strip() or "新对话"
        paths = list(dict.fromkeys(paths or []))
        mode = "selected" if paths else "workspace"
        root = Path(self.library_root()).resolve()
        scope = folder_key(root)
        editions, keys, current, chars = [], [], None, 0
        if week is not None and course is None:
            raise ValueError("请先选择课程，再选择周次。")
        if course is not None:
            if paths:
                raise ValueError("请选择课程或单独指定资料文件。")
            if not self.inventory(root, course=course, week=week).files:
                raise ValueError("所选课程或周次没有可读资料，请刷新后重新选择。")
            mode = "course"
        if paths:
            inventory = self.inventory(root)
            for key in paths:
                file = inventory.files.get(key)
                if not file or not file["supported"]:
                    raise ValueError("所选资料不在工作区内或格式不可读，请刷新后重新选择。")
                edition, source = self.source(scope, inventory, file)
                chars += sum(len(s["text"]) for s in source["sections"])
                if chars > MAX_INDEX_CHARS:
                    raise ValueError("固定资料范围超过 300 万字，请选较少资料或使用全工作区对话。")
                editions.append(edition)
                keys.append(source["path"])
                if not current and source["sections"]:
                    current = {"path": source["path"], "id": source["sections"][0]["id"]}
        identifier = uuid.uuid4().hex
        progress = {"current": current, "review": [], "notes": []}
        with self.connection(write=True) as db:
            db.execute("""INSERT INTO topics (id,root,title,editions,paths,progress,messages,updated,scope_mode,course,week)
                          VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                       (identifier, scope, title, encode(editions), encode(keys), encode(progress), "[]", timestamp(), mode, course, week))
            return self.load(db, identifier, scope)

    def load(self, db, identifier, scope):
        row = db.execute("SELECT * FROM topics WHERE id=? AND root=?", (identifier, scope)).fetchone()
        if row is None:
            raise ValueError("当前资料目录中找不到这个学习对话。")
        sources = [topic_source(json.loads(db.execute("SELECT source FROM editions WHERE id=?", (edition,)).fetchone()[0]),
                                row["scope_mode"]) for edition in json.loads(row["editions"])]
        topic = {**self.summary(row), "sources": sources, "progress": json.loads(row["progress"]),
                 "messages": json.loads(row["messages"])}
        course = self.topic_course(topic)
        if course:
            if topic["scopeMode"] == "selected":
                topic["selectedCourse"] = course
            topic["courseActivity"] = dict(db.execute(
                "SELECT course,studied_at FROM course_activity WHERE scope=? AND course=?", (scope, course)))
        return topic

    @staticmethod
    def topic_course(topic):
        if topic.get("course"):
            return topic["course"]
        if topic["scopeMode"] == "selected":
            courses = {source_course(source) for source in topic["sources"]}
            if len(courses) == 1:
                return courses.pop()

    @staticmethod
    def record_activity(db, scope, course, topic):
        if course:
            now = timestamp()
            db.execute("INSERT OR REPLACE INTO course_activity VALUES (?,?,?)", (scope, course, now))
            topic["courseActivity"] = {course: now}

    def session(self, identifier):
        with self.connection() as db:
            return self.load(db, identifier, self.scope())

    def _original_file(self, scope, source):
        extension = Path(source["name"]).suffix.lower().lstrip(".")
        if extension not in PAGE_FORMATS or not source["hash"]:
            raise ValueError("这份讲义没有可用的 PDF 或 PowerPoint 原页。")
        root = Path(scope)
        if source.get("rootId", DEFAULT) != DEFAULT:
            with self.connection() as db:
                folder = db.execute("SELECT path FROM folders WHERE scope=? AND id=?",
                                    (scope, source["rootId"])).fetchone()
            if not folder:
                raise ValueError("这份讲义的资料目录已移除。")
            root = Path(folder["path"])
        path = (root / source.get("sourcePath", source["path"])).resolve()
        readable = (root.resolve() == root and path.is_relative_to(root) and path.is_file()
                    and not any(p.casefold() in PRIVATE_FOLDERS for p in path.relative_to(root).parts))
        return path if readable else None, source["hash"], extension

    def _page_count(self, file):
        path, digest, extension = file
        with self.connection() as db:
            row = db.execute("SELECT pages FROM original_page_counts WHERE hash=? AND format=?",
                             (digest, extension)).fetchone()
        if row:
            return row["pages"]
        count = self.original_pages.count(path, digest, extension)
        with self.connection(write=True) as db:
            db.execute("INSERT OR IGNORE INTO original_page_counts VALUES (?,?,?)", (digest, extension, count))
        return count

    def page_image(self, identifier, path, page):
        scope = self.scope()
        with self.connection() as db:
            topic = self.load(db, identifier, scope)
        source = next((s for s in topic["sources"] if s["path"] == path), None)
        if not source:
            raise ValueError("请先在当前课程中打开这份讲义。")
        file = self._original_file(scope, source)
        count = self._page_count(file)
        if type(page) is not int or not 1 <= page <= count:
            raise ValueError("所选页码超出这份讲义的范围。")
        png = self.original_pages.page(*file, page)
        location = page_location(source, page)
        return {"path": path, "page": page, "pageCount": count, "name": source["name"], "label": location["label"],
                "location": {"path": path, "id": location["id"]},
                "dataUrl": "data:image/png;base64," + base64.b64encode(png).decode("ascii")}

    @staticmethod
    def check_locations(sources, locations, db=None):
        available = {(source["path"], section["id"]) for source in sources for section in source["sections"]}
        for path, identifier in {(item["path"], item["id"]) for item in locations} - available:
            source = next((item for item in sources if item["path"] == path), None)
            match = re.fullmatch(r"(?:page|slide)-([1-9][0-9]{0,8})", identifier)
            if db is not None and source and match:
                page = int(match[1])
                extension = Path(source["name"]).suffix.lower().lstrip(".")
                count = db.execute("SELECT pages FROM original_page_counts WHERE hash=? AND format=?",
                                   (source["hash"], extension)).fetchone()
                if count and page <= count["pages"] and page_location(source, page)["id"] == identifier:
                    continue
            raise ValueError("引用的位置不在本对话的资料范围内。")

    @staticmethod
    def save_reading(db, scope, topic_id, edition, source, section):
        course = source_course(source)
        if not course:
            return
        relative = source.get("sourcePath", source["path"])
        position = {"course": course, "topicId": topic_id, "fileName": source["name"],
                    "id": section["id"], "label": section["label"], "week": study_week(relative)}
        db.execute("INSERT OR REPLACE INTO course_reading VALUES (?,?,?,?)", (scope, course, edition, encode(position)))
        return position

    def migrate_reading(self, db):
        rows = db.execute("""SELECT id,root,scope_mode,editions,paths,progress FROM topics
            WHERE json_extract(progress,'$.current.id') IS NOT NULL ORDER BY updated""")
        for row in rows:
            progress = json.loads(row["progress"])
            current, paths = progress["current"], json.loads(row["paths"])
            if current["path"] not in paths:
                continue
            index = paths.index(current["path"])
            edition = json.loads(row["editions"])[index]
            saved = db.execute("SELECT source FROM editions WHERE id=?", (edition,)).fetchone()
            if not saved:
                continue
            source = json.loads(saved[0])
            section = next((s for s in source["sections"] if s["id"] == current["id"]), None)
            if section is None:
                continue
            # Fixed-file chats used to initialize their first page even before the reader opened.
            if row["scope_mode"] == "selected" and index == 0 and section == source["sections"][0]:
                marks = progress.get("notes", []) + progress.get("review", [])
                if not any(m["path"] == current["path"] and m["id"] == current["id"] for m in marks):
                    continue
            self.save_reading(db, row["root"], row["id"], edition, source, section)

    def remember_reading(self, db, scope, topic, current):
        source = next(item for item in topic["sources"] if item["path"] == current["path"])
        section = next((item for item in source["sections"] if item["id"] == current["id"]), None)
        if section is None:
            section = page_location(source, int(current["id"].split("-")[1]))
        # Topic paths and edition IDs are pinned in the same order, including older file versions.
        row = db.execute("SELECT editions FROM topics WHERE id=? AND root=?", (topic["id"], scope)).fetchone()
        edition = json.loads(row["editions"])[topic["paths"].index(current["path"])]
        position = self.save_reading(db, scope, topic["id"], edition, source, section)
        if position:
            topic["courseReading"] = position
            self.record_activity(db, scope, position["course"], topic)

    def resume_reading(self, course, week=None, identifier=None):
        scope = self.scope()
        with self.connection() as db:
            row = db.execute("""SELECT r.edition,r.position,e.source FROM course_reading r JOIN editions e ON e.id=r.edition
                                WHERE r.scope=? AND r.course=?""", (scope, course)).fetchone()
            if not row:
                raise ValueError("这门课还没有阅读记录。")
            position = json.loads(row["position"])
            if week is not None and week != position["week"]:
                raise ValueError("上次阅读的位置不在所选周次内。")
            topic = self.load(db, identifier or position["topicId"], scope)
        if topic.get("course") != course or topic.get("week") != week:
            if identifier:
                raise ValueError("当前对话与所选课程或周次不一致。")
            topic = self.start(position["fileName"], course=course, week=week)
        source = topic_source(json.loads(row["source"]), "course")
        current = {"path": source["path"], "id": position["id"]}
        with self.connection(write=True) as db:
            self.pin(db, scope, topic["id"], {source["path"]: row["edition"]})
            topic = self.load(db, topic["id"], scope)
            topic["progress"]["current"] = current
            topic["updatedAt"] = timestamp()
            db.execute("UPDATE topics SET updated=?,progress=? WHERE id=?",
                       (topic["updatedAt"], encode(topic["progress"]), topic["id"]))
            self.remember_reading(db, scope, topic, current)
            return topic

    def progress(self, identifier, changes):
        scope = self.scope()
        with self.connection(write=True) as db:
            topic = self.load(db, identifier, scope)
            locations = [changes["current"]] if changes.get("current") else []
            self.check_locations(topic["sources"], locations + changes.get("review", []) + changes.get("notes", []), db)
            topic["progress"].update(changes)
            if changes.get("current"):
                self.remember_reading(db, scope, topic, changes["current"])
            topic["updatedAt"] = timestamp()
            db.execute("UPDATE topics SET progress=?,updated=? WHERE id=?",
                       (encode(topic["progress"]), topic["updatedAt"], identifier))
            return topic

    @staticmethod
    def pin(db, scope, identifier, references):
        if not references:
            return
        row = db.execute("SELECT editions,paths FROM topics WHERE id=? AND root=?", (identifier, scope)).fetchone()
        editions, paths = json.loads(row["editions"]), json.loads(row["paths"])
        known = set(paths)
        for key, edition in references.items():
            if key not in known:
                editions.append(edition)
                paths.append(key)
                known.add(key)
        db.execute("UPDATE topics SET editions=?,paths=? WHERE id=? AND root=?",
                   (encode(editions), encode(paths), identifier, scope))

    def open_source(self, identifier, key, section_id=None):
        scope = self.scope()
        with self.connection() as db:
            topic = self.load(db, identifier, scope)
        source = next((item for item in topic["sources"] if item["path"] == key), None)
        references = {}
        if source is None:
            if topic["scopeMode"] == "selected":
                raise ValueError("文件不在本对话选定的资料范围内。")
            inventory = self.inventory(Path(scope), course=topic.get("course"), week=topic.get("week"))
            file = inventory.files.get(key)
            if not file or not file["supported"]:
                raise ValueError("未在当前对话的资料范围内找到该文件。")
            edition, source = self.source(scope, inventory, file)
            source = topic_source(source, "workspace")
            references[source["path"]] = edition
        current = None
        first = source["sections"][0]["id"] if source["sections"] else None
        if (not section_id and Path(source["name"]).suffix.lower().lstrip(".") in PAGE_FORMATS
                and not re.fullmatch(r"(?:page|slide)-1(?:-part-1)?", first or "")):
            try:
                if self._page_count(self._original_file(scope, source)):
                    first = page_location(source, 1)["id"]
            except ValueError:
                pass  # The text edition remains readable if its original cannot be rendered.
        if section_id or first:
            current = {"path": source["path"], "id": section_id or first}
        with self.connection(write=True) as db:
            if current:
                self.check_locations([source], [current], db)
            self.pin(db, scope, identifier, references)
            topic = self.load(db, identifier, scope)
            if current:
                topic["progress"]["current"] = current
                self.remember_reading(db, scope, topic, current)
            topic["updatedAt"] = timestamp()
            db.execute("UPDATE topics SET updated=?,progress=? WHERE id=?",
                       (topic["updatedAt"], encode(topic["progress"]), identifier))
            return topic

    def selected_sources(self, topic, inventory):
        active = {item["id"] for item in inventory.roots if item["available"]}
        return [s for s in topic["sources"] if s.get("rootId", DEFAULT) in active]

    def workspace_hits(self, scope, inventory, query, *, offline=False):
        observed = {}
        hits = self.model.retrieve(self.stream(scope, inventory, observed), query, limit=6, offline=offline,
            on_index=(lambda report: self.record_index(scope, inventory, report)) if inventory.course is None else None)
        return hits, {hit["path"]: observed[hit["path"]] for hit in hits}

    def sources_for_refs(self, refs):
        with self.connection() as db:
            return [topic_source(json.loads(db.execute("SELECT source FROM editions WHERE id=?", (edition,)).fetchone()[0]),
                                 "workspace") for edition in refs.values()]

    def search(self, identifier, query, *, offline=False):
        scope = self.scope()
        with self.connection() as db:
            topic = self.load(db, identifier, scope)
        inventory = self.inventory(Path(scope), course=topic.get("course"), week=topic.get("week"))
        if topic["scopeMode"] == "selected":
            hits = self.model.retrieve(iter(self.selected_sources(topic, inventory)), query, limit=6, offline=offline)
        else:
            hits, refs = self.workspace_hits(scope, inventory, query, offline=offline)
            with self.connection(write=True) as db:
                self.pin(db, scope, identifier, refs)
        originals = {source["path"]: source for source in topic["sources"]}
        for hit in hits:
            key = hit["path"] if topic["scopeMode"] == "selected" else hit["path"].partition("/")[2]
            source = inventory.files.get(key) or originals.get(hit["path"], {})
            hit.update(name=source.get("name", Path(key).name),
                       rootName=source.get("rootName", inventory.roots[0]["name"]),
                       sourcePath=source.get("sourcePath", key))
        return {"hits": hits}

    def _begin_reply(self, identifier, question, mode, current, anchor, page, language, depth):
        question = question.strip()
        if not question:
            raise ValueError("请先输入学习问题。")
        if page is not None and (mode != "ask" or anchor):
            raise ValueError("请在 AI 提问中单独附上需要讲解的这一页。")
        scope = self.scope()
        with self.lock:
            if self.replies.get((scope, identifier), {}).get("status") == "running":
                raise ValueError("这个对话正在生成回复，请稍后再发送。")
            with self.connection(write=True) as db:
                topic = self.load(db, identifier, scope)
                if mode == "summary" and (not current or anchor):
                    raise ValueError("请先打开需要梳理的讲义。")
                if current and page is None:
                    self.check_locations(topic["sources"], [current])
                self.record_activity(db, scope, self.topic_course(topic), topic)
            reply = {"status": "running", "question": question, "mode": mode, "language": language,
                     "previousMessages": len(topic["messages"]), "answer": ""}
            for field, value in (("page", page), ("current", current), ("anchor", anchor), ("depth", depth)):
                if value is not None:
                    reply[field] = value
            self.replies[(scope, identifier)] = reply
            return scope, topic, reply

    def ask(self, identifier, question, mode, current=None, *, anchor=None, page=None, language="zh-CN", depth=None):
        scope, topic, reply = self._begin_reply(identifier, question, mode, current, anchor, page, language, depth)
        return self._run_reply(scope, topic, reply, current, anchor, streaming=False, language=language)

    def start_ask(self, identifier, question, mode, current=None, *, anchor=None, page=None, language="zh-CN", depth=None):
        scope, topic, reply = self._begin_reply(identifier, question, mode, current, anchor, page, language, depth)
        initial = dict(reply)
        worker = threading.Thread(target=self._run_reply, args=(scope, topic, reply, current, anchor),
                                  kwargs={"streaming": True, "language": language}, daemon=True, name="unitflow-study-reply")
        try:
            worker.start()
        except RuntimeError:
            with self.lock:
                self.replies.pop((scope, identifier))
            raise
        return initial

    def ask_status(self, identifier):
        scope = self.scope()
        with self.lock:
            reply = dict(self.replies.get((scope, identifier), {}))
        if not reply:
            return {"status": "idle", "question": "", "answer": ""}
        if reply["status"] == "done":
            with self.connection() as db:
                session = self.load(db, identifier, scope)
            question, answer = session["messages"][-2:]
            return {"status": "done", "question": question["text"], "mode": question["mode"],
                    "answer": answer["text"], "session": session, **({"page": question["page"]} if "page" in question else {})}
        return reply

    def _run_reply(self, scope, topic, reply, current, anchor, *, streaming, language):
        def update(text):
            with self.lock:
                reply["answer"] = text

        try:
            on_text = update if streaming else None
            if "page" in reply:
                session = self._answer_page(scope, topic, reply["question"], reply["page"], on_text, language)
            else:
                session = self._answer_topic(scope, topic, reply["question"], reply["mode"], current, on_text,
                                             anchor, language, reply.get("depth"))
        except Exception as error:
            public_error = error
            fields = {}
            if isinstance(error, StudyModelError):
                fields = model_error_fields(error)
                if language == "en":
                    if isinstance(error, StudyCitationError):
                        public_error = StudyCitationError(error.reason, language=language)
                    elif error.code in MODEL_ERRORS_EN:
                        public_error = StudyModelError(error.code, MODEL_ERRORS_EN[error.code])
            reason = str(public_error) if isinstance(error, (ValueError, StudyModelError)) else (
                "Could not finish generating the reply. Try again." if language == "en" else "生成回答未完成，请重试。")
            with self.lock:
                reply.update(status="error", answer="", error=reason, **fields)
            if not streaming:
                if public_error is not error:
                    raise public_error from error
                raise
            return
        with self.lock:
            # Completed turns are read from SQLite, including any notes saved since generation.
            reply.clear()
            reply["status"] = "done"
        return session

    def _answer_page(self, scope, topic, question, page, on_text, language):
        image = self.page_image(topic["id"], page["path"], page["page"])
        result = self.model.ask_page(question, image, on_text=on_text, language=language)
        attachment = {key: image[key] for key in ("path", "page", "label", "location") if image.get(key) is not None}
        attachment["name"] = image["name"]
        user = {"role": "user", "text": question, "mode": "ask", "citations": [], "page": attachment}
        answer = {"role": "assistant", "text": result["answer"], "mode": "ask", "citations": [], "page": attachment,
                  "knowledgeSource": "page", "model": result["model"], "usage": result["usage"]}
        return self._save_turn(scope, topic, user, answer, {}, first=not topic["messages"])

    def _answer_topic(self, scope, topic, question, mode, current, on_text, anchor, language, depth):
        last = topic["messages"][-1] if topic["messages"] else {}
        saved_plan = last.get("studyPlan")
        if not anchor:
            if mode == "ask" and saved_plan and ends_plan(question):
                user = {"role": "user", "text": question, "mode": mode, "citations": []}
                answer = {**user, "role": "assistant", "workflowNotice": True,
                          "text": "Study flow complete. You can keep asking questions about this course." if language == "en"
                                  else "本次学习流程已结束。你可以继续问这门课的问题。"}
                return self._save_turn(scope, topic, user, answer, {}, first=False)
            plan = resolve_plan(question, mode, topic, language, depth=depth)
            if plan:
                return self._guided_turn(scope, topic, question, plan, on_text, language)
        # Anchored questions and quizzes should retrieve from the same weeks as the running lesson.
        # A document summary is already restricted to the one file explicitly chosen in the reader.
        side_plan = Plan(**saved_plan) if saved_plan and saved_plan["weeks"] is not None and mode != "summary" else None
        inventory = self.inventory(Path(scope), course=topic.get("course"), week=None if side_plan else topic.get("week"))
        sources = self.selected_sources(topic, inventory)
        if side_plan:
            inventory.files = {path: file for path, file in inventory.files.items() if side_plan.includes(file.get("week"))}
            if topic["scopeMode"] == "selected":
                sources = [source for source in sources if side_plan.includes(source["week"])]
        active_paths = {s["path"] for s in sources
                        if topic["scopeMode"] == "selected" or s["workspacePath"] in inventory.files}
        visible = turns_in_scope(topic["messages"], active_paths)
        recent = [msg for msg, allowed in zip(topic["messages"][-12:], visible[-12:])
                  if allowed and (not side_plan or side_plan.same_scope(msg.get("studyPlan")))]
        if anchor is None and mode == "feedback":
            anchor = feedback_anchor(topic["messages"])
        context = resolve_action(topic, anchor, active_paths, visible) if anchor else None
        if context:
            if context["kind"] == "passage":
                current = {"path": context["path"], "id": context["id"]}
            else:
                # A button on an older answer refers to that turn, even after the topic has moved on.
                target = anchor["messageIndex"]
                recent = [topic["messages"][target]]
                if target and topic["messages"][target - 1]["role"] == "user":
                    recent.insert(0, topic["messages"][target - 1])
                current = None
        history = [{"role": msg["role"], "content": msg["text"]} for msg in recent]
        refs, hits = {}, None
        if mode == "summary":
            if current["path"] not in active_paths:
                raise ValueError("这份讲义不在当前资料范围内，请重新打开文件。")
            sources = [source for source in sources if source["path"] == current["path"]]
            # The reader owns this immutable edition. Keep other files, semantic retrieval and chat history
            # out of the request, while appending the result to the existing conversation.
            history, hits = [], []
        elif topic["scopeMode"] != "selected":
            if not self.model.settings()["enabled"]:
                raise StudyModelError("disabled", "请先在设置中开启 AI 助手。")
            query = retrieval_question(question, mode, history, context)
            hits, refs = self.workspace_hits(scope, inventory, query)
            sources = self.sources_for_refs(refs)
            referenced = {ref["path"] for ref in context.get("citations", [])} if context else set()
            if current:
                referenced.add(current["path"])
            pinned = (referenced & active_paths) - refs.keys()
            sources.extend(s for s in topic["sources"] if s["path"] in pinned)
        if current and not any(s["path"] == current["path"] for s in sources):
            current = None
        result = self.model.ask(question, mode, history, sources, current=current, retrieved=hits, on_text=on_text,
                                anchor=context, language=language)
        answer = {"role": "assistant", "text": result["answer"], "mode": mode, "citations": result["citations"],
                  "model": result.get("model"), "usage": result.get("usage")}
        if not answer["citations"]:
            text = answer["text"]
            no_materials = not any(source["sections"] for source in sources)
            if GENERAL_KNOWLEDGE_LABEL.search(text) or (no_materials and "无法从课件确认" not in text
                                                        and "cannot confirm from the course materials" not in text.lower()):
                answer["knowledgeSource"] = "general"
        user = {"role": "user", "text": question, "mode": mode, "citations": []}
        if anchor:
            user["anchor"] = answer["anchor"] = anchor
        if "quizPrompt" in result:
            answer["quizPrompt"] = result["quizPrompt"]
        return self._save_turn(scope, topic, user, answer, refs, first=not history)

    def _guided_turn(self, scope, topic, question, plan, on_text, language):
        course = self.topic_course(topic)
        inventory = self.inventory(Path(scope), course=course)
        selected = topic["scopeMode"] == "selected"
        fixed = {s.get("workspacePath", s["path"]): s for s in self.selected_sources(topic, inventory)} if selected else {}
        if selected:
            files = {key: {"relativePath": key, "sourcePath": s.get("sourcePath", key),
                           "week": s["week"]} for key, s in fixed.items()}
        else:
            files = {key: f for key, f in inventory.files.items() if f["supported"] and
                     (plan.kind == "review" or topic.get("week") is None or topic["week"] == f.get("week"))}
        weeks = sorted({file["week"] for file in files.values() if file.get("week") is not None})
        user = {"role": "user", "text": question, "mode": plan.kind, "citations": [], "studyPlan": plan.saved()}
        answer = {**user, "role": "assistant"}
        refs = {}
        if not course:
            answer.update(workflowNotice=True, text="Choose a course in the message box to start."
                          if language == "en" else "请先在输入框选择要学习的课程，然后再开始。")
        elif plan.weeks is None:
            if language == "en":
                choices = (" Available weeks: " + ", ".join(map(str, weeks)) + "." if weeks
                           else " The materials have no week labels. Choose “All weeks” to use the current selection.")
                answer["text"] = ("Which weeks would you like to review? You can also choose “All weeks”."
                                  if plan.kind == "review" else "Which week would you like to study?") + choices
            else:
                choices = "当前资料标有第 " + "、".join(map(str, weeks)) + " 周。" if weeks else "当前资料没有标注周次，也可以回复「全部」使用当前范围的资料。"
                answer["text"] = ("想复习第几周到第几周？也可以回复「全部」。" if plan.kind == "review" else
                                  "你想学习第几周的内容？可以直接回复「第 3 周」。") + choices
            answer["workflowNotice"] = True
        else:
            inventory.files = {key: f for key, f in files.items() if plan.includes(f.get("week"))}
            if not inventory.files:
                limit = ("在这个对话选定的文件中" if selected else f"在这个第 {topic['week']} 周的对话中"
                         if topic.get("week") is not None and plan.kind != "review" else "在这门课中")
                answer["text"] = f"{limit}没有找到标为{plan.label()}的资料。可以改选周次、回复「复习全部内容」，或先到资料库添加课件。"
                if language == "en":
                    scope_label = "the selected files" if selected else "this course and week" if topic.get("week") is not None else "this course"
                    answer["text"] = (f"No materials for {plan.label(language)} were found in {scope_label}. "
                                      "Choose another week, review all weeks, or add materials to the library.")
                answer["workflowNotice"] = True
            else:
                result, refs = self._guided_answer(scope, topic, inventory, fixed, question, plan, on_text, language)
                if not plan.continuing:
                    user["workflowStart"] = True
                answer.update(text=result["answer"], citations=result["citations"], model=result.get("model"),
                              usage=result.get("usage"))
                if not result["citations"] and GENERAL_KNOWLEDGE_LABEL.search(answer["text"]):
                    answer["knowledgeSource"] = "general"
        return self._save_turn(scope, topic, user, answer, refs, first=not topic["messages"])

    def _guided_answer(self, scope, topic, inventory, fixed, question, plan, on_text, language):
        if not self.model.settings()["enabled"]:
            raise StudyModelError("disabled", "请先在设置中开启 AI 助手。")
        active = {s["path"] for s in topic["sources"] if s.get("workspacePath", s["path"]) in inventory.files}
        history = []
        last_passages = []
        if plan.continuing:
            visible = turns_in_scope(topic["messages"], active)
            for msg, allowed in reversed(list(zip(topic["messages"][-12:], visible[-12:]))):
                if not plan.same_scope(msg.get("studyPlan")):
                    break
                if allowed:
                    history.append({"role": msg["role"], "content": msg["text"]})
                    if plan.advancing and not last_passages and msg["role"] == "assistant":
                        last_passages = [c["quote"] for c in msg["citations"] if c.get("quote")][:2]
                if msg.get("workflowStart"):
                    break
            history.reverse()
        hits, refs, sources = [], {}, []
        if history:
            if plan.advancing:
                # Search with the instructor's terminology even if the chat used another language.
                query = "\n".join([plan.step_title("en"), *last_passages, history[-1]["content"][:1000],
                                   plan.step_instruction()])
            else:
                query = retrieval_question(question, plan.kind, history)
            if fixed:
                sources = [fixed[key] for key in inventory.files]
                hits = self.model.retrieve(sources, query)
            else:
                hits, refs = self.workspace_hits(scope, inventory, query)
                sources = self.sources_for_refs(refs)
            if plan.advancing and plan.uses_class_example():
                discussion = "\n".join(message["content"][:900] for message in history[-2:])
                hits = with_class_example(sources, hits, discussion, last_passages)
        if not hits:
            sources = []
            following = []
            lecture_weeks = set()
            for file in opening_files(inventory.files.values(), plan.kind):
                practice = plan.kind == "preview" and preview_file_rank(file["sourcePath"]) >= 2
                if practice and file.get("week") in lecture_weeks:
                    continue
                if fixed:
                    source = fixed[file["relativePath"]]
                else:
                    try:
                        edition, source = self.source(scope, inventory, file)
                    except (ValueError, FileNotFoundError):
                        continue
                    source = topic_source(source, "course")
                opening = opening_sections(source, plan.kind)
                if opening:
                    hits.append({"path": source["path"], **opening[0]})
                    following.extend({"path": source["path"], **part} for part in opening[1:])
                    if not practice:
                        lecture_weeks.add(file.get("week"))
                    sources.append(source)
                    if not fixed:
                        refs[source["path"]] = edition
                if len(hits) == 6:
                    break
            hits.extend(following[:6 - len(hits)])
        retrieved_paths = {hit["path"] for hit in hits}
        retrieved_weeks = {study_week(source.get("sourcePath", source["path"])) for source in sources
                           if source["path"] in retrieved_paths}
        locale = "en" if language == "en" else "zh"
        details = {**plan.saved(), "course": self.topic_course(topic), "scopeLabel": plan.label(language),
                   "availableWeeks": sorted({f["week"] for f in inventory.files.values() if f.get("week") is not None}),
                   "retrievedWeeks": sorted(retrieved_weeks - {None}),
                   "schedule": [{"title": step[locale], "task": step["task"][locale]}
                                for step in flow_catalog()[plan.kind][plan.depth]],
                   "stepTitle": plan.step_title(language), "stepInstruction": plan.step_instruction(),
                   "stage": "advance" if plan.advancing else "continue" if plan.continuing else "start"}
        if plan.initial_request:
            details["learningRequest"] = plan.initial_request
        return self.model.ask(question, plan.kind, history, sources, retrieved=hits, on_text=on_text, study_plan=details, language=language), refs

    def _save_turn(self, scope, topic, user, answer, refs, *, first):
        # Reader questions and explicit quiz actions use their own prompts, then return to the same step.
        if "studyPlan" not in answer and not answer.get("workflowNotice") and topic["messages"]:
            active_plan = topic["messages"][-1].get("studyPlan")
            if active_plan:
                user["studyPlan"] = answer["studyPlan"] = active_plan
        topic["messages"].extend([user, answer])
        title = user["text"][:56] if topic["title"] in {"新对话", "New chat"} and first else topic["title"]
        identifier = topic["id"]
        with self.connection(write=True) as db:
            self.pin(db, scope, identifier, refs)
            db.execute("UPDATE topics SET messages=?,title=?,updated=? WHERE id=? AND root=?",
                       (encode(topic["messages"]), title, timestamp(), identifier, scope))
            return self.load(db, identifier, scope)

    def cancel_index(self, scope=None):
        with self.lock:
            for key in list(self.jobs):
                if scope is None or scope == key:
                    self.jobs.pop(key)["stop"].set()

    def close(self):
        self.cancel_index()
        self.downloads.close()

    def queue_downloads(self, output_dir, paths):
        self.downloads.enqueue(output_dir, paths)

    def resume_download_index(self):
        self.downloads.resume()

    def configure_embedding(self, changes):
        self.cancel_index()
        config = self.model.configure_embedding(changes)
        if config["provider"] == "local":
            self.resume_download_index()
        return config

    def record_index(self, scope, inventory, report):
        with self.connection(write=True) as db:
            db.execute("INSERT OR REPLACE INTO index_reports VALUES (?,?,?)",
                       (scope, inventory.stamp, encode(report)))

    def index_status(self, inventory=None):
        scope = self.scope() if inventory is None else folder_key(inventory.roots[0]["path"])
        inventory = inventory or self.inventory(Path(scope))
        with self.lock:
            job = self.jobs.get(scope)
            if job:
                return self.downloads.status(dict(job["status"]), scope, inventory)
        config = self.model.embedding_settings()
        initial = {"provider": config["provider"], "model": config["model"], "indexed": 0, "total": 0,
                   "status": "off" if config["provider"] == "off" else "empty"}
        with self.connection() as db:
            row = db.execute("SELECT stamp,report FROM index_reports WHERE scope=?", (scope,)).fetchone()
        if row and initial["status"] != "off":
            report = json.loads(row["report"])
            if report["provider"] == config["provider"] and report["model"] == config["model"]:
                if row["stamp"] == inventory.stamp:
                    return self.downloads.status(report, scope, inventory)
                if any(f["supported"] for f in inventory.files.values()):
                    initial.update(status="partial", message="资料目录发生变化，请更新索引。")
        return self.downloads.status(initial, scope, inventory)

    def start_index(self):
        inventory = self.inventory()
        scope = folder_key(inventory.roots[0]["path"])
        config = self.model.embedding_settings()
        status = {"provider": config["provider"], "model": config["model"], "total": 0, "indexed": 0,
                  "status": "building"}
        if config["provider"] == "off":
            return {**status, "status": "off"}
        with self.lock:
            if scope in self.jobs:
                return dict(self.jobs[scope]["status"])
            if config["provider"] == "local":
                self.downloads.retry_failed(scope)
            job = {"status": status, "stop": threading.Event()}
            self.jobs[scope] = job
            threading.Thread(target=self._index_job, args=(scope, inventory, job), daemon=True,
                             name="unitflow-study-index").start()
        return status

    def _index_job(self, scope, inventory, job):
        def progress(report):
            with self.lock:
                if job["stop"].is_set() or self.scope() != scope:
                    raise InterruptedError()
                job["status"] = {**report, "status": "building"}
        try:
            # A sync tool can replace bytes while preserving size and Windows
            # timestamps. An explicit refresh verifies content hashes again.
            result = self.model.index_materials(self.stream(scope, inventory, cancelled=job["stop"], refresh=True),
                                                progress=progress)
        except InterruptedError:
            result = None
        except (OSError, ValueError, RuntimeError, sqlite3.Error) as error:
            result = {**job["status"], "status": "failed",
                      "message": str(error) if isinstance(error, (StudyModelError, ValueError)) else "资料索引未能完成，请重试。"}
        with self.lock:
            if self.jobs.get(scope) is job:
                try:
                    if result is not None:
                        self.record_index(scope, inventory, result)
                finally:
                    self.jobs.pop(scope)
        self.downloads.kick()
