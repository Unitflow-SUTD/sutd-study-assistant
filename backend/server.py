from __future__ import annotations

import json
import os
import socket
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import Body, Depends, FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
import uvicorn

from .service import DemoService, TaskBusy
from .mail_routes import register_mail_routes
from .mail_service import MailModule
from .mail_browser_auth_routes import register_mail_browser_auth_routes
from .assistant import AssistantService
from .assistant.routes import register_assistant_routes
from .study.workspace import StudyWorkspace
from .study.routes import register_study_routes
from unitflow_otp.bindings import BindingStore
from unitflow_otp.contracts import OtpError
from unitflow_otp.school import school_scope


class ConnectInput(BaseModel):
    mode: Literal["school", "demo"] = "school"
    account: str = ""
    password: str = Field(default="", repr=False)
    authRoot: str | None = None
    connectionMethod: Literal["manual", "existing"] | None = None
    rememberPassword: bool = False
    useSavedPassword: bool = Field(default=False, strict=True)
    enableAutoScan: bool = False


class OnboardingInput(BaseModel):
    account: str
    password: str = Field(default="", repr=False)
    rememberPassword: bool = True
    useSavedPassword: bool = Field(default=False, strict=True)
    resumeVerification: bool = False
    enableAutoScan: bool = False


class PasswordDisplayBounds(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    account: str = Field(min_length=1, max_length=128)
    x: int = Field(ge=0, le=1_000_000)
    y: int = Field(ge=0, le=1_000_000)
    width: int = Field(gt=0, le=1_000_000)
    height: int = Field(gt=0, le=1_000_000)


class ScanInput(BaseModel):
    courseIds: list[str] = Field(min_length=1)
    outputDir: str

    @field_validator("outputDir")
    @classmethod
    def output_path(cls, value):
        if not Path(value).is_absolute():
            raise ValueError("请选择完整的资料保存路径。")
        return value


class SettingsInput(BaseModel):
    selectedCourseIds: list[str] | None = None
    outputDir: str | None = None
    intervalMinutes: Literal[1440, 4320, 10080] | None = None
    autoScan: bool | None = None

    @field_validator("outputDir")
    @classmethod
    def output_path(cls, value):
        if value is not None and not Path(value).is_absolute():
            raise ValueError("请选择完整的资料保存路径。")
        return value


def school_account(value: str):
    try:
        return school_scope(value.strip()).account_ref
    except OtpError:
        raise HTTPException(400, "请输入学校登录账号或 SUTD 邮箱。") from None


def existing_binding_root(data: ConnectInput, account: str) -> Path | None:
    # Before connectionMethod existed, selecting an old tool sent authRoot alone.
    if data.connectionMethod != "existing" and data.authRoot is None:
        return None
    if data.mode != "school" or data.connectionMethod == "manual":
        raise HTTPException(400, "请使用「已有登录工具的绑定」导入所选目录。")
    if not data.authRoot or not Path(data.authRoot).is_absolute():
        raise HTTPException(400, "请选择原登录工具所在的完整目录。")
    selected = Path(data.authRoot)
    scope = school_scope(account)
    try:
        for location in (selected, selected / "app"):
            candidate = location / ".unitflow" / "auth"
            if candidate.is_dir() and BindingStore(candidate).has_active(scope):
                return candidate
    except OtpError as error:
        if error.code == "BINDING_BUSY":
            raise HTTPException(409, "原登录工具正在使用这个绑定。请等任务结束后重试。") from None
        raise HTTPException(400, "无法读取已有绑定。请使用原 Windows 用户，并检查所选目录及访问权限后重试。") from None
    except OSError:
        raise HTTPException(400, "无法读取绑定目录。请检查目录的访问权限后重试。") from None
    raise HTTPException(400, "所选目录没有这个学校账号的已验证绑定。请核对账号、重新选择原登录工具目录，或选择连接并读取课程。")


def create_app(root: Path, token: str, *, password_parent=None):
    service = DemoService(root, password_parent=password_parent)
    mail = MailModule(root)
    assistant = AssistantService(root)

    @asynccontextmanager
    async def lifespan(_app):
        _app.state.study.resume_download_index()
        service.start_session_check()
        yield
        if not service.closed:
            service.close()
        _app.state.study.close()
        mail.close()
        assistant.close()

    def authorize(authorization: str = Header(default="")):
        if authorization != "Bearer " + token:
            raise HTTPException(401, "请从 Unitflow 客户端打开。")

    app = FastAPI(title="Unitflow Learning Assistant", lifespan=lifespan, dependencies=[Depends(authorize)], docs_url=None, redoc_url=None)
    app.state.service = service
    app.state.mail = mail
    app.state.assistant = assistant
    register_mail_routes(app, mail)
    register_mail_browser_auth_routes(app, service)
    register_assistant_routes(app, assistant, lambda: Path(service.snapshot()["outputDir"]))
    app.state.study = StudyWorkspace(root / ".unitflow" / "study", lambda: Path(service.snapshot()["outputDir"]),
                                    school_manifest=service.active_school_manifest)
    service.on_materials_saved = app.state.study.queue_downloads
    register_study_routes(app, app.state.study)

    @app.exception_handler(TaskBusy)
    async def busy_error(_request, error):
        return JSONResponse({"detail": str(error)}, status_code=409)

    @app.exception_handler(ValueError)
    async def input_error(_request, error):
        return JSONResponse({"detail": str(error)}, status_code=400)

    @app.exception_handler(OSError)
    async def storage_error(_request, _error):
        return JSONResponse({"detail": "无法保存设置，请检查程序目录是否可写。"}, status_code=500)

    @app.get("/api/state")
    def state():
        return service.snapshot()

    @app.post("/api/connect")
    def connect(data: ConnectInput):
        account = school_account(data.account) if data.mode == "school" else ""
        auth_root = existing_binding_root(data, account)
        service.connect(account, data.password or None, data.mode, auth_root, data.rememberPassword,
                        use_saved_password=data.useSavedPassword, enable_auto_scan=data.enableAutoScan and auth_root is not None)
        data.password = ""
        return {"accepted": True}

    @app.post("/api/onboarding/start")
    def start_onboarding(data: OnboardingInput):
        account = school_account(data.account)
        service.start_onboarding(account, data.password or None, data.rememberPassword, data.resumeVerification,
                                 use_saved_password=data.useSavedPassword, enable_auto_scan=data.enableAutoScan)
        data.password = ""
        return {"accepted": True}

    @app.post("/api/school/restore")
    def restore_school():
        service.restore_school()
        return service.snapshot()

    @app.post("/api/onboarding/confirm")
    def confirm_onboarding():
        service.confirm_onboarding()
        return {"accepted": True}

    @app.post("/api/credentials/forget")
    def forget_password():
        service.forget_password()
        return service.snapshot()

    @app.post("/api/credentials/display")
    def display_password(data: object = Body(default=None)):
        try:
            bounds = PasswordDisplayBounds.model_validate(data)
        except ValidationError:
            return {"visible": service.display_password(None, None)}
        return {"visible": service.display_password(bounds.account, (bounds.x, bounds.y, bounds.width, bounds.height))}

    @app.post("/api/scan")
    def scan(data: ScanInput):
        service.scan(data.courseIds, Path(data.outputDir))
        return {"accepted": True}

    @app.post("/api/scan/resume")
    def resume_scan():
        service.resume_scan()
        return {"accepted": True}

    @app.post("/api/cancel")
    def cancel():
        service.stop()
        return {"accepted": True}

    @app.patch("/api/settings")
    def settings(data: SettingsInput):
        previous_scope = app.state.study.scope() if data.outputDir is not None else None
        service.settings(data.model_dump(exclude_none=True))
        if previous_scope is not None and previous_scope != app.state.study.scope():
            app.state.study.cancel_index(previous_scope)
            app.state.study.resume_download_index()
        return service.snapshot()

    @app.post("/api/disconnect")
    def disconnect():
        service.disconnect()
        return {"accepted": True}

    @app.post("/api/shutdown")
    def shutdown():
        if not service.closed:
            service.close()
        app.state.study.close()
        mail.close()
        assistant.close()
        return {"accepted": True}

    return app


if __name__ == "__main__":
    root = Path(os.environ.get("UNITFLOW_APP_ROOT") or os.environ.get("UNITFLOW_DATA_ROOT") or Path(__file__).resolve().parents[2] / "data")
    token = os.environ["UNITFLOW_API_TOKEN"]
    app = create_app(root, token, password_parent=os.environ.get("UNITFLOW_PASSWORD_PARENT"))
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(128)
    print(json.dumps({"port": listener.getsockname()[1]}), flush=True)
    config = uvicorn.Config(app, log_level="error", access_log=False)
    uvicorn.Server(config).run(sockets=[listener])
