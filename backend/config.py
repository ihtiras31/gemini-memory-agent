from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from dotenv import load_dotenv, set_key

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = Path(__file__).resolve().parent
ROOT_ENV_PATH = PROJECT_ROOT / ".env"
BACKEND_ENV_PATH = BACKEND_DIR / ".env"


def _load_env_files() -> None:
    if ROOT_ENV_PATH.exists():
        load_dotenv(ROOT_ENV_PATH, override=False)
    if BACKEND_ENV_PATH.exists():
        load_dotenv(BACKEND_ENV_PATH, override=True)


_load_env_files()


@dataclass
class Settings:
    gemini_api_key: str
    chat_model: str
    embed_model: str
    db_path: str
    alpha: float = 0.55
    beta: float = 0.25
    gamma: float = 0.20
    decay_lambda: float = 0.05

    @classmethod
    def from_env(cls) -> "Settings":
        default_db = str(PROJECT_ROOT / "data" / "mnemo.db")
        return cls(
            gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
            chat_model=os.getenv("GEMINI_CHAT_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash",
            embed_model=os.getenv("GEMINI_EMBED_MODEL", "gemini-embedding-001").strip() or "gemini-embedding-001",
            db_path=os.getenv("MNEMO_DB_PATH", default_db).strip() or default_db,
        )

    def persist_api_key(self, api_key: str) -> None:
        env_target = ROOT_ENV_PATH
        if not env_target.exists():
            env_target.write_text("", encoding="utf-8")
        set_key(str(env_target), "GEMINI_API_KEY", api_key)


settings = Settings.from_env()
