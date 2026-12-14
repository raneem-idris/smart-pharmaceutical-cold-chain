"""Predictor tests. These load the real models from ml/src/models/saved_models."""
import math
from datetime import datetime, timedelta, timezone

import pytest

from app import config
from app.predictor import build_history_frame, load_ml, predict_for_device, run_once

NOW = datetime(2026, 12, 13, 18, 0, tzinfo=timezone.utc)


def add_readings(repo, minutes, every_s=30, end=NOW, chamber=4.5):
    """Readings like the firmware's: chamber near `chamber` °C, room near 26 °C."""
    count = int(minutes * 60 / every_s)
    for i in range(count):
        t = end - timedelta(seconds=every_s * (count - 1 - i))
        repo.insert({
            "device_id": config.MQTT_DEVICE_ID, "connection_type": "MQTT", "is_alert": False,
            "temperature": chamber + 0.3 * math.sin(i / 40), "humidity": 78.0,
            "ambient_temperature": 26.0, "ambient_humidity": 55.0, "recorded_at": t,
        })


@pytest.fixture(scope="module")
def ml():
    return load_ml()


def test_frame_has_one_row_per_5_minutes(repo):
    add_readings(repo, minutes=60)
    frame, data_until = build_history_frame(repo.readings_for_ml(config.MQTT_DEVICE_ID, NOW - timedelta(hours=12)))
    assert list(frame.columns) == ["Time", "T_MS", "RH_MS", "T_AMB", "RH_AMB"]
    assert 12 <= len(frame) <= 13
    assert frame["Time"].diff().dropna().eq(5).all()
    assert data_until == NOW


def test_frame_restarts_after_a_long_gap(repo):
    add_readings(repo, minutes=60, end=NOW - timedelta(minutes=90))   # old data, then 30 min of silence
    add_readings(repo, minutes=20)
    frame, _ = build_history_frame(repo.readings_for_ml(config.MQTT_DEVICE_ID, NOW - timedelta(hours=12)))
    assert len(frame) <= 5                       # only the 20 minutes after the gap


def test_prediction_from_the_first_reading(repo, ml):
    add_readings(repo, minutes=1)              # two readings, one 5-minute bin
    row = predict_for_device(repo, ml, config.MQTT_DEVICE_ID, NOW)
    assert row is not None                     # the warm-up seed fills in the missing 2 hours
    assert row["history_minutes"] <= 2 * config.ML_BIN_MINUTES   # may straddle a bin edge
    for key in ("product_temperature", "chamber_temperature_15m", "chamber_temperature_30m"):
        assert 0 < row[key] < 12, (key, row[key])


def test_prediction_with_less_than_two_hours(repo, ml):
    add_readings(repo, minutes=60)
    row = predict_for_device(repo, ml, config.MQTT_DEVICE_ID, NOW)
    assert row is not None
    assert row["history_minutes"] < config.ML_FULL_HISTORY_MINUTES


def test_no_prediction_without_readings(repo, ml):
    assert predict_for_device(repo, ml, config.MQTT_DEVICE_ID, NOW) is None
    assert repo.predictions == []


def test_no_prediction_from_stale_data(repo, ml):
    add_readings(repo, minutes=180, end=NOW - timedelta(minutes=30))
    assert predict_for_device(repo, ml, config.MQTT_DEVICE_ID, NOW) is None


def test_prediction_stored_after_two_hours(repo, ml):
    add_readings(repo, minutes=180)
    row = predict_for_device(repo, ml, config.MQTT_DEVICE_ID, NOW)
    assert row is not None
    assert row["history_minutes"] >= config.ML_FULL_HISTORY_MINUTES
    for key in ("product_temperature", "chamber_temperature_15m", "chamber_temperature_30m"):
        assert 0 < row[key] < 12, (key, row[key])     # a steady 4.5 °C chamber stays in a sane range
    assert row["data_until"] == NOW


def test_run_once_predicts_for_active_devices(repo, ml):
    end = datetime.now(timezone.utc)
    add_readings(repo, minutes=150, end=end)
    assert run_once(repo, ml) == (1, 1)
    assert len(repo.predictions) == 1
