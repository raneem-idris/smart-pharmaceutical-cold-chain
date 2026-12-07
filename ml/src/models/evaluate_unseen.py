"""Evaluate saved models on the 25 unseen test fridges and show sample predictions."""

from __future__ import annotations

from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error
from sklearn.model_selection import GroupShuffleSplit

from features import FEATURE_COLS
from train import DEFAULT_ZIP, MODELS_DIR, load_dataset


def get_unseen_test_df(zip_path: Path) -> pd.DataFrame:
    """Reproduce the exact 20% unseen-fridge split used during training."""
    df = load_dataset(zip_path)
    valid = df.dropna(subset=["target_TP", "target_T_MS_30m"] + FEATURE_COLS).reset_index(drop=True)
    splitter = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=42)
    _, test_idx = next(splitter.split(valid[FEATURE_COLS], valid["target_TP"], groups=valid["fridge_id"]))
    return valid.iloc[test_idx].reset_index(drop=True)


def main() -> None:
    test_df = get_unseen_test_df(DEFAULT_ZIP)
    tp_bundle = joblib.load(MODELS_DIR / "model_tp.joblib")
    f30_bundle = joblib.load(MODELS_DIR / "model_future_30m.joblib")

    pred_tp = tp_bundle["model"].predict(test_df[FEATURE_COLS])
    if tp_bundle.get("is_delta", False):
        pred_tp = test_df["T_MS"].to_numpy() + pred_tp
    test_df["pred_TP"] = pred_tp

    pred_f30 = f30_bundle["model"].predict(test_df[FEATURE_COLS])
    if f30_bundle.get("is_delta", False):
        pred_f30 = test_df["T_MS"].to_numpy() + pred_f30
    test_df["pred_T_MS_30m"] = pred_f30

    print(f"Unseen test set: {len(test_df):,} rows across {test_df['fridge_id'].nunique()} fridges\n")

    per_fridge = []
    for fid, grp in test_df.groupby("fridge_id"):
        per_fridge.append({
            "fridge_id": fid,
            "rows": len(grp),
            "TP_MAE": mean_absolute_error(grp["target_TP"], grp["pred_TP"]),
            "TP_RMSE": float(np.sqrt(mean_squared_error(grp["target_TP"], grp["pred_TP"]))),
            "F30_MAE": mean_absolute_error(grp["target_T_MS_30m"], grp["pred_T_MS_30m"]),
            "F30_RMSE": float(np.sqrt(mean_squared_error(grp["target_T_MS_30m"], grp["pred_T_MS_30m"]))),
        })
    summary = pd.DataFrame(per_fridge).sort_values("TP_MAE")

    print("=== Per-Fridge Error Summary (25 Unseen Fridges) ===")
    print(f"Product Temp (TP) MAE   -> best: {summary['TP_MAE'].min():.3f} C | median: {summary['TP_MAE'].median():.3f} C | worst: {summary['TP_MAE'].max():.3f} C")
    print(f"Future 30m Air MAE      -> best: {summary['F30_MAE'].min():.3f} C | median: {summary['F30_MAE'].median():.3f} C | worst: {summary['F30_MAE'].max():.3f} C")

    sample_fid = summary.iloc[len(summary) // 2]["fridge_id"]
    sample = test_df[test_df["fridge_id"] == sample_fid].iloc[::60].head(8)
    print(f"\n=== Sample Predictions on Median Unseen Fridge ({sample_fid}, every 5 hours) ===")
    cols = ["T_AMB", "T_MS", "target_TP", "pred_TP", "target_T_MS_30m", "pred_T_MS_30m"]
    print(sample[cols].round(2).to_string(index=False))


if __name__ == "__main__":
    main()
