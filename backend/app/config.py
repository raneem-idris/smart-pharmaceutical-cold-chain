"""Settings read from environment variables (or backend/.env)."""
import os
import socket
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parent.parent
_REPO_DIR = _BACKEND_DIR.parent


def _load_dotenv() -> None:
    """Load backend/.env if it exists. Real environment variables take priority."""
    env_file = _BACKEND_DIR / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://coldchain:coldchain@localhost:5433/coldchain")

# db/schema.sql, applied (idempotently) when the API, subscriber or predictor starts.
SCHEMA_PATH = Path(os.getenv("SCHEMA_PATH") or _REPO_DIR / "db" / "schema.sql")

# Optional key for the firmware's plain-HTTP fallback (/api/v1/telemetry/device).
# The current firmware sends no key, so this is empty (open) by default; set it only
# after the firmware adds an X-API-Key header.
FIRMWARE_API_KEY = os.getenv("FIRMWARE_API_KEY", "")

# Safe storage range in °C (spec: 2.0–8.0 °C).
TEMP_MIN_C = float(os.getenv("TEMP_MIN_C", "2.0"))
TEMP_MAX_C = float(os.getenv("TEMP_MAX_C", "18.0"))

# MQTT subscriber: the HiveMQ Cloud broker the ESP32 publishes to (set in backend/.env).
MQTT_HOST = os.getenv("MQTT_HOST", "localhost")
MQTT_PORT = int(os.getenv("MQTT_PORT", "8883"))
MQTT_TOPIC = os.getenv("MQTT_TOPIC", "warehouse/sensors")  # must match MQTT_TOPIC in the firmware's configuration.h
MQTT_USERNAME = os.getenv("MQTT_USERNAME") or None
MQTT_PASSWORD = os.getenv("MQTT_PASSWORD") or None
MQTT_TLS = os.getenv("MQTT_TLS", "true").lower() == "true"
MQTT_CA_CERT = os.getenv("MQTT_CA_CERT") or None          # path to a CA certificate; empty = system certificates
# Each subscriber needs its own client ID: two clients with the same ID keep disconnecting each other.
MQTT_CLIENT_ID = os.getenv("MQTT_CLIENT_ID") or f"coldchain-backend-{socket.gethostname()}"
# The firmware does not send a device ID, so its readings are stored under this one.
MQTT_DEVICE_ID = os.getenv("MQTT_DEVICE_ID", "VAULT_FRIDGE_01")

# ML predictor
ML_DIR = Path(os.getenv("ML_DIR") or _REPO_DIR / "ml" / "src" / "models")  # features.py, predict.py, saved_models/
PREDICT_INTERVAL_S = int(os.getenv("PREDICT_INTERVAL_S", "300"))   # how often to run the models
ML_BIN_MINUTES = 5                 # the models were trained on 5-minute samples
ML_FULL_HISTORY_MINUTES = 120      # their longest rolling window is 2 hours (24 samples); with less live
                                   # history, predict.py fills the rest from data/warmup_seed.csv
PREDICT_RETRY_S = int(os.getenv("PREDICT_RETRY_S", "30"))  # retry this soon while a device has no forecast yet
ML_HISTORY_HOURS = int(os.getenv("ML_HISTORY_HOURS", "12"))       # history passed in (feeds the 12-hour averages)
ML_MAX_DATA_AGE_MIN = 10           # no prediction when the newest reading is older than this
