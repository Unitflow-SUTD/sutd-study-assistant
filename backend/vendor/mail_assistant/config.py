import os
from dataclasses import dataclass, field
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv


@dataclass
class Settings:
    mode: str = "demo"
    api_token: str = ""
    data_dir: Path = field(default_factory=lambda: Path("data/demo"))
    lookback_days: int = 30
    timezone: str = "Asia/Singapore"
    ms_client_id: str = ""
    ms_tenant_id: str = "organizations"
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-flash"
    max_body_chars: int = 32000
    cors_origins: list[str] = field(default_factory=list)

    def validate(self):
        if self.mode not in {"demo", "graph", "browser"}:
            raise ValueError("MAIL_MODE must be demo, graph or browser")
        if len(self.api_token) < 24:
            raise ValueError("Set API_TOKEN to at least 24 random characters; run `python -m mail_assistant init`.")
        if not 1 <= self.lookback_days <= 365:
            raise ValueError("LOOKBACK_DAYS must be between 1 and 365")
        if not 2000 <= self.max_body_chars <= 100000:
            raise ValueError("MAX_BODY_CHARS must be between 2000 and 100000")
        ZoneInfo(self.timezone)
        if not self.deepseek_base_url.startswith("https://"):
            raise ValueError("DEEPSEEK_BASE_URL must use HTTPS")
        return self

    @classmethod
    def from_env(cls, *, env_file=None, load_file=True):
        if load_file:
            load_dotenv(dotenv_path=env_file, override=False)
        return cls(
            mode=os.getenv("MAIL_MODE", "demo"), api_token=os.getenv("API_TOKEN", ""),
            data_dir=Path(os.getenv("DATA_DIR", "data/demo")),
            lookback_days=int(os.getenv("LOOKBACK_DAYS", "30")),
            timezone=os.getenv("DEFAULT_TIMEZONE", "Asia/Singapore"),
            ms_client_id=os.getenv("MS_CLIENT_ID", ""),
            ms_tenant_id=os.getenv("MS_TENANT_ID", "organizations"),
            deepseek_api_key=os.getenv("DEEPSEEK_API_KEY", ""),
            deepseek_base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
            deepseek_model=os.getenv("DEEPSEEK_MODEL", "deepseek-flash"),
            max_body_chars=int(os.getenv("MAX_BODY_CHARS", "32000")),
            cors_origins=[s.strip() for s in os.getenv("CORS_ORIGINS", "").split(",") if s.strip()],
        ).validate()
