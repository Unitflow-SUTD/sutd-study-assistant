from datetime import date
from typing import Annotated, Literal

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, StringConstraints, field_validator

from .mail_service import MailBusy, MailConflict, MailModule


Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


class MailSettingsInput(BaseModel):
    autoSync: bool | None = None
    intervalMinutes: int | None = Field(default=None, ge=1, le=1440)


class TodoCreateInput(BaseModel):
    title: Title
    dueDate: date | None = None


class TodoUpdateInput(BaseModel):
    id: str = Field(min_length=1, max_length=256)
    completed: bool | None = None
    title: Title | None = None
    dueDate: date | None = None

    @field_validator("title", "completed")
    @classmethod
    def present_value(cls, value):
        if value is None:
            raise ValueError("标题和完成状态不能设为空。")
        return value


class TodoDeleteInput(BaseModel):
    id: str = Field(min_length=1, max_length=256)


class ItemDateInput(BaseModel):
    itemId: str = Field(min_length=1, max_length=256)
    expectedRevision: str = Field(pattern=r"^[0-9a-f]{64}$")
    field: Literal["event_start", "event_end", "registration_deadline", "due_at"]
    date: date


def register_mail_routes(app: FastAPI, mail: MailModule):
    @app.exception_handler(MailBusy)
    async def mail_busy(_request, error):
        return JSONResponse({"detail": str(error) or "邮件正在整理，请稍后重试。"}, status_code=409)

    @app.exception_handler(MailConflict)
    async def mail_conflict(_request, error):
        return JSONResponse({"detail": str(error) or "事项已更新，请刷新后重新确认。"}, status_code=409)

    @app.get("/api/mail/state")
    def state():
        return mail.snapshot()

    @app.post("/api/mail/demo")
    def demo():
        mail.connect_demo()
        return {"accepted": True}

    @app.post("/api/mail/connect")
    def connect():
        mail.connect_graph()
        return {"accepted": True}

    @app.post("/api/mail/disconnect")
    def disconnect():
        mail.disconnect()
        return mail.snapshot()

    @app.post("/api/mail/sync")
    def sync():
        mail.sync()
        return {"accepted": True}

    @app.patch("/api/mail/settings")
    def settings(data: MailSettingsInput):
        mail.settings(data.model_dump(exclude_none=True))
        return mail.snapshot()

    @app.post("/api/mail/todos")
    def add_todo(data: TodoCreateInput):
        mail.add_todo(data.title, data.dueDate.isoformat() if data.dueDate else None)
        return mail.snapshot()

    @app.patch("/api/mail/todos")
    def update_todo(data: TodoUpdateInput):
        changes = data.model_dump(mode="json", exclude_unset=True, exclude={"id"})
        mail.update_todo(data.id, changes)
        return mail.snapshot()

    @app.post("/api/mail/todos/delete")
    def delete_todo(data: TodoDeleteInput):
        mail.delete_todo(data.id)
        return mail.snapshot()

    @app.post("/api/mail/review")
    def review(data: ItemDateInput):
        mail.review_item(data.itemId, data.expectedRevision, data.field, data.date.isoformat())
        return mail.snapshot()
