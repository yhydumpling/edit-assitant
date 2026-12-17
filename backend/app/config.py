from __future__ import annotations

import os
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

if getattr(sys, "frozen", False):
    # PyInstaller 打包后的绿色发行版：exe 所在目录即根目录，方便编辑直接修改 knowledge/ 与 templates/
    ROOT_DIR = Path(sys.executable).resolve().parent
    FRONTEND_DIST_DIR = Path(getattr(sys, "_MEIPASS", ROOT_DIR)) / "frontend_dist"
    if not FRONTEND_DIST_DIR.exists():
        FRONTEND_DIST_DIR = ROOT_DIR / "frontend_dist"
else:
    ROOT_DIR = Path(__file__).resolve().parents[2]
    FRONTEND_DIST_DIR = ROOT_DIR / "frontend" / "dist"

KNOWLEDGE_DIR = ROOT_DIR / "knowledge"
SKILLS_DIR = ROOT_DIR / "skills"
TEMPLATES_DIR = ROOT_DIR / "templates"
DATA_DIR = ROOT_DIR / "data" if getattr(sys, "frozen", False) else ROOT_DIR / "backend" / "data"
UPLOADS_DIR = DATA_DIR / "uploads"
EXPORTS_DIR = DATA_DIR / "exports"
CUSTOM_TEMPLATES_DIR = DATA_DIR / "custom_templates"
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


APP_VERSION = "v0.7.0"
GITHUB_REPO = "yhydumpling/edit-assitant"

class Settings:
    def __init__(self) -> None:
        self.deepseek_api_key: str = os.getenv("DEEPSEEK_API_KEY", "")
        self.deepseek_base_url: str = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")
        self.deepseek_model: str = os.getenv("DEEPSEEK_MODEL", "deepseek-flash")
        self.deepseek_pro_model: str = os.getenv("DEEPSEEK_PRO_MODEL", "deepseek-flash")
        self.fast_no_thinking: bool = os.getenv("FAST_NO_THINKING", "true").lower() == "true"
        self.prefer_offpeak: bool = os.getenv("PREFER_OFFPEAK", "false").lower() == "true"
        self.search_provider: str = os.getenv("SEARCH_API_PROVIDER", "none")
        self.search_api_key: str = os.getenv("SEARCH_API_KEY", "")
        self.update_mirror: str = os.getenv("UPDATE_MIRROR", "")
        self._load_saved()

    def _load_saved(self) -> None:
        cfg_file = DATA_DIR / "settings.json"
        if not cfg_file.exists():
            return
        import json
        saved = json.loads(cfg_file.read_text(encoding="utf-8"))
        for k, v in saved.items():
            if hasattr(self, k) and v is not None:
                setattr(self, k, v)

    def save(self) -> None:
        import json
        ensure_dirs()
        data = {
            "deepseek_api_key": self.deepseek_api_key,
            "deepseek_base_url": self.deepseek_base_url,
            "deepseek_model": self.deepseek_model,
            "deepseek_pro_model": self.deepseek_pro_model,
            "fast_no_thinking": self.fast_no_thinking,
            "prefer_offpeak": self.prefer_offpeak,
            "search_provider": self.search_provider,
            "search_api_key": self.search_api_key,
            "update_mirror": self.update_mirror,
        }
        (DATA_DIR / "settings.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


settings = Settings()


def ensure_dirs() -> None:
    for d in (DATA_DIR, UPLOADS_DIR, EXPORTS_DIR, CUSTOM_TEMPLATES_DIR):
        d.mkdir(parents=True, exist_ok=True)


def is_offpeak_beijing(now: datetime | None = None) -> bool:
    """DeepSeek V4 空闲半价时段（北京时间：周末全天，工作日 12:00-14:00 及 18:00-次日09:00）。"""
    tz = timezone(timedelta(hours=8))
    dt = now.astimezone(tz) if now else datetime.now(tz)
    if dt.weekday() >= 5:
        return True
    hour = dt.hour
    return hour < 9 or (12 <= hour < 14) or hour >= 18
