"""Private school credential bridge used only by Electron's main process."""
from typing import Literal

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .mail_browser_auth import MailBrowserAuth


class BrowserCredentialInput(BaseModel):
    kind: Literal["password", "otp"]
    account: str = Field(min_length=1, max_length=128)
    origin: Literal["https://ease.sutd.edu.sg"]


def register_mail_browser_auth_routes(app: FastAPI, service):
    auth = MailBrowserAuth(service)

    @app.get("/api/mail/browser-auth")
    def status():
        return JSONResponse(auth.status(), headers={"Cache-Control": "no-store"})

    # This route is deliberately absent from the renderer IPC route allowlist.
    @app.post("/api/mail/browser-auth")
    def material(data: BrowserCredentialInput):
        return JSONResponse(auth.material(data.kind, data.account, data.origin),
                            headers={"Cache-Control": "no-store"})
