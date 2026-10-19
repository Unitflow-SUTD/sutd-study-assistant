"""Read-only Blackboard Ultra source adapter, adapted from edimlib/ultraapi.py.

Endpoints are inherited from the prototype and still require school validation.
No password handling, school writes, or arbitrary external URL fetching.
"""

from __future__ import annotations

from urllib.parse import quote, urljoin, urlsplit

from .models import Attachment, ConnectionState as State, Course, Progress, SyncError
from .session import failure


def identifier(value):
    if not isinstance(value, str) or not value or len(value) > 512:
        raise failure(State.UNKNOWN, "SOURCE_SCHEMA", "The school API did not provide a valid source ID.")
    return quote(value, safe="")


def text(value):
    return value if isinstance(value, str) else ""


class UltraApi:
    def __init__(self, session):
        self.session = session
        self.base = session.settings.base_url
        self.api = self.base + "/learn/api/public/v1"
        self.errors = []

    def _results(self, url):
        rows, visited = [], set()
        while url:
            self.session.check_cancelled()
            parsed = urlsplit(url)
            if (parsed.scheme != "https" or parsed.netloc != urlsplit(self.base).netloc
                    or parsed.username or parsed.password or parsed.fragment
                    or not parsed.path.startswith("/learn/api/") or url in visited
                    or len(visited) >= 1000):
                raise failure(State.UNKNOWN, "UNSAFE_PAGINATION", "Scanning stopped because the school returned an unsafe pagination link.")
            visited.add(url)
            data = self.session.json(url)
            batch = data.get("results")
            if not isinstance(batch, list) or any(not isinstance(row, dict) for row in batch):
                raise failure(State.UNKNOWN, "SOURCE_SCHEMA", "The school API list format has changed.")
            rows.extend(batch)
            paging = data.get("paging") or {}
            if not isinstance(paging, dict):
                raise failure(State.UNKNOWN, "SOURCE_SCHEMA", "The school API returned unrecognised pagination data.")
            next_page = paging.get("nextPage")
            if isinstance(next_page, dict):
                next_page = next_page.get("href")
            if next_page is not None and not isinstance(next_page, str):
                raise failure(State.UNKNOWN, "SOURCE_SCHEMA", "The school API returned an unrecognised pagination URL.")
            url = urljoin(url, next_page) if next_page else ""
        return rows

    def _record_error(self, stage, course_id, content_id, error, fatal=True):
        self.errors.append({"stage": stage, "courseId": course_id, "contentId": content_id,
                            "code": error.status.code, "fatal": fatal})

    def list_courses(self):
        courses, seen = [], set()
        for membership in self._results(self.api + "/users/me/courses"):
            course_id = membership.get("courseId")
            encoded = identifier(course_id)
            if course_id in seen:
                continue
            seen.add(course_id)
            name = text(membership.get("name")).strip()
            if not name:
                try:
                    name = text(self.session.json(self.api + "/courses/" + encoded).get("name")).strip()
                except SyncError as exc:
                    if exc.status.state != State.PERMISSION_DENIED:
                        raise
                    self._record_error("COURSE_NAME", course_id, "", exc, fatal=False)
            courses.append(Course(course_id, name or course_id))
        return tuple(sorted(courses, key=lambda course: (course.name.casefold(), course.id)))

    def discover(self, courses):
        refs, seen = [], set()
        for course in courses:
            self.session.on_progress(Progress("DISCOVERING", message=f"Scanning course: {course.name}"))
            cid = identifier(course.id)
            try:
                items = self._results(f"{self.api}/courses/{cid}/contents?recursive=true")
            except SyncError as exc:
                if exc.status.state != State.PERMISSION_DENIED:
                    raise
                self._record_error("CONTENTS", course.id, "", exc)
                continue
            by_id = {}
            for item in items:
                identifier(item.get("id"))
                by_id[item["id"]] = item
            for item in items:
                self.session.check_cancelled()
                handler = item.get("contentHandler") or {}
                if not isinstance(handler, dict):
                    raise failure(State.UNKNOWN, "SOURCE_SCHEMA", "The school API returned an unrecognised content type.")
                kind = text(handler.get("id"))
                if kind == "resource/x-bb-folder":
                    continue
                iid = identifier(item["id"])
                attachment_base = f"{self.api}/courses/{cid}/contents/{iid}/attachments"
                try:
                    attachments = self._results(attachment_base)
                except SyncError as exc:
                    if exc.status.code == "ATTACHMENTS_UNSUPPORTED":
                        continue
                    if exc.status.state != State.PERMISSION_DENIED:
                        raise
                    self._record_error("ATTACHMENTS", course.id, item["id"], exc)
                    continue
                if not attachments:
                    continue
                hint = ""
                try:
                    detail = self.session.json(f"{self.base}/learn/api/v1/courses/{cid}/contents/{iid}")
                    body = detail.get("body") or {}
                    if isinstance(body, dict):
                        hint = text(body.get("displayText")) or text(body.get("rawText"))
                    hint = " ".join((hint or text(detail.get("description"))).split())[:400]
                except SyncError as exc:
                    if exc.status.code == "CANCELLED" or exc.status.state in (State.NEEDS_LOGIN, State.NETWORK_ERROR):
                        raise
                    self._record_error("DESCRIPTION", course.id, item["id"], exc, fatal=False)
                for attachment in attachments:
                    aid = identifier(attachment.get("id"))
                    name = text(attachment.get("fileName")).strip()
                    if not name:
                        raise failure(State.UNKNOWN, "SOURCE_SCHEMA", "Scanning stopped because a school attachment has no filename.")
                    key = (course.id, item["id"], attachment["id"])
                    if key in seen:
                        continue
                    seen.add(key)
                    refs.append(Attachment(course.id, course.name, item["id"], attachment["id"],
                                           f"{attachment_base}/{aid}/download", name,
                                           ancestor_titles(by_id, item), text(item.get("title")), hint, kind))
        return tuple(refs)


def ancestor_titles(by_id, item):
    titles, visited = [], set()
    parent_id = item.get("parentId")
    while isinstance(parent_id, str) and parent_id in by_id and parent_id not in visited:
        visited.add(parent_id)
        parent = by_id[parent_id]
        title = text(parent.get("title")).strip()
        if title:
            titles.append(title)
        parent_id = parent.get("parentId")
        if len(visited) >= 30:
            break
    return tuple(reversed(titles))
