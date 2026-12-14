# Backend

Receives readings from the ESP32, stores them in PostgreSQL, runs the ML models on them,
and serves everything to the dashboard.

```text
ESP32 --MQTT--> HiveMQ Cloud --> mqtt_subscriber --+
      --HTTP (fallback) ------> FastAPI ----------+--> PostgreSQL --> FastAPI --> Dashboard
                                                          |   ^
                                                          v   |
                                                     predictor (ML models, every 5 min)
```

## What the firmware sends

The current firmware (`firmware/cold_chain_esp32`) publishes this JSON every 3 seconds to
`warehouse/sensors` on HiveMQ Cloud, and POSTs the same JSON when MQTT is down:

```json
{"Time": 12.5, "T_MS": 4.2, "RH_MS": 78.0, "T_AMB": 26.1, "RH_AMB": 55.0, "Filename": "2DT"}
```

| Field | Meaning | Stored as |
| --- | --- | --- |
| `T_MS`, `RH_MS` | Cold-chamber DHT11: temperature (°C), humidity (%) | `temperature`, `humidity` |
| `T_AMB`, `RH_AMB` | Room DHT11: temperature (°C), humidity (%) | `ambient_temperature`, `ambient_humidity` |
| `Time` | Minutes since the ESP32 booted | `elapsed_minutes` |
| `Filename` | Sensor profile label (`2DT`) | `sensor_profile` |

- **Alerts:** `is_alert` is set when the **chamber** temperature is outside the normal range, 2–18 °C (`TEMP_MIN_C`, `TEMP_MAX_C`).
- **Device ID:** the firmware sends none, so readings are stored under `MQTT_DEVICE_ID`
  (`VAULT_FRIDGE_01`).
- **Time:** the reading time is the moment the backend receives it.
- **Rejected messages:** a message with `T_MS` and `RH_MS` both 0 is skipped. The firmware sends
  that before its first sensor read.

## Settings: `backend/.env`

Copy `env.example` to `.env` and fill in the HiveMQ details. They must match
`firmware/cold_chain_esp32/configuration.h`: host, port `8883`, username, password and
topic `warehouse/sensors`. `.env` is git-ignored; never commit it.

```powershell
cd backend
Copy-Item env.example .env        # Linux/macOS: cp env.example .env
```

## Run with Docker (easiest)

```bash
cd backend
docker compose up --build
```

This starts four services:

| Service | What it does |
| --- | --- |
| `db` | PostgreSQL on localhost:**5433** (user/password/db `coldchain`) |
| `api` | FastAPI on http://localhost:8000 (docs at `/docs`) |
| `subscriber` | Listens to HiveMQ (or the broker set in `.env`) and stores readings |
| `predictor` | Runs the ML models every 5 minutes and stores predictions |

**The database is created and upgraded automatically.** Each service runs `db/schema.sql` at
startup. The file only adds what is missing, so an existing database keeps its data; there is
no need for `docker compose down -v`.

Check that readings arrive:

```bash
docker compose logs -f subscriber    # "Stored reading id=... chamber=4.2 ambient=26.1 ..."
docker compose logs -f predictor     # "product 5.1 °C, chamber in 15 min ... (5 min of live history)"
```

## Run outside Docker (for development)

Needs Python 3.11+. Keep the database in Docker:

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate                   # Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
docker compose up -d db                  # only the database

uvicorn app.main:app --reload            # terminal 1: API on port 8000
python -m app.mqtt_subscriber            # terminal 2: MQTT listener
python -m app.predictor                  # terminal 3: ML predictor
```

Don't start the `api`, `subscriber` or `predictor` containers at the same time as these, or the
API port and the MQTT data will be shared between two copies.

## The ML predictor

`app/predictor.py` deploys the ML team's models from `ml/src/models` (`predict.py`, `features.py`,
`saved_models/`, `data/warmup_seed.csv`). They are used as they are; the predictor only feeds them
data. It runs once at start-up and then every 5 minutes. Each run:

1. reads the last 12 hours of chamber and room readings,
2. averages them into 5-minute rows, the sampling rate the models were trained on,
3. calls `predict_latest()` from `ml/src/models/predict.py`,
4. stores three values in `ml_predictions`:
   - the estimated product temperature now,
   - the chamber temperature in 15 minutes,
   - the chamber temperature in 30 minutes.

Rules:

- **No waiting:** the models use 2 hours of history. With less live history, `predict_latest()`
  fills the rest from a 2-hour sample of the training data (`data/warmup_seed.csv`), so the first
  forecast comes right after the first reading. These early forecasts are less certain; the
  dashboard marks them as early until 2 hours of live readings exist.
- **Fast start:** while a device has no forecast yet (for example just after booting), the
  predictor retries every 30 s (`PREDICT_RETRY_S`) instead of every 5 minutes.
- **Gaps:** a gap longer than 10 minutes restarts the history.
- **Stale data:** nothing is predicted when the newest reading is more than 10 minutes old.
- **Alert:** a prediction is flagged when any of its three values is outside the same range.
- **Versions:** `scikit-learn` is pinned to 1.9.1, the version the models were saved with. If the
  ML team retrains with another version, update `requirements.txt` to match.

Run one pass by hand: `python -m app.predictor --once`.

## Endpoints

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| GET | `/health` | — | API and database status |
| POST | `/api/v1/telemetry/device` | none (or `X-API-Key` if `FIRMWARE_API_KEY` is set) | **Firmware HTTP fallback**: the same JSON it publishes to MQTT |
| GET | `/api/v1/telemetry/latest` | — | Newest reading (`?device_id=` optional) |
| GET | `/api/v1/telemetry` | — | History, newest first: `?device_id=&from=&to=&limit=&bucket=`. `bucket` = seconds per averaged point |
| GET | `/api/v1/predictions/latest` | — | Newest prediction + minutes of history collected / needed |
| GET | `/api/v1/predictions` | — | Prediction history, newest first |

Errors: `401` wrong or missing API key, `422` invalid reading, `503` database unreachable.

**Firmware HTTP fallback:** set this in `configuration.h`, using the IPv4 address of the PC that
runs the backend (`ipconfig`), not `localhost`:

```c
const char* HTTP_SERVER_URL = "http://192.168.1.50:8000/api/v1/telemetry/device";
```

The firmware sends no API key, so this endpoint is open by default. Anyone on the same network can
post readings to it. Once the firmware sends an `X-API-Key` header, set `FIRMWARE_API_KEY` in `.env`.

## Try it without the ESP32

```bash
# Send a reading the way the firmware's HTTP fallback does
curl -X POST http://localhost:8000/api/v1/telemetry/device -H "Content-Type: application/json" \
  -d '{"Time":1.5,"T_MS":4.2,"RH_MS":78,"T_AMB":26.1,"RH_AMB":55,"Filename":"2DT"}'

curl http://localhost:8000/api/v1/telemetry/latest
curl http://localhost:8000/api/v1/predictions/latest
```

PowerShell: use the `/docs` page, or `curl.exe` with escaped inner quotes.

To test the MQTT path without the ESP32, publish the same JSON to `warehouse/sensors` from HiveMQ
Cloud's web client (Web Client tab of your cluster).

## Tests

```bash
pytest
```

The tests use an in-memory fake instead of PostgreSQL. `test_predictor.py` runs the real ML models.

## Folder layout

```text
backend/
  app/
    main.py               FastAPI app (+ /health); applies the schema at startup
    routers/telemetry.py  firmware HTTP fallback + reading endpoints
    routers/predictions.py prediction endpoints
    mqtt_subscriber.py    MQTT listener
    predictor.py          ML predictor worker
    service.py            shared processing (firmware message -> row, alerts)
    schemas.py            message and response models
    db.py                 PostgreSQL queries + schema setup
    config.py             settings from environment / .env
  tests/
  env.example             template for .env
  Dockerfile              built from the repo root (includes db/schema.sql and ml/src/models)
  docker-compose.yml
```

## Not done yet

RFID inventory, door events, an alerts table with acknowledgement, WebSocket live updates, and
dashboard login. The firmware doesn't send RFID or door data yet.
