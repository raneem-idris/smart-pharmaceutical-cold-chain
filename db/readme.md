# Database

PostgreSQL storage for the cold-chain backend. Everything is defined in `schema.sql`.

## Applying the schema

**Automatic:** the backend's API, MQTT subscriber and predictor each run `schema.sql` when they
start. It is safe to run any number of times:

- a new database gets all tables,
- a database made by an earlier version is upgraded in place and keeps its readings (see below),
- running it again changes nothing.

**Upgrading an earlier database:** the old `pressure` and `battery_level` columns are dropped, along
with any values in them; no current sensor sends them. Old `HTTPS` readings are relabelled `HTTP`.

By hand: `psql -U coldchain -d coldchain -f db/schema.sql`

## telemetry: one row per reading

| Column | Type | Description |
| --- | --- | --- |
| id | BIGSERIAL PRIMARY KEY | Auto-incrementing identifier |
| device_id | VARCHAR(64) | Device, e.g. `VAULT_FRIDGE_01` |
| temperature | NUMERIC(5,2) | **Chamber** temperature (°C): `T_MS` from the firmware |
| humidity | NUMERIC(5,2) | Chamber relative humidity (%): `RH_MS` |
| ambient_temperature | NUMERIC(5,2) | Room temperature (°C): `T_AMB` |
| ambient_humidity | NUMERIC(5,2) | Room relative humidity (%): `RH_AMB` |
| elapsed_minutes | NUMERIC(10,2) | `Time`: minutes since the ESP32 booted |
| sensor_profile | VARCHAR(16) | `Filename` sent by the firmware, e.g. `2DT` |
| connection_type | VARCHAR(10) | `MQTT`, or `HTTP` for the firmware's fallback |
| is_alert | BOOLEAN | TRUE when the chamber temperature is outside the normal range (2–18 °C) |
| recorded_at | TIMESTAMPTZ | Time the backend received the reading |

Index: `(device_id, recorded_at DESC)` for "newest readings of one device".

## ml_predictions: one row per run of the ML models (every 5 minutes)

| Column | Type | Description |
| --- | --- | --- |
| id | BIGSERIAL PRIMARY KEY | |
| device_id | VARCHAR(64) | |
| predicted_at | TIMESTAMPTZ | When the models ran |
| data_until | TIMESTAMPTZ | Newest reading the prediction is based on |
| history_minutes | INTEGER | Minutes of live 5-minute history the models saw (under 120 = an early forecast, completed from the training-data warm-up sample) |
| product_temperature | NUMERIC(5,2) | Estimated temperature of the stored product now (°C) |
| chamber_temperature_15m | NUMERIC(5,2) | Forecast chamber temperature in 15 minutes (°C) |
| chamber_temperature_30m | NUMERIC(5,2) | Forecast chamber temperature in 30 minutes (°C) |
| is_alert | BOOLEAN | Any of the three values outside the normal range |

## Size

At one reading every 3 seconds, `telemetry` grows by about 29,000 rows a day, about 10 million a
year. PostgreSQL handles that with the index above. The dashboard asks for averaged points on long
time ranges, so it never loads all of them.
