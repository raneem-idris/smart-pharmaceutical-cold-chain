from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app import config
from app.db import get_repo
from app.main import app


@pytest.fixture
def client(repo):
    app.dependency_overrides[get_repo] = lambda: repo
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_health(client):
    assert client.get("/health").json() == {"status": "ok", "database": "ok"}


# ---------------- firmware HTTP fallback ----------------

def test_fallback_stores_reading_without_key(client, repo, firmware_message, monkeypatch):
    monkeypatch.setattr(config, "FIRMWARE_API_KEY", "")
    response = client.post("/api/v1/telemetry/device", json=firmware_message)
    assert response.status_code == 201
    body = response.json()
    assert body["id"] == 1
    assert body["connection_type"] == "HTTP"
    assert body["temperature"] == 4.2
    assert body["ambient_temperature"] == 26.1
    assert body["device_id"] == config.MQTT_DEVICE_ID
    assert len(repo.rows) == 1


def test_fallback_checks_key_when_configured(client, repo, firmware_message, monkeypatch):
    monkeypatch.setattr(config, "FIRMWARE_API_KEY", "secret")
    assert client.post("/api/v1/telemetry/device", json=firmware_message).status_code == 401
    assert client.post("/api/v1/telemetry/device", json=firmware_message,
                       headers={"X-API-Key": "wrong"}).status_code == 401
    assert client.post("/api/v1/telemetry/device", json=firmware_message,
                       headers={"X-API-Key": "secret"}).status_code == 201
    assert len(repo.rows) == 1


def test_fallback_rejects_bad_reading(client, repo, firmware_message):
    firmware_message["RH_MS"] = 140
    assert client.post("/api/v1/telemetry/device", json=firmware_message).status_code == 422
    assert repo.rows == []


# ---------------- reading back ----------------

def test_latest_and_history(client, firmware_message):
    assert client.get("/api/v1/telemetry/latest").json() is None
    client.post("/api/v1/telemetry/device", json=firmware_message)
    firmware_message["T_MS"] = 19.0                  # above the 18 °C limit
    client.post("/api/v1/telemetry/device", json=firmware_message)

    latest = client.get("/api/v1/telemetry/latest").json()
    assert latest["id"] == 2 and latest["is_alert"] is True

    history = client.get("/api/v1/telemetry", params={"device_id": config.MQTT_DEVICE_ID, "bucket": 60}).json()
    assert [r["id"] for r in history] == [2, 1]


# ---------------- predictions ----------------

def test_prediction_status_before_any_prediction(client, firmware_message):
    client.post("/api/v1/telemetry/device", json=firmware_message)
    body = client.get("/api/v1/predictions/latest").json()
    assert body["prediction"] is None
    assert body["history_minutes"] == 5           # one 5-minute bin collected
    assert body["full_history_minutes"] == config.ML_FULL_HISTORY_MINUTES


def test_prediction_latest_and_history(client, repo):
    for value in (4.1, 4.3):
        repo.insert_prediction({
            "device_id": config.MQTT_DEVICE_ID, "data_until": datetime.now(timezone.utc),
            "history_minutes": 120, "product_temperature": value,
            "chamber_temperature_15m": 4.0, "chamber_temperature_30m": 4.2, "is_alert": False,
        })
    latest = client.get("/api/v1/predictions/latest").json()["prediction"]
    assert latest["product_temperature"] == 4.3
    assert [p["id"] for p in client.get("/api/v1/predictions").json()] == [2, 1]
