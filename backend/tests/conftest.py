from datetime import datetime, timezone

import pytest

# A message exactly as the firmware publishes it (cold_chain_esp32.ino, buildSensorJson).
FIRMWARE_SAMPLE = {"Time": 12.5, "T_MS": 4.2, "RH_MS": 78.0, "T_AMB": 26.1, "RH_AMB": 55.0, "Filename": "2DT"}


class FakeRepo:
    """In-memory stand-in for TelemetryRepository, so tests need no database."""

    def __init__(self):
        self.rows = []
        self.predictions = []

    def insert(self, row):
        stored = {**row, "id": len(self.rows) + 1, "recorded_at": row.get("recorded_at") or datetime.now(timezone.utc)}
        self.rows.append(stored)
        return stored

    def latest(self, device_id=None):
        rows = [r for r in self.rows if device_id in (None, r["device_id"])]
        return rows[-1] if rows else None

    def history(self, device_id=None, start=None, end=None, limit=500, bucket_seconds=None):
        rows = [r for r in self.rows if device_id in (None, r["device_id"])]
        return list(reversed(rows))[:limit]

    def readings_for_ml(self, device_id, since):
        return [r for r in self.rows
                if r["device_id"] == device_id and r["recorded_at"] >= since
                and r.get("ambient_temperature") is not None]

    def active_devices(self, since):
        return sorted({r["device_id"] for r in self.rows if r["recorded_at"] >= since})

    def history_minutes(self, device_id, since, bin_minutes):
        bins = {int(r["recorded_at"].timestamp() // (bin_minutes * 60)) for r in self.readings_for_ml(device_id, since)}
        return len(bins) * bin_minutes

    def insert_prediction(self, row):
        stored = {**row, "id": len(self.predictions) + 1, "predicted_at": datetime.now(timezone.utc)}
        self.predictions.append(stored)
        return stored

    def latest_prediction(self, device_id=None):
        rows = [p for p in self.predictions if device_id in (None, p["device_id"])]
        return rows[-1] if rows else None

    def prediction_history(self, device_id=None, start=None, limit=500):
        rows = [p for p in self.predictions if device_id in (None, p["device_id"])]
        return list(reversed(rows))[:limit]

    def ping(self):
        return True


@pytest.fixture
def firmware_message():
    return dict(FIRMWARE_SAMPLE)


@pytest.fixture
def repo():
    return FakeRepo()
