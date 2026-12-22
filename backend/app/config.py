from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

# Load backend/.env if present
load_dotenv(BASE_DIR / ".env")
load_dotenv(BASE_DIR.parent / ".env")


def detect_stockfish() -> str:
    env_path = os.getenv("STOCKFISH_PATH", "").strip()
    if env_path and Path(env_path).exists():
        return env_path
    found = shutil.which("stockfish")
    if found:
        return found
    for candidate in (
        "/opt/homebrew/bin/stockfish",
        "/usr/local/bin/stockfish",
        "/usr/games/stockfish",
        "/usr/bin/stockfish",
    ):
        if Path(candidate).exists():
            return candidate
    return ""


def normalize_lang(lang: str | None) -> str:
    if not lang:
        return "tr"
    low = lang.strip().lower()
    if low.startswith("en"):
        return "en"
    return "tr"


@dataclass(frozen=True)
class Settings:
    default_lang: str
    supported_langs: tuple[str, ...]
    stockfish_path: str
    default_depth: int
    stockfish_threads: int
    stockfish_hash_mb: int
    gemini_api_key: str
    gemini_model: str
    gemini_fallback_model: str
    gemini_thinking_level: str
    cors_origins: list[str]
    cache_db_path: Path

    @property
    def gemini_enabled(self) -> bool:
        return bool(self.gemini_api_key)


_VALID_THINKING_LEVELS = {"minimal", "low", "medium", "high", "xhigh"}


def get_settings() -> Settings:
    default_lang = normalize_lang(os.getenv("DEFAULT_LANG", "tr"))
    cors_raw = os.getenv(
        "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    )
    cors_origins = [o.strip() for o in cors_raw.split(",") if o.strip()]
    api_key = (
        os.getenv("GEMINI_API_KEY", "").strip()
        or os.getenv("GOOGLE_API_KEY", "").strip()
    )
    raw_level = os.getenv("GEMINI_THINKING_LEVEL", "low").strip().lower()
    thinking_level = raw_level if raw_level in _VALID_THINKING_LEVELS else "low"
    return Settings(
        default_lang=default_lang,
        supported_langs=("tr", "en"),
        stockfish_path=detect_stockfish(),
        default_depth=max(8, min(22, int(os.getenv("DEFAULT_DEPTH", "15")))),
        stockfish_threads=max(1, min(8, int(os.getenv("STOCKFISH_THREADS", "2")))),
        stockfish_hash_mb=max(32, min(1024, int(os.getenv("STOCKFISH_HASH_MB", "128")))),
        gemini_api_key=api_key,
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-4-hydrogen").strip()
        or "gemini-4-hydrogen",
        gemini_fallback_model=os.getenv(
            "GEMINI_FALLBACK_MODEL", "gemini-3.5-flash-lite"
        ).strip(),
        gemini_thinking_level=thinking_level,
        cors_origins=cors_origins,
        cache_db_path=DATA_DIR / "cache.sqlite3",
    )
