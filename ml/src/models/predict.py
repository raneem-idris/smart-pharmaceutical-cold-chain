"""Run inference using the trained 2-DHT models on recent sensor readings."""

from __future__ import annotations

from pathlib import Path

import joblib
import pandas as pd

from features import FEATURE_COLS, build_features

MODELS_DIR = Path(__file__).resolve().parent / "saved_models"


def predict_latest(sensor_history: pd.DataFrame) -> dict[str, float]:
    """
    Given at least 24 rows (2 hours at 5-min intervals) of
    Time, T_MS, RH_MS, T_AMB, RH_AMB, predict current product temp (TP)
    and inside air temp 30 minutes ahead.
    """
    feat_df = build_features(sensor_history, include_targets=False).dropna(subset=FEATURE_COLS)
    if feat_df.empty:
        raise ValueError("Need at least 24 valid 5-minute rows (2 hours) to compute rolling features.")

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
    # Quick smoke test with 25 synthetic 5-minute rows simulating a 2-DHT Peltier box
    rows = []
    for i in range(25):
        rows.append({
            "Time": i * 5,
            "T_MS": 6.5 - 0.05 * i,
            "RH_MS": 58.0 + 0.1 * i,
            "T_AMB": 29.0,
            "RH_AMB": 70.0,
        })
    sample_df = pd.DataFrame(rows)
    result = predict_latest(sample_df)
    print("Sample 2-DHT inference result:", result)
