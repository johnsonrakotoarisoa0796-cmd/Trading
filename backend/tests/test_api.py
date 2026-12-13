from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

import app.main as main


SETUP_TOKEN = "test-only-setup-token-value-000000000000"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "settings", replace(
        main.settings,
        database_path=str(tmp_path / "trading.sqlite3"),
        bridge_api_key="test-bridge-key",
        dashboard_password="legacy-password-is-not-used",
        dashboard_setup_token=SETUP_TOKEN,
        jwt_secret="x" * 48,
        allowed_symbols=("EURUSD", "XAUUSD"),
    ))
    return TestClient(main.app)


def headers():
    return {"X-Bridge-Key": "test-bridge-key"}


def candles():
    rows = []
    price = 1.10
    for i in range(60):
        close = price + 0.0001
        rows.append({"time": 1_700_000_000 + i * 900, "open": price,
                     "high": close + 0.0001, "low": price - 0.0001,
                     "close": close, "volume": 100})
        price = close
    return rows


def create_account(client):
    return client.post("/v1/auth/register", json={
        "display_name": "Trading Owner",
        "email": "owner@example.com",
        "password": "StrongPassword!2026",
        "setup_token": SETUP_TOKEN,
    })


def test_health_is_demo_only(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["mode"] == "DEMO_ONLY"
    assert response.json()["execution_enabled"] is False


def test_setup_status_requires_first_account(client):
    response = client.get("/v1/auth/setup-status")
    assert response.status_code == 200
    assert response.json() == {"setup_required": True}


def test_first_account_can_register_and_get_token(client):
    response = create_account(client)
    assert response.status_code == 201
    assert response.json()["token_type"] == "bearer"
    assert response.json()["access_token"]
    assert client.get("/v1/auth/setup-status").json() == {"setup_required": False}


def test_registration_requires_one_time_setup_token(client):
    response = client.post("/v1/auth/register", json={
        "display_name": "Trading Owner",
        "email": "owner@example.com",
        "password": "StrongPassword!2026",
        "setup_token": "wrong-setup-token-value-000000000000",
    })
    assert response.status_code == 403
    assert response.json()["detail"] == "invalid_setup_token"


def test_public_registration_locks_after_first_account(client):
    assert create_account(client).status_code == 201
    second = client.post("/v1/auth/register", json={
        "display_name": "Another User",
        "email": "other@example.com",
        "password": "AnotherPassword!2026",
        "setup_token": SETUP_TOKEN,
    })
    assert second.status_code == 409
    assert second.json()["detail"] == "account_already_initialized"


def test_registration_rejects_weak_password(client):
    response = client.post("/v1/auth/register", json={
        "display_name": "Trading Owner",
        "email": "owner@example.com",
        "password": "short",
        "setup_token": SETUP_TOKEN,
    })
    assert response.status_code == 422


def test_registration_rejects_invalid_email(client):
    response = client.post("/v1/auth/register", json={
        "display_name": "Trading Owner",
        "email": "not-an-email",
        "password": "StrongPassword!2026",
        "setup_token": SETUP_TOKEN,
    })
    assert response.status_code == 422


def test_dashboard_requires_login(client):
    assert client.get("/v1/dashboard/status").status_code == 401


def test_account_can_login_with_email_and_password(client):
    assert create_account(client).status_code == 201
    response = client.post("/v1/auth/login", json={
        "email": "OWNER@example.com",
        "password": "StrongPassword!2026",
    })
    assert response.status_code == 200
    assert response.json()["token_type"] == "bearer"
    assert response.json()["access_token"]


def test_login_rejects_wrong_password(client):
    assert create_account(client).status_code == 201
    response = client.post("/v1/auth/login", json={
        "email": "owner@example.com",
        "password": "WrongPassword!2026",
    })
    assert response.status_code == 401


def test_registered_account_can_access_dashboard(client):
    registration = create_account(client)
    token = registration.json()["access_token"]
    response = client.get(
        "/v1/dashboard/status",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    assert response.json()["execution_enabled"] is False


def test_bridge_requires_key(client):
    response = client.post("/v1/bridge/heartbeat", json={
        "symbol": "EURUSD", "account_mode": "demo", "balance": 1000, "equity": 1000
    })
    assert response.status_code == 401


def test_real_account_heartbeat_is_rejected(client):
    response = client.post("/v1/bridge/heartbeat", headers=headers(), json={
        "symbol": "EURUSD", "account_mode": "real", "balance": 1000, "equity": 1000
    })
    assert response.status_code == 403


def test_demo_heartbeat_is_accepted(client):
    response = client.post("/v1/bridge/heartbeat", headers=headers(), json={
        "symbol": "EURUSD", "account_mode": "demo", "balance": 1000, "equity": 1000
    })
    assert response.status_code == 200


def test_unknown_symbol_is_rejected(client):
    response = client.post("/v1/market/candles", headers=headers(), json={
        "symbol": "GBPUSD", "timeframe": "M15", "candles": candles()
    })
    assert response.status_code == 403


def test_candles_are_analysed(client):
    response = client.post("/v1/market/candles", headers=headers(), json={
        "symbol": "EURUSD", "timeframe": "M15", "candles": candles()
    })
    assert response.status_code == 200
    assert response.json()["execution_enabled"] is False
