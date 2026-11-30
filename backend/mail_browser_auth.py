"""Existing EASE credentials for the trusted Electron main process only."""
from . import bootstrap  # noqa: F401
from unitflow_otp.bindings import BindingStore
from unitflow_otp.contracts import OtpError
from unitflow_otp.school import LOGIN_ORIGIN, school_scope


class MailBrowserAuth:
    def __init__(self, service):
        self.service = service

    def status(self):
        with self.service.lock:
            account = self.service.school_account
            if not account:
                return {"account": "", "passwordSaved": False, "otpAvailable": False}
            try:
                store = BindingStore(self.service.school_auth_root)
                return {"account": account, "passwordSaved": self.service.passwords.has(account),
                        "otpAvailable": store.has_active(school_scope(account))}
            except (OtpError, OSError, UnicodeError):
                raise ValueError("无法读取本机学校凭据，请先在 Unitflow 完成学校连接。") from None

    def material(self, kind, account, origin):
        if kind not in {"password", "otp"}:
            raise ValueError("未知的学校验证操作。")
        with self.service.lock:
            if origin != LOGIN_ORIGIN or not account or account != self.service.school_account:
                raise ValueError("学校登录来源或账号不匹配，已停止自动填写。")
            try:
                if kind == "password":
                    password = self.service.passwords.load(account)
                    if not password:
                        raise ValueError("尚未保存学校密码，请先在 Unitflow 连接学校账号。")
                    return {"account": account, "password": password}
                code = BindingStore(self.service.school_auth_root).active.get_code(school_scope(account), origin)
                if code.valid_for < 5:
                    return {"account": account, "retryAfter": code.valid_for}
                return {"account": account, "code": code.value, "validFor": code.valid_for}
            except (OtpError, OSError, UnicodeError):
                raise ValueError("无法读取本机学校凭据，请先在 Unitflow 完成学校连接。") from None
