import os
import re

import msal


class AuthError(Exception):
    pass


class MicrosoftAuth:
    scopes = ["https://graph.microsoft.com/Mail.Read"]

    def __init__(self, settings):
        if not settings.ms_client_id:
            raise AuthError("ms_client_id_missing")
        if not re.fullmatch(r"[A-Za-z0-9.-]+", settings.ms_tenant_id):
            raise AuthError("ms_tenant_id_invalid")
        self.settings = settings
        self.cache_path = settings.data_dir / "microsoft.token-cache"
        self.cache = msal.SerializableTokenCache()
        if self.cache_path.exists():
            self.cache.deserialize(self.cache_path.read_text())
        self.app = msal.PublicClientApplication(
            settings.ms_client_id,
            authority=f"https://login.microsoftonline.com/{settings.ms_tenant_id}",
            token_cache=self.cache,
        )

    def save_cache(self):
        if self.cache.has_state_changed:
            self.settings.data_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
            temp = self.cache_path.with_suffix(".tmp")
            fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as file:
                file.write(self.cache.serialize())
            os.replace(temp, self.cache_path)

    def login(self):
        flow = self.app.initiate_device_flow(scopes=self.scopes)
        if "user_code" not in flow:
            raise AuthError("device_flow_unavailable_check_school_policy")
        print(flow["message"], flush=True)
        result = self.app.acquire_token_by_device_flow(flow)
        self.save_cache()
        if "access_token" not in result:
            # Never include token responses, credentials, or PII in errors.
            raise AuthError("authorization_failed_check_school_policy")

    def token_and_account(self):
        accounts = self.app.get_accounts()
        if len(accounts) != 1:
            raise AuthError("login_required_single_account")
        result = self.app.acquire_token_silent(self.scopes, account=accounts[0])
        self.save_cache()
        if not result or "access_token" not in result:
            raise AuthError("login_required_or_consent_revoked")
        return result["access_token"], accounts[0]["home_account_id"]
