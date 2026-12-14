"""ML predictor worker: runs the ML team's models on stored readings every 5 minutes.

The models (ml/src/models/saved_models) were trained on 5-minute samples of chamber
(T_MS, RH_MS) and ambient (T_AMB, RH_AMB) temperature and humidity. This worker:

1. reads the last ML_HISTORY_HOURS of readings for each active device,
2. averages them into 5-minute bins (the firmware sends every few seconds),
3. calls predict_latest() from ml/src/models/predict.py, unchanged,
4. stores product temperature now and chamber temperature in 15 and 30 minutes.

The models use 2 hours of history. predict_latest() fills whatever is missing from a
2-hour warm-up sample of the training data (ml/src/models/data/warmup_seed.csv), so a
forecast is made from the very first reading. Early forecasts are less certain; the
stored history_minutes says how much of the 2 hours was real data.

The first pass runs at start-up. Until a device has a forecast, the worker retries every
PREDICT_RETRY_S seconds instead of waiting the full PREDICT_INTERVAL_S.

Run:  python -m app.predictor           (loops forever)
      python -m app.predictor --once    (one run, then exit)
"""
import argparse
import logging
import sys
import time
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple

import pandas as pd

from . import config
from .db import TelemetryRepository, ensure_schema
from .service import is_out_of_range

log = logging.getLogger("predictor")

ML_COLUMNS = {"temperature": "T_MS", "humidity": "RH_MS",
              "ambient_temperature": "T_AMB", "ambient_humidity": "RH_AMB"}


def load_ml():
    """Import ml/src/models/predict.py (it imports features.py from the same folder)."""
    ml_dir = str(config.ML_DIR)
    if ml_dir not in sys.path:
        sys.path.insert(0, ml_dir)
    import predict as ml_predict  # noqa: E402  (ml/src/models/predict.py)
    return ml_predict


def build_history_frame(rows, bin_minutes: int = config.ML_BIN_MINUTES) -> Tuple[pd.DataFrame, Optional[datetime]]:
    """Readings (oldest first) -> unbroken run of 5-minute rows ending at the newest reading.

    Returns (frame with columns Time, T_MS, RH_MS, T_AMB, RH_AMB; time of the newest reading).
    Gaps of up to 10 minutes are bridged with the last value; a longer gap restarts the
    history, so the models never mix data from before an outage with data after it.
    """
    empty = pd.DataFrame(columns=["Time", *ML_COLUMNS.values()])
    if not rows:
        return empty, None

    df = pd.DataFrame(rows)
    df["recorded_at"] = pd.to_datetime(df["recorded_at"], utc=True)
    df = df.set_index("recorded_at")[list(ML_COLUMNS)].astype(float)
    data_until = df.index.max().to_pydatetime()

    binned = df.resample(f"{bin_minutes}min").mean().ffill(limit=2)

    # Keep only the unbroken run of bins at the end.
    gaps = binned.isna().any(axis=1)
    if gaps.any():
        last_gap = gaps[gaps].index.max()
        binned = binned[binned.index > last_gap]
    if binned.empty:
        return empty, data_until

    binned = binned.rename(columns=ML_COLUMNS)
    binned.insert(0, "Time", (binned.index - binned.index[0]).total_seconds() / 60.0)
    return binned.reset_index(drop=True), data_until


def predict_for_device(repo, ml_predict, device_id: str, now: Optional[datetime] = None) -> Optional[dict]:
    """Run the models for one device and store the result. Returns the stored row, or None with a log line."""
    now = now or datetime.now(timezone.utc)
    rows = repo.readings_for_ml(device_id, now - timedelta(hours=config.ML_HISTORY_HOURS))
    frame, data_until = build_history_frame(rows)

    if data_until is None:
        log.info("%s: no readings with chamber and ambient values yet", device_id)
        return None
    if now - data_until > timedelta(minutes=config.ML_MAX_DATA_AGE_MIN):
        log.info("%s: newest reading is from %s, too old to predict from", device_id, data_until.isoformat())
        return None

    if frame.empty:
        log.info("%s: no 5-minute history to predict from yet", device_id)
        return None
    history_minutes = len(frame) * config.ML_BIN_MINUTES

    try:
        # Under 2 hours of live history, predict_latest() completes it from the warm-up seed.
        result = ml_predict.predict_latest(frame)
    except ValueError as exc:  # predict_latest raises this when no row has every feature
        log.info("%s: models could not build features (%s)", device_id, exc)
        return None

    product = round(result["predicted_product_temp_C"], 2)
    in_15 = round(result["predicted_inside_air_15m_C"], 2)
    in_30 = round(result["predicted_inside_air_30m_C"], 2)
    row = repo.insert_prediction({
        "device_id": device_id,
        "data_until": data_until,
        "history_minutes": history_minutes,
        "product_temperature": product,
        "chamber_temperature_15m": in_15,
        "chamber_temperature_30m": in_30,
        "is_alert": any(is_out_of_range(v) for v in (product, in_15, in_30)),
    })
    log.info("%s: product %.2f °C, chamber in 15 min %.2f °C, in 30 min %.2f °C (%s min of live history)%s",
             device_id, product, in_15, in_30, history_minutes, "  ALERT" if row["is_alert"] else "")
    return row


def run_once(repo, ml_predict) -> Tuple[int, int]:
    """One pass over every device that sent data recently.

    Returns (devices that sent data recently, predictions stored).
    """
    now = datetime.now(timezone.utc)
    devices = repo.active_devices(now - timedelta(minutes=config.ML_MAX_DATA_AGE_MIN))
    if not devices:
        log.info("No device sent data in the last %s minutes", config.ML_MAX_DATA_AGE_MIN)
    stored = 0
    for device_id in devices:
        try:
            if predict_for_device(repo, ml_predict, device_id, now):
                stored += 1
        except Exception:
            log.exception("%s: prediction failed", device_id)
    return len(devices), stored


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the cold-chain ML models on stored readings.")
    parser.add_argument("--once", action="store_true", help="run one prediction pass and exit")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    ensure_schema(retries=20)
    ml_predict = load_ml()
    log.info("Loaded ML models from %s; predicting every %s s", config.ML_DIR, config.PREDICT_INTERVAL_S)
    repo = TelemetryRepository()

    if args.once:
        run_once(repo, ml_predict)
        return
    while True:
        started = time.monotonic()
        interval = config.PREDICT_INTERVAL_S
        try:
            devices, stored = run_once(repo, ml_predict)
            if stored < devices or devices == 0:
                # Just booted, or a device has no forecast yet: try again soon instead of in 5 minutes.
                interval = config.PREDICT_RETRY_S
        except Exception:
            # Database briefly down, for example: log it and try again soon.
            log.exception("Prediction pass failed")
            interval = config.PREDICT_RETRY_S
        time.sleep(max(1.0, interval - (time.monotonic() - started)))


if __name__ == "__main__":
    main()
