from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


def csv_env(name: str, default: str) -> tuple[str, ...]:
    return tuple(x.strip() for x in os.getenv(name, default).split(",") if x.strip())


@dataclass(frozen=True)
class Settings:
    app_env: str = os.getenv("APP_ENV", "development")
    database_path: str = os.getenv("DATABASE_PATH", "./trading_ai.sqlite3")
    allowed_symbols: tuple[str, ...] = csv_env("ALLOWED_SYMBOLS", "EURUSD,XAUUSD")
    bridge_api_key: str = os.getenv("BRIDGE_API_KEY", "")
    dashboard_password: str = os.getenv("DASHBOARD_PASSWORD", "")
    dashboard_setup_token: str = os.getenv("DASHBOARD_SETUP_TOKEN", "")
    jwt_secret: str = os.getenv("JWT_SECRET", "")
    jwt_ttl_minutes: int = int(os.getenv("JWT_TTL_MINUTES", "240"))
    cors_origins: tuple[str, ...] = csv_env("CORS_ORIGINS", "http://localhost:5173")


settings = Settings()


def ensure_database_parent() -> None:
    path = Path(settings.database_path)
    path.parent.mkdir(parents=True, exist_ok=True)
