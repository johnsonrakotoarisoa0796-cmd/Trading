from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import secrets
import sqlite3
import time
from datetime import datetime, timezone
from typing import Annotated, Optional, Union

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field

from .config import ensure_database_parent, settings
from .strategy import Candle, analyse

PASSWORD_ITERATIONS = 310_000
LOGIN_WINDOW_SECONDS = 15 * 60
LOGIN_MAX_FAILURES = 8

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
    conn = sqlite3.connect(settings.database_path, timeout=10)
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
    conn.execute("""CREATE TABLE IF NOT EXISTS dashboard_users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        email TEXT NOT NULL UNIQUE COLLATE NOCASE,
        display_name TEXT NOT NULL,
        password_salt BLOB NOT NULL,
        password_hash BLOB NOT NULL,
        created_at TEXT NOT NULL
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS dashboard_login_attempts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ip_address TEXT NOT NULL,
        attempted_at REAL NOT NULL
    )""")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_dashboard_login_attempts_ip_time "
        "ON dashboard_login_attempts(ip_address, attempted_at)"
    )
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
    if len(settings.jwt_secret) < 32:
        raise HTTPException(status_code=503, detail="dashboard_auth_not_configured")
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


def hash_password(password: str, salt: Optional[bytes] = None) -> tuple[bytes, bytes]:
    actual_salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), actual_salt, PASSWORD_ITERATIONS
    )
    return actual_salt, digest


def client_ip(request: Request) -> str:
    # Use the direct peer address; do not trust arbitrary X-Forwarded-For headers.
    return request.client.host if request.client else "unknown"


def enforce_login_limit(conn: sqlite3.Connection, ip_address: str) -> None:
    cutoff = time.time() - LOGIN_WINDOW_SECONDS
    conn.execute("DELETE FROM dashboard_login_attempts WHERE attempted_at < ?", (cutoff,))
    count = conn.execute(
        "SELECT COUNT(*) FROM dashboard_login_attempts WHERE ip_address=? AND attempted_at>=?",
        (ip_address, cutoff),
    ).fetchone()[0]
    if count >= LOGIN_MAX_FAILURES:
        raise HTTPException(
            status_code=429,
            detail="too_many_login_attempts",
            headers={"Retry-After": str(LOGIN_WINDOW_SECONDS)},
        )


def record_failed_login(conn: sqlite3.Connection, ip_address: str) -> None:
    conn.execute(
        "INSERT INTO dashboard_login_attempts(ip_address, attempted_at) VALUES(?, ?)",
        (ip_address, time.time()),
    )
    conn.commit()


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RegisterRequest(StrictModel):
    display_name: str = Field(min_length=1, max_length=80)
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=12, max_length=256)
    setup_token: str = Field(min_length=32, max_length=256)


class LoginRequest(StrictModel):
    email: str = Field(min_length=5, max_length=254)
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


@app.get("/v1/auth/setup-status")
def auth_setup_status() -> dict[str, bool]:
    conn = database()
    try:
        count = conn.execute("SELECT COUNT(*) FROM dashboard_users").fetchone()[0]
        return {"setup_required": count == 0}
    finally:
        conn.close()


@app.post("/v1/auth/register", status_code=201)
def register(payload: RegisterRequest) -> dict[str, Union[str, int]]:
    display_name = payload.display_name.strip()
    email = payload.email.strip().lower()
    if not display_name:
        raise HTTPException(status_code=422, detail="display_name_required")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(status_code=422, detail="invalid_email")
    if len(settings.jwt_secret) < 32:
        raise HTTPException(status_code=503, detail="dashboard_auth_not_configured")
    expected_setup_token = settings.dashboard_setup_token
    if not expected_setup_token:
        raise HTTPException(status_code=503, detail="account_setup_not_configured")
    if not secrets.compare_digest(payload.setup_token.strip(), expected_setup_token):
        raise HTTPException(status_code=403, detail="invalid_setup_token")

    salt, password_digest = hash_password(payload.password)
    conn = database()
    try:
        # Serialize concurrent first-account registrations. Only one account may
        # ever be created through this public bootstrap endpoint.
        conn.execute("BEGIN IMMEDIATE")
        count = conn.execute("SELECT COUNT(*) FROM dashboard_users").fetchone()[0]
        if count:
            conn.rollback()
            raise HTTPException(status_code=409, detail="account_already_initialized")
        conn.execute(
            "INSERT INTO dashboard_users(email, display_name, password_salt, password_hash, created_at) "
            "VALUES(?,?,?,?,?)",
            (email, display_name, salt, password_digest, utc_now()),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        conn.rollback()
        raise HTTPException(status_code=409, detail="account_already_initialized")
    finally:
        conn.close()

    return {"access_token": issue_token(), "token_type": "bearer", "expires_in": settings.jwt_ttl_minutes * 60}


@app.post("/v1/auth/login")
def login(payload: LoginRequest, request: Request) -> dict[str, Union[str, int]]:
    if len(settings.jwt_secret) < 32:
        raise HTTPException(status_code=503, detail="dashboard_auth_not_configured")

    email = payload.email.strip().lower()
    ip_address = client_ip(request)
    conn = database()
    try:
        enforce_login_limit(conn, ip_address)
        user = conn.execute(
            "SELECT password_salt, password_hash FROM dashboard_users WHERE email=?",
            (email,),
        ).fetchone()

        if user is None:
            # Perform comparable work for unknown accounts to reduce email enumeration.
            hash_password(payload.password, b"trading-ai-dummy")
            record_failed_login(conn, ip_address)
            raise HTTPException(status_code=401, detail="invalid_credentials")

        candidate = hashlib.pbkdf2_hmac(
            "sha256", payload.password.encode("utf-8"),
            bytes(user["password_salt"]), PASSWORD_ITERATIONS
        )
        if not hmac.compare_digest(candidate, bytes(user["password_hash"])):
            record_failed_login(conn, ip_address)
            raise HTTPException(status_code=401, detail="invalid_credentials")

        conn.execute("DELETE FROM dashboard_login_attempts WHERE ip_address=?", (ip_address,))
        conn.commit()
    finally:
        conn.close()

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
