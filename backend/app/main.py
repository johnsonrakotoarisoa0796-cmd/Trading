from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import sqlite3
import time
from datetime import datetime, timezone
from typing import Annotated, Optional, Union

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field

from .config import ensure_database_parent, settings
from .strategy import Candle, analyse

app = FastAPI(
    title="Trading AI Core",
    version="0.1.0",
    docs_url="/docs" if settings.app_env != "production" else None,
    redoc_url=None,
    openapi_url="/openapi.json" if settings.app_env != "production" else None,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type", "X-Bridge-Key"],
)
bearer = HTTPBearer(auto_error=False)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def database() -> sqlite3.Connection:
    ensure_database_parent()
    conn = sqlite3.connect(settings.database_path)
    conn.row_factory = sqlite3.Row
    conn.execute("""CREATE TABLE IF NOT EXISTS heartbeats (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        received_at TEXT NOT NULL, symbol TEXT NOT NULL,
        account_mode TEXT NOT NULL, server TEXT NOT NULL,
        balance REAL NOT NULL, equity REAL NOT NULL
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS signals (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        created_at TEXT NOT NULL, symbol TEXT NOT NULL,
        decision TEXT NOT NULL, score REAL NOT NULL,
        confidence REAL NOT NULL, reasons TEXT NOT NULL,
        bars_used INTEGER NOT NULL
    )""")
    conn.commit()
    return conn


def require_bridge(
    x_bridge_key: Annotated[Optional[str], Header(alias="X-Bridge-Key")] = None,
) -> None:
    expected = settings.bridge_api_key
    if not expected or not x_bridge_key or not secrets.compare_digest(x_bridge_key, expected):
        raise HTTPException(status_code=401, detail="invalid_bridge_credentials")


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def issue_token() -> str:
    now = int(time.time())
    payload = {"sub": "dashboard", "iat": now, "exp": now + settings.jwt_ttl_minutes * 60}
    body = b64(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = b64(hmac.new(settings.jwt_secret.encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest())
    return body + "." + sig


def verify_token(token: str) -> bool:
    try:
        body, signature = token.split(".", 1)
        expected = b64(hmac.new(settings.jwt_secret.encode("utf-8"), body.encode("ascii"), hashlib.sha256).digest())
        if not hmac.compare_digest(signature, expected):
            return False
        padded = body + "=" * (-len(body) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded))
        return payload.get("sub") == "dashboard" and int(payload.get("exp", 0)) > int(time.time())
    except (ValueError, TypeError, json.JSONDecodeError):
        return False


def require_dashboard(
    credentials: Annotated[Optional[HTTPAuthorizationCredentials], Depends(bearer)] = None,
) -> None:
    if credentials is None or credentials.scheme.lower() != "bearer" or not verify_token(credentials.credentials):
        raise HTTPException(status_code=401, detail="dashboard_login_required")


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LoginRequest(StrictModel):
    password: str = Field(min_length=1, max_length=256)


class Heartbeat(StrictModel):
    symbol: str = Field(min_length=1, max_length=32)
    account_mode: str = Field(min_length=1, max_length=16)
    server: str = Field(default="", max_length=128)
    balance: float = Field(ge=0, allow_inf_nan=False)
    equity: float = Field(ge=0, allow_inf_nan=False)


class CandleIn(StrictModel):
    time: int = Field(gt=0)
    open: float = Field(gt=0, allow_inf_nan=False)
    high: float = Field(gt=0, allow_inf_nan=False)
    low: float = Field(gt=0, allow_inf_nan=False)
    close: float = Field(gt=0, allow_inf_nan=False)
    volume: float = Field(ge=0, allow_inf_nan=False)


class CandleBatch(StrictModel):
    symbol: str = Field(min_length=1, max_length=32)
    timeframe: str = Field(default="M15", pattern="^M15$")
    candles: list[CandleIn] = Field(min_length=30, max_length=500)


@app.get("/health")
def health() -> dict[str, object]:
    return {"status": "ok", "mode": "DEMO_ONLY", "execution_enabled": False, "version": "0.1.0"}


@app.post("/v1/auth/login")
def login(payload: LoginRequest) -> dict[str, Union[str, int]]:
    if len(settings.jwt_secret) < 32 or not settings.dashboard_password:
        raise HTTPException(status_code=503, detail="dashboard_auth_not_configured")
    if not secrets.compare_digest(payload.password, settings.dashboard_password):
        raise HTTPException(status_code=401, detail="invalid_credentials")
    return {"access_token": issue_token(), "token_type": "bearer", "expires_in": settings.jwt_ttl_minutes * 60}


@app.post("/v1/bridge/heartbeat", dependencies=[Depends(require_bridge)])
def heartbeat(payload: Heartbeat) -> dict[str, Union[str, bool]]:
    if payload.account_mode.lower() != "demo":
        raise HTTPException(status_code=403, detail="only_demo_accounts_are_allowed")
    if payload.symbol not in settings.allowed_symbols:
        raise HTTPException(status_code=403, detail="symbol_not_allowed")
    conn = database()
    try:
        conn.execute(
            "INSERT INTO heartbeats(received_at,symbol,account_mode,server,balance,equity) VALUES(?,?,?,?,?,?)",
            (utc_now(), payload.symbol, "demo", payload.server, payload.balance, payload.equity),
        )
        conn.commit()
    finally:
        conn.close()
    return {"status": "accepted", "mode": "DEMO_ONLY", "execution_enabled": False}


@app.post("/v1/market/candles", dependencies=[Depends(require_bridge)])
def ingest_candles(payload: CandleBatch) -> dict[str, object]:
    if payload.symbol not in settings.allowed_symbols:
        raise HTTPException(status_code=403, detail="symbol_not_allowed")
    ordered = sorted(payload.candles, key=lambda row: row.time)
    if len({row.time for row in ordered}) != len(ordered):
        raise HTTPException(status_code=422, detail="duplicate_candle_timestamps")
    for row in ordered:
        if row.high < max(row.open, row.close, row.low) or row.low > min(row.open, row.close, row.high):
            raise HTTPException(status_code=422, detail="invalid_ohlc_relationship")
    signal = analyse(payload.symbol, [Candle(**row.model_dump()) for row in ordered])
    conn = database()
    try:
        conn.execute(
            "INSERT INTO signals(created_at,symbol,decision,score,confidence,reasons,bars_used) VALUES(?,?,?,?,?,?,?)",
            (utc_now(), signal.symbol, signal.decision, signal.score, signal.confidence,
             json.dumps(signal.reasons), signal.bars_used),
        )
        conn.commit()
    finally:
        conn.close()
    return {
        "status": "analysed", "symbol": signal.symbol, "decision": signal.decision,
        "score": signal.score, "confidence": signal.confidence,
        "reasons": list(signal.reasons), "bars_used": signal.bars_used,
        "execution_enabled": False,
    }


@app.get("/v1/dashboard/status", dependencies=[Depends(require_dashboard)])
def dashboard_status() -> dict[str, object]:
    conn = database()
    try:
        rows = conn.execute(
            "SELECT h.* FROM heartbeats h INNER JOIN "
            "(SELECT symbol, MAX(id) AS max_id FROM heartbeats GROUP BY symbol) latest "
            "ON h.id=latest.max_id ORDER BY h.symbol"
        ).fetchall()
        counts = conn.execute("SELECT symbol, COUNT(*) AS n FROM signals GROUP BY symbol").fetchall()
    finally:
        conn.close()
    return {
        "api": "online", "mode": "DEMO_ONLY", "execution_enabled": False,
        "allowed_symbols": list(settings.allowed_symbols),
        "heartbeats": [dict(row) for row in rows],
        "signal_counts": {row["symbol"]: row["n"] for row in counts},
    }


@app.get("/v1/dashboard/signals", dependencies=[Depends(require_dashboard)])
def dashboard_signals() -> dict[str, object]:
    conn = database()
    try:
        rows = conn.execute("SELECT * FROM signals ORDER BY id DESC LIMIT 50").fetchall()
    finally:
        conn.close()
    items = []
    for row in rows:
        item = dict(row)
        item["reasons"] = json.loads(item["reasons"])
        items.append(item)
    return {"items": items}


# No order endpoint exists in this release. Do not add order execution before
# independent backtesting, forward demo validation, and a separate safety review.
