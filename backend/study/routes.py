from typing import Any, Literal

from fastapi import APIRouter, Body
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from .model import StudyModelError
from .review_cards import register_review_routes
from .workspace import model_error_fields


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Topic(Request):
    id: str = Field(min_length=1, max_length=64)


class NewTopic(Request):
    title: str = Field(default="新对话", max_length=160)
    paths: list[str] = Field(default_factory=list, max_length=100)
    course: str | None = Field(default=None, min_length=1, max_length=2048)
    week: int | None = Field(default=None, ge=0, le=999, strict=True)


class ResumeReading(Request):
    course: str = Field(min_length=1, max_length=2048)
    week: int | None = Field(default=None, ge=0, le=999, strict=True)
    id: str | None = Field(default=None, min_length=1, max_length=64)


class Folder(Request):
    path: str = Field(min_length=1, max_length=32767)


class OpenSource(Topic):
    path: str = Field(min_length=1, max_length=32767)
    sectionId: str | None = Field(default=None, min_length=1, max_length=256)


class PageRef(Request):
    path: str = Field(min_length=1, max_length=32767)
    page: int = Field(ge=1, strict=True)


class PagePreview(Topic, PageRef):
    pass


class Location(Request):
    path: str = Field(min_length=1, max_length=32767)
    id: str = Field(min_length=1, max_length=256)


class Note(Location):
    text: str = Field(max_length=12000)


class Progress(Topic):
    current: Location | None = None
    review: list[Location] = Field(default_factory=list, max_length=2000)
    notes: list[Note] = Field(default_factory=list, max_length=2000)


class PassageAnchor(Location):
    kind: Literal["passage"]
    quote: str = Field(min_length=1, max_length=6000)


class MessageAnchor(Request):
    kind: Literal["example", "hint1", "hint2", "solution", "feedback"]
    messageIndex: int = Field(ge=0, strict=True)


class Ask(Topic):
    language: Literal["zh-CN", "en"] = "zh-CN"
    depth: Literal["quick", "deep"] | None = None
    question: str = Field(min_length=1, max_length=6000)
    mode: Literal["ask", "explain", "quiz", "feedback", "summary", "preview", "homework", "review"] = "ask"
    current: Location | None = None
    page: PageRef | None = None
    anchor: PassageAnchor | MessageAnchor | None = Field(default=None, discriminator="kind")


class Search(Topic):
    query: str = Field(max_length=2000)
    offline: bool = False


def register_study_routes(app, workspace):
    router = APIRouter(prefix="/api/study")

    @app.exception_handler(StudyModelError)
    async def model_error(_request, error):
        status = {"busy": 409, "timeout": 504, "network": 502, "provider": 502, "rate_limit": 429}.get(error.code, 400)
        return JSONResponse({"detail": str(error), **model_error_fields(error)}, status_code=status)

    @router.get("/state")
    def state():
        return workspace.state()

    @router.post("/roots")
    def add_root(data: Folder):
        return workspace.add_root(data.path)

    @router.post("/roots/remove")
    def remove_root(data: Topic):
        return workspace.remove_root(data.id)

    @router.post("/open-source")
    def open_source(data: OpenSource):
        return workspace.open_source(data.id, data.path, data.sectionId)

    @router.post("/page-preview")
    def page_preview(data: PagePreview):
        return workspace.page_image(data.id, data.path, data.page)

    @router.get("/index")
    def index_status():
        return workspace.index_status()

    @router.post("/index")
    def start_index():
        return workspace.start_index()

    @router.patch("/embedding-settings")
    def embedding_settings(changes: Any = Body(default=None)):
        if not isinstance(changes, dict):
            raise ValueError("向量设置需要使用有效的配置。")
        return workspace.configure_embedding(changes)

    @router.post("/start")
    def start(data: NewTopic):
        return workspace.start(data.title, data.paths, data.course, data.week)

    @router.post("/resume-reading")
    def resume_reading(data: ResumeReading):
        return workspace.resume_reading(data.course, data.week, data.id)

    @router.post("/session")
    def session(data: Topic):
        return workspace.session(data.id)

    @router.patch("/progress")
    def progress(data: Progress):
        return workspace.progress(data.id, data.model_dump(exclude_unset=True, exclude={"id"}))

    @router.post("/search")
    def search(data: Search):
        return workspace.search(data.id, data.query, offline=data.offline)

    @router.post("/ask")
    def ask(data: Ask):
        return workspace.ask(data.id, data.question, data.mode, data.current.model_dump() if data.current else None,
                             language=data.language, depth=data.depth,
                             anchor=data.anchor.model_dump() if data.anchor else None,
                             page=data.page.model_dump() if data.page else None)

    @router.post("/ask/start")
    def start_ask(data: Ask):
        return workspace.start_ask(data.id, data.question, data.mode, data.current.model_dump() if data.current else None,
                                   language=data.language, depth=data.depth,
                                   anchor=data.anchor.model_dump() if data.anchor else None,
                                   page=data.page.model_dump() if data.page else None)

    @router.post("/ask/status")
    def ask_status(data: Topic):
        return workspace.ask_status(data.id)

    @router.patch("/settings")
    def settings(changes: Any = Body(default=None)):
        if not isinstance(changes, dict):
            raise ValueError("模型设置需要使用有效的配置。")
        return workspace.model.configure(changes)

    @router.post("/models/refresh")
    def refresh_models():
        return workspace.model.refresh_models()

    @router.post("/models/test-vision")
    def test_vision():
        return workspace.model.test_vision()

    register_review_routes(router, workspace)
    app.include_router(router)
