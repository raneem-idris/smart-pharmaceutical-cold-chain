"""PostgreSQL access: telemetry readings and ML predictions."""
import logging
import time
from datetime import datetime
from pathlib import Path
from typing import List, Optional

import psycopg
from psycopg.rows import dict_row

from . import config

log = logging.getLogger("db")

COLUMNS = (
    "id, device_id, temperature, humidity, ambient_temperature, ambient_humidity, "
    "elapsed_minutes, sensor_profile, connection_type, is_alert, recorded_at"
)

PREDICTION_COLUMNS = (
    "id, device_id, predicted_at, data_until, history_minutes, product_temperature, "
    "chamber_temperature_15m, chamber_temperature_30m, is_alert"
)

_INSERT_KEYS = (
    "device_id", "temperature", "humidity", "ambient_temperature", "ambient_humidity",
    "elapsed_minutes", "sensor_profile", "connection_type", "is_alert",
)

# Any fixed number works as long as every process uses the same one.
_SCHEMA_LOCK_ID = 4_731_902


def ensure_schema(database_url: str = config.DATABASE_URL, schema_path: Path = config.SCHEMA_PATH,
                  retries: int = 1, delay_s: float = 3.0) -> bool:
    """Run db/schema.sql (idempotent). Returns True when the schema is in place.

    The API, the subscriber and the predictor all call this at startup; an advisory
    lock makes them take turns so concurrent CREATE/ALTER statements never collide.
    """
    sql = Path(schema_path).read_text(encoding="utf-8")
    for attempt in range(1, retries + 1):
        try:
            with psycopg.connect(database_url) as conn:
                with conn.transaction():
                    conn.execute("SELECT pg_advisory_xact_lock(%s)", (_SCHEMA_LOCK_ID,))
                    conn.execute(sql)
            log.info("Database schema is up to date (%s)", schema_path)
            return True
        except psycopg.OperationalError as exc:
            log.warning("Database not reachable (attempt %s/%s): %s",
                        attempt, retries, str(exc).splitlines()[0])
            if attempt < retries:
                time.sleep(delay_s)
    return False


class TelemetryRepository:
    def __init__(self, database_url: str = config.DATABASE_URL):
        self.database_url = database_url

    def _connect(self):
        return psycopg.connect(self.database_url, row_factory=dict_row)

    # ---------------- readings ----------------

    def insert(self, row: dict) -> dict:
        values = {key: row[key] for key in _INSERT_KEYS}
        columns = ", ".join(_INSERT_KEYS)
        placeholders = ", ".join(f"%({key})s" for key in _INSERT_KEYS)
        sql = f"INSERT INTO telemetry ({columns}) VALUES ({placeholders}) RETURNING {COLUMNS}"
        with self._connect() as conn:
            return conn.execute(sql, values).fetchone()

    def latest(self, device_id: Optional[str] = None) -> Optional[dict]:
        sql = f"SELECT {COLUMNS} FROM telemetry"
        params: dict = {}
        if device_id:
            sql += " WHERE device_id = %(device_id)s"
            params["device_id"] = device_id
        sql += " ORDER BY recorded_at DESC, id DESC LIMIT 1"
        with self._connect() as conn:
            return conn.execute(sql, params).fetchone()

    def history(
        self,
        device_id: Optional[str] = None,
        start: Optional[datetime] = None,
        end: Optional[datetime] = None,
        limit: int = 500,
        bucket_seconds: Optional[int] = None,
    ) -> List[dict]:
        """Readings, newest first. With bucket_seconds, one averaged row per time bucket.

        The firmware sends a reading every few seconds, so a 24-hour chart would need tens
        of thousands of rows; buckets keep the response small whatever the time range.
        """
        conditions, params = [], {"limit": limit}
        if device_id:
            conditions.append("device_id = %(device_id)s")
            params["device_id"] = device_id
        if start:
            conditions.append("recorded_at >= %(start)s")
            params["start"] = start
        if end:
            conditions.append("recorded_at <= %(end)s")
            params["end"] = end
        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""

        if not bucket_seconds:
            sql = f"SELECT {COLUMNS} FROM telemetry {where} ORDER BY recorded_at DESC, id DESC LIMIT %(limit)s"
        else:
            params["bucket"] = int(bucket_seconds)
            # One row per bucket: averages of the values, alert if any reading in it was out of range.
            sql = f"""
                SELECT max(id) AS id,
                       max(device_id) AS device_id,
                       round(avg(temperature), 2) AS temperature,
                       round(avg(humidity), 2) AS humidity,
                       round(avg(ambient_temperature), 2) AS ambient_temperature,
                       round(avg(ambient_humidity), 2) AS ambient_humidity,
                       max(elapsed_minutes) AS elapsed_minutes,
                       max(sensor_profile) AS sensor_profile,
                       max(connection_type) AS connection_type,
                       bool_or(is_alert) AS is_alert,
                       max(recorded_at) AS recorded_at
                FROM telemetry {where}
                GROUP BY device_id,
                         date_bin(make_interval(secs => %(bucket)s), recorded_at, TIMESTAMPTZ '2000-01-01')
                ORDER BY max(recorded_at) DESC
                LIMIT %(limit)s
            """
        with self._connect() as conn:
            return conn.execute(sql, params).fetchall()

    def readings_for_ml(self, device_id: str, since: datetime) -> List[dict]:
        """Chamber and ambient readings since a time, oldest first, for the ML models."""
        sql = """
            SELECT recorded_at, temperature, humidity, ambient_temperature, ambient_humidity
            FROM telemetry
            WHERE device_id = %(device_id)s AND recorded_at >= %(since)s
              AND temperature IS NOT NULL AND humidity IS NOT NULL
              AND ambient_temperature IS NOT NULL AND ambient_humidity IS NOT NULL
            ORDER BY recorded_at
        """
        with self._connect() as conn:
            return conn.execute(sql, {"device_id": device_id, "since": since}).fetchall()

    def active_devices(self, since: datetime) -> List[str]:
        """Devices that sent at least one reading since a time."""
        sql = "SELECT DISTINCT device_id FROM telemetry WHERE recorded_at >= %(since)s ORDER BY device_id"
        with self._connect() as conn:
            return [row["device_id"] for row in conn.execute(sql, {"since": since}).fetchall()]

    def history_minutes(self, device_id: str, since: datetime, bin_minutes: int) -> int:
        """Minutes of usable ML history: number of bins that hold chamber + ambient data, times the bin size."""
        sql = """
            SELECT count(DISTINCT date_bin(make_interval(mins => %(bin)s), recorded_at, TIMESTAMPTZ '2000-01-01')) AS bins
            FROM telemetry
            WHERE device_id = %(device_id)s AND recorded_at >= %(since)s
              AND temperature IS NOT NULL AND ambient_temperature IS NOT NULL
        """
        with self._connect() as conn:
            row = conn.execute(sql, {"device_id": device_id, "since": since, "bin": bin_minutes}).fetchone()
        return int(row["bins"]) * bin_minutes

    # ---------------- predictions ----------------

    def insert_prediction(self, row: dict) -> dict:
        sql = f"""
            INSERT INTO ml_predictions
                (device_id, data_until, history_minutes, product_temperature,
                 chamber_temperature_15m, chamber_temperature_30m, is_alert)
            VALUES
                (%(device_id)s, %(data_until)s, %(history_minutes)s, %(product_temperature)s,
                 %(chamber_temperature_15m)s, %(chamber_temperature_30m)s, %(is_alert)s)
            RETURNING {PREDICTION_COLUMNS}
        """
        with self._connect() as conn:
            return conn.execute(sql, row).fetchone()

    def latest_prediction(self, device_id: Optional[str] = None) -> Optional[dict]:
        sql = f"SELECT {PREDICTION_COLUMNS} FROM ml_predictions"
        params: dict = {}
        if device_id:
            sql += " WHERE device_id = %(device_id)s"
            params["device_id"] = device_id
        sql += " ORDER BY predicted_at DESC, id DESC LIMIT 1"
        with self._connect() as conn:
            return conn.execute(sql, params).fetchone()

    def prediction_history(self, device_id: Optional[str] = None, start: Optional[datetime] = None,
                           limit: int = 500) -> List[dict]:
        conditions, params = [], {"limit": limit}
        if device_id:
            conditions.append("device_id = %(device_id)s")
            params["device_id"] = device_id
        if start:
            conditions.append("predicted_at >= %(start)s")
            params["start"] = start
        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        sql = f"SELECT {PREDICTION_COLUMNS} FROM ml_predictions {where} ORDER BY predicted_at DESC, id DESC LIMIT %(limit)s"
        with self._connect() as conn:
            return conn.execute(sql, params).fetchall()

    def ping(self) -> bool:
        with self._connect() as conn:
            conn.execute("SELECT 1")
        return True


_repo: Optional[TelemetryRepository] = None


def get_repo() -> TelemetryRepository:
    """FastAPI dependency. Tests replace it with a fake repository."""
    global _repo
    if _repo is None:
        _repo = TelemetryRepository()
    return _repo
