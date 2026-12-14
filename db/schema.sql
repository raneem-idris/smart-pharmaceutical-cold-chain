-- Smart Pharmaceutical Cold-Chain Warehouse
--
-- Safe to run any number of times. The backend runs this file automatically when the API,
-- the MQTT subscriber or the predictor starts, so the database is created or upgraded
-- without losing readings.
-- To load it by hand:  psql -U coldchain -d coldchain -f db/schema.sql

-- ---------------------------------------------------------------------------
-- telemetry: one row per reading from the ESP32
-- (one DHT11 in the cold chamber, one in the room)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS telemetry (
    id                  BIGSERIAL     PRIMARY KEY,
    device_id           VARCHAR(64)   NOT NULL,
    temperature         NUMERIC(5,2),                 -- chamber temperature (°C), T_MS
    humidity            NUMERIC(5,2),                 -- chamber humidity (%), RH_MS
    ambient_temperature NUMERIC(5,2),                 -- room temperature (°C), T_AMB
    ambient_humidity    NUMERIC(5,2),                 -- room humidity (%), RH_AMB
    elapsed_minutes     NUMERIC(10,2),                -- "Time": minutes since the ESP32 booted
    sensor_profile      VARCHAR(16),                  -- "Filename" sent by the firmware, e.g. 2DT
    connection_type     VARCHAR(10)   NOT NULL
                        CONSTRAINT telemetry_connection_type_check CHECK (connection_type IN ('MQTT', 'HTTP')),
    is_alert            BOOLEAN       NOT NULL DEFAULT FALSE,   -- chamber outside the normal range (2–18 °C)
    recorded_at         TIMESTAMPTZ   NOT NULL DEFAULT now()    -- time the backend received the reading
);

-- Upgrade a database created by an earlier version of this file. Each step is a no-op once done.
ALTER TABLE telemetry ADD COLUMN IF NOT EXISTS ambient_temperature NUMERIC(5,2);
ALTER TABLE telemetry ADD COLUMN IF NOT EXISTS ambient_humidity    NUMERIC(5,2);
ALTER TABLE telemetry ADD COLUMN IF NOT EXISTS elapsed_minutes     NUMERIC(10,2);
ALTER TABLE telemetry ADD COLUMN IF NOT EXISTS sensor_profile      VARCHAR(16);
ALTER TABLE telemetry DROP COLUMN IF EXISTS pressure;          -- no pressure sensor on the current hardware
ALTER TABLE telemetry DROP COLUMN IF EXISTS battery_level;     -- no battery on the current hardware
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_constraint
               WHERE conname = 'telemetry_connection_type_check'
                 AND pg_get_constraintdef(oid) LIKE '%HTTPS%') THEN
        ALTER TABLE telemetry DROP CONSTRAINT telemetry_connection_type_check;
        UPDATE telemetry SET connection_type = 'HTTP' WHERE connection_type = 'HTTPS';
        ALTER TABLE telemetry ADD CONSTRAINT telemetry_connection_type_check
            CHECK (connection_type IN ('MQTT', 'HTTP'));
    END IF;
END $$;

-- Dashboard queries read the newest readings of one device first.
CREATE INDEX IF NOT EXISTS ix_telemetry_device_recorded
    ON telemetry (device_id, recorded_at DESC);

-- ---------------------------------------------------------------------------
-- ml_predictions: one row per run of the ML models (every 5 minutes per device)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ml_predictions (
    id                       BIGSERIAL    PRIMARY KEY,
    device_id                VARCHAR(64)  NOT NULL,
    predicted_at             TIMESTAMPTZ  NOT NULL DEFAULT now(),
    data_until               TIMESTAMPTZ  NOT NULL,   -- newest reading the prediction is based on
    history_minutes          INTEGER      NOT NULL,   -- minutes of 5-minute history the models saw
    product_temperature      NUMERIC(5,2),            -- estimated temperature of the stored product now (°C)
    chamber_temperature_15m  NUMERIC(5,2),            -- forecast chamber temperature in 15 minutes (°C)
    chamber_temperature_30m  NUMERIC(5,2),            -- forecast chamber temperature in 30 minutes (°C)
    is_alert                 BOOLEAN      NOT NULL DEFAULT FALSE  -- any of the three outside the normal range
);

CREATE INDEX IF NOT EXISTS ix_ml_predictions_device_time
    ON ml_predictions (device_id, predicted_at DESC);
