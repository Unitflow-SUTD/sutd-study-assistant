"""Explicitly enabled Microsoft consent and DPAPI-backed silent renewal."""
from __future__ import annotations

from datetime import datetime, timezone
import os
from pathlib import Path
import re
import secrets
import threading
import time

from . import bootstrap  # noqa: F401
import msal
from mail_assistant.auth import AuthError
from mail_assistant.config import Settings
from unitflow_otp.vault import WindowsProtector


class MailAuth:
    scopes = ["https://graph.microsoft.com/Mail.Read"]

    def __init__(self, root: Path, *, environment=None, app_factory=None):
        env = os.environ if environment is None else environment
        self.enabled = env.get("UNITFLOW_MAIL_LIVE") == "1"
        self.client_id = env.get("UNITFLOW_MAIL_CLIENT_ID", "").strip() if self.enabled else ""
        self.tenant_id = env.get("UNITFLOW_MAIL_TENANT_ID", "organizations").strip() if self.enabled else "organizations"
        self._model_key = env.get("DEEPSEEK_API_KEY", "") if self.enabled else ""
        self._model = env.get("DEEPSEEK_MODEL", "deepseek-flash") if self.enabled else "deepseek-flash"
        self.directory = Path(root) / ".unitflow" / "mail" / "private"
        self.cache_path = self.directory / "microsoft-cache.bin"
        self.key_path = self.directory / "model-key.bin"
        self._app_factory = app_factory or msal.PublicClientApplication
        self._local_token = secrets.token_urlsafe(32)

    @property
    def auth_available(self):
        return bool(self.enabled and self.client_id)

    @property
    def available(self):
        return bool(self.auth_available and (self._model_key or self.key_path.is_file()))

    @property
    def configured(self):
        return self.available and self.cache_path.is_file()

    def settings(self, data_dir: Path):
        self._require_available()
        key = self._model_key or self._read(self.key_path)
        return Settings(mode="graph", api_token=self._local_token, data_dir=Path(data_dir),
                        ms_client_id=self.client_id, ms_tenant_id=self.tenant_id,
                        deepseek_api_key=key, deepseek_model=self._model).validate()

    def authorize(self, on_binding, cancel: threading.Event):
        self._require_auth_available()
        if cancel.is_set():
            raise AuthError("mail_authorization_cancelled")
        app, cache = self._client(fresh=True)
        flow = app.initiate_device_flow(scopes=self.scopes)
        if "user_code" not in flow:
            raise AuthError("device_flow_unavailable_check_school_policy")
        expires = flow.get("expires_at", time.time() + flow.get("expires_in", 900))
        on_binding({"userCode": flow["user_code"], "verificationUrl": flow["verification_uri"],
                    "expiresAt": datetime.fromtimestamp(expires, timezone.utc).isoformat()})
        if cancel.is_set():
            raise AuthError("mail_authorization_cancelled")
        result = app.acquire_token_by_device_flow(
            flow, exit_condition=lambda current: cancel.is_set() or time.time() >= current.get("expires_at", expires))
        if cancel.is_set():
            raise AuthError("mail_authorization_cancelled")
        if "access_token" not in result:
            raise AuthError("authorization_failed_check_school_policy")
        account = self._single_account(app)
        self._save_cache(cache)
        if self._model_key:
            self._write(self.key_path, self._model_key)
        return account.get("username") or account["home_account_id"]

    def token_and_account(self):
        self._require_auth_available()
        app, cache = self._client()
        account = self._single_account(app)
        result = app.acquire_token_silent(self.scopes, account=account)
        self._save_cache(cache)
        if not result or "access_token" not in result:
            raise AuthError("login_required_or_consent_revoked")
        return result["access_token"], account["home_account_id"]

    def forget(self):
        self.cache_path.unlink(missing_ok=True)
        self.key_path.unlink(missing_ok=True)

    def _require_available(self):
        self._require_auth_available()
        if not self.available:
            raise AuthError("mail_configuration_required")

    def _require_auth_available(self):
        if not self.enabled:
            raise AuthError("mail_live_not_enabled")
        if not self.auth_available:
            raise AuthError("mail_configuration_required")
        if not re.fullmatch(r"[A-Za-z0-9.-]+", self.tenant_id):
            raise AuthError("ms_tenant_id_invalid")

    def _client(self, *, fresh=False):
        cache = msal.SerializableTokenCache()
        if not fresh and self.cache_path.is_file():
            cache.deserialize(self._read(self.cache_path))
        app = self._app_factory(self.client_id,
            authority=f"https://login.microsoftonline.com/{self.tenant_id}", token_cache=cache)
        return app, cache

    @staticmethod
    def _single_account(app):
        accounts = app.get_accounts()
        if len(accounts) != 1:
            raise AuthError("login_required_single_account")
        return accounts[0]

    def _save_cache(self, cache):
        if cache.has_state_changed:
            self._write(self.cache_path, cache.serialize())

    def _entropy(self, path):
        return f"unitflow-mail-v1:{self.client_id}:{self.tenant_id}:{path.name}".encode("utf-8")

    def _read(self, path):
        return WindowsProtector().unprotect(path.read_bytes(), self._entropy(path)).decode("utf-8")

    def _write(self, path, value):
        encrypted = WindowsProtector().protect(value.encode("utf-8"), self._entropy(path))
        self.directory.mkdir(parents=True, exist_ok=True)
        path.write_bytes(encrypted)
