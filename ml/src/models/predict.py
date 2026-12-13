"""Run inference using the trained 2-DHT models on recent sensor readings."""

from __future__ import annotations

from pathlib import Path

import joblib
import pandas as pd

from features import FEATURE_COLS, build_features

BASE_DIR = Path(__file__).resolve().parent
MODELS_DIR = BASE_DIR / "saved_models"
WARMUP_SEED_PATH = BASE_DIR / "data" / "warmup_seed.csv"
MIN_HISTORY_ROWS = 24


def _prepend_warmup_seed(sensor_history: pd.DataFrame) -> pd.DataFrame:
    """Prepend aligned 2-hour dataset seed rows when fewer than 24 live rows are available."""
    live = sensor_history.sort_values("Time").reset_index(drop=True)
    needed = MIN_HISTORY_ROWS - len(live)
    if needed <= 0 or not WARMUP_SEED_PATH.exists():
        return live

    seed = pd.read_csv(WARMUP_SEED_PATH).tail(needed).copy().reset_index(drop=True)
    first_live = live.iloc[0]

    # Shift seed timestamps to precede the first live reading in 5-minute steps
    seed["Time"] = [first_live["Time"] - 5 * (needed - i) for i in range(needed)]

    # Align seed baseline to the first live reading to avoid an artificial ΔT spike
    for col in ["T_MS", "RH_MS", "T_AMB", "RH_AMB"]:
        seed[col] = seed[col] + (first_live[col] - seed[col].iloc[-1])

    return pd.concat([seed, live], ignore_index=True)


def predict_latest(sensor_history: pd.DataFrame, use_dataset_seed: bool = True) -> dict[str, float]:
    """
    Predict current product temp (TP) and inside air temp 15m/30m ahead.
    Automatically seeds from data/warmup_seed.csv if fewer than 24 rows are provided.
    """
    history = _prepend_warmup_seed(sensor_history) if use_dataset_seed else sensor_history
    feat_df = build_features(history, include_targets=False).dropna(subset=FEATURE_COLS)
    if feat_df.empty:
        raise ValueError("Need at least 24 valid 5-minute rows (or enable use_dataset_seed=True).")

    latest_X = feat_df[FEATURE_COLS].iloc[[-1]]

    tp_bundle = joblib.load(MODELS_DIR / "model_tp.joblib")
    f15_bundle = joblib.load(MODELS_DIR / "model_future_15m.joblib")
    f30_bundle = joblib.load(MODELS_DIR / "model_future_30m.joblib")

    def _run(bundle: dict) -> float:
        pred = float(bundle["model"].predict(latest_X)[0])
        if bundle.get("is_delta", False):
            pred += float(latest_X["T_MS"].iloc[0])
        return pred

    return {
        "predicted_product_temp_C": _run(tp_bundle),
        "predicted_inside_air_15m_C": _run(f15_bundle),
        "predicted_inside_air_30m_C": _run(f30_bundle),
    }


if __name__ == "__main__":
    # Instant prediction test with just 1 live reading (auto-seeded with 2h dataset history)
    one_live_row = pd.DataFrame([{
        "Time": 0,
        "T_MS": 5.2,
        "RH_MS": 58.0,
        "T_AMB": 28.0,
        "RH_AMB": 68.0,
    }])
    result = predict_latest(one_live_row, use_dataset_seed=True)
    print("Instant 1-row 2-DHT inference result:", result)
