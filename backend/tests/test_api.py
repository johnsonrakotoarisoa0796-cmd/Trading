from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

import app.main as main


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "settings", replace(
        main.settings,
        database_path=str(tmp_path / "trading.sqlite3"),
        bridge_api_key="test-bridge-key",
        dashboard_password="test-dashboard-password",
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


def test_health_is_demo_only(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["mode"] == "DEMO_ONLY"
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


def test_dashboard_requires_login(client):
    assert client.get("/v1/dashboard/status").status_code == 401


def test_dashboard_login_returns_token(client):
    response = client.post("/v1/auth/login", json={"password": "test-dashboard-password"})
    assert response.status_code == 200
    assert response.json()["token_type"] == "bearer"
