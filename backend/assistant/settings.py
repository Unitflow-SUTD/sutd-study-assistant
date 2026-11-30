import json
from pathlib import Path

from .. import bootstrap  # noqa: F401
from unitflow_otp.vault import WindowsProtector


class AssistantSettings:
    def __init__(self, directory: Path):
        self.path = directory / "settings.json"
        self.key_path = directory / "deepseek-key.bin"
        self.values = {"model": "deepseek-flash", "enabled": False, "autoAnalyzeMail": False}
        if self.path.exists():
            self.values.update(json.loads(self.path.read_text(encoding="utf-8")))

    def snapshot(self):
        return {"provider": "deepseek", **self.values, "keySaved": self.key_path.is_file()}

    def update(self, changes):
        if changes.forgetKey:
            self.key_path.unlink(missing_ok=True)
            self.values["enabled"] = False
        elif changes.apiKey is not None:
            key = changes.apiKey.strip()
            if not key:
                raise ValueError("API Key 不能为空。")
            encrypted = WindowsProtector().protect(key.encode(), b"unitflow-assistant-deepseek-v1")
            temporary = self.key_path.with_suffix(".tmp")
            temporary.write_bytes(encrypted)
            temporary.replace(self.key_path)
        for field in ("model", "enabled", "autoAnalyzeMail"):
            value = getattr(changes, field)
            if value is not None:
                self.values[field] = value
        if not self.key_path.is_file():
            self.values["enabled"] = False
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(self.values, ensure_ascii=False), encoding="utf-8")
        temporary.replace(self.path)

    def key(self):
        return WindowsProtector().unprotect(self.key_path.read_bytes(),
            b"unitflow-assistant-deepseek-v1").decode()
