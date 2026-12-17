from __future__ import annotations

import os
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
KNOWLEDGE_DIR = ROOT_DIR / "knowledge"
TEMPLATES_DIR = ROOT_DIR / "templates"
DATA_DIR = ROOT_DIR / "backend" / "data"
UPLOADS_DIR = DATA_DIR / "uploads"
EXPORTS_DIR = DATA_DIR / "exports"
DB_PATH = DATA_DIR / "editorial.db"


def _load_dotenv() -> None:
    env_file = ROOT_DIR / ".env"
    if not env_file.exists():
        return
    for raw in env_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        os.environ.setdefault(key.strip(), val.strip())


_load_dotenv()


class Settings:
    def __init__(self) -> None:
        self.deepseek_api_key: str = os.getenv("DEEPSEEK_API_KEY", "")
        self.deepseek_base_url: str = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")
        self.deepseek_model: str = os.getenv("DEEPSEEK_MODEL", "deepseek-flash")
        self.deepseek_pro_model: str = os.getenv("DEEPSEEK_PRO_MODEL", "deepseek-flash")
        self.prefer_offpeak: bool = os.getenv("PREFER_OFFPEAK", "false").lower() == "true"
        self.search_provider: str = os.getenv("SEARCH_API_PROVIDER", "none")
        self.search_api_key: str = os.getenv("SEARCH_API_KEY", "")


settings = Settings()


def ensure_dirs() -> None:
    for d in (DATA_DIR, UPLOADS_DIR, EXPORTS_DIR):
        d.mkdir(parents=True, exist_ok=True)


def is_offpeak_beijing(now: datetime | None = None) -> bool:
    """DeepSeek V4 空闲半价时段（北京时间：周末全天，工作日 12:00-14:00 及 18:00-次日09:00）。"""
    tz = timezone(timedelta(hours=8))
    dt = now.astimezone(tz) if now else datetime.now(tz)
    if dt.weekday() >= 5:
        return True
    hour = dt.hour
    return hour < 9 or (12 <= hour < 14) or hour >= 18
