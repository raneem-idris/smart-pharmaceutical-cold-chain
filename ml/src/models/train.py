"""Train and evaluate 2-DHT cold-chain temperature prediction models."""

from __future__ import annotations

import argparse
import io
import zipfile
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from features import FEATURE_COLS, build_features

DEFAULT_ZIP = Path(__file__).resolve().parent / "data" / "dataverse_files.zip"
MODELS_DIR = Path(__file__).resolve().parent / "saved_models"


def load_dataset(zip_path: Path) -> pd.DataFrame:
    """Load all 01_src/*.txt fridge logs from the zip archive and engineer features per fridge."""
    frames: list[pd.DataFrame] = []
    with zipfile.ZipFile(zip_path, "r") as zf:
        txt_files = sorted(
            name
            for name in zf.namelist()
            if "/01_src/" in name and name.endswith(".txt")
        )
        for name in txt_files:
            fridge_id = Path(name).stem
            raw_bytes = zf.read(name)
            df = pd.read_csv(io.BytesIO(raw_bytes), sep="\t")
            feat_df = build_features(df, include_targets=True)
            feat_df["fridge_id"] = fridge_id
            frames.append(feat_df)

    combined = pd.concat(frames, ignore_index=True)
    return combined


def evaluate_target(
    df: pd.DataFrame,
    target_col: str,
    model_out_path: Path,
    predict_delta: bool = False,
) -> None:
    """Train Ridge baseline and LightGBM on group-split unseen fridges and save the best."""
    valid = df.dropna(subset=[target_col] + FEATURE_COLS).reset_index(drop=True)
    X = valid[FEATURE_COLS]
    y_actual = valid[target_col]
    y_train_target = (y_actual - valid["T_MS"]) if predict_delta else y_actual
    groups = valid["fridge_id"]

    splitter = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=42)
    train_idx, test_idx = next(splitter.split(X, y_actual, groups=groups))

    X_train, X_test = X.iloc[train_idx], X.iloc[test_idx]
    y_train = y_train_target.iloc[train_idx]
    y_test_actual = y_actual.iloc[test_idx]
    t_ms_test = valid["T_MS"].iloc[test_idx]

    n_train_fridges = groups.iloc[train_idx].nunique()
    n_test_fridges = groups.iloc[test_idx].nunique()
    mode_label = " (delta mode)" if predict_delta else ""
    print(f"\n=== Target: {target_col}{mode_label} ===")
    print(
        f"Train rows: {len(X_train):,} ({n_train_fridges} fridges) | "
        f"Test rows: {len(X_test):,} ({n_test_fridges} unseen fridges)"
    )

    models = {
        "Ridge (baseline)": Pipeline([
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
            ("ridge", Ridge(alpha=1.0)),
        ]),
        "LightGBM": LGBMRegressor(
            objective="regression_l1" if predict_delta else "regression",
            n_estimators=500 if predict_delta else 400,
            learning_rate=0.05,
            num_leaves=31,
            subsample_for_bin=50000,
            random_state=42,
            n_jobs=-1,
            verbose=-1,
        ),
    }

    best_name = None
    best_model = None
    best_rmse = float("inf")

    for name, model in models.items():
        model.fit(X_train, y_train)
        raw_preds = model.predict(X_test)
        preds = (t_ms_test + raw_preds) if predict_delta else raw_preds
        mae = mean_absolute_error(y_test_actual, preds)
        rmse = float(np.sqrt(mean_squared_error(y_test_actual, preds)))
        r2 = r2_score(y_test_actual, preds)
        print(f"  {name:18s} -> MAE: {mae:.3f} C | RMSE: {rmse:.3f} C | R2: {r2:.4f}")
        if rmse < best_rmse:
            best_rmse = rmse
            best_name = name
            best_model = model

    if best_model is not None:
        model_out_path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(
            {
                "model": best_model,
                "model_name": best_name,
                "features": FEATURE_COLS,
                "is_delta": predict_delta,
            },
            model_out_path,
        )
        print(f"  Saved best model ({best_name}) to: {model_out_path}")

        if hasattr(best_model, "feature_importances_"):
            importances = pd.Series(
                best_model.feature_importances_, index=FEATURE_COLS
            ).sort_values(ascending=False)
            print("  Top 5 features:", ", ".join(f"{k} ({v})" for k, v in importances.head(5).items()))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--zip-path", type=Path, default=DEFAULT_ZIP)
    args = parser.parse_args()

    print(f"Loading dataset from {args.zip_path} ...")
    df = load_dataset(args.zip_path)
    print(f"Loaded {len(df):,} total rows across {df['fridge_id'].nunique()} fridges.")

    evaluate_target(df, "target_TP", MODELS_DIR / "model_tp.joblib", predict_delta=False)
    evaluate_target(df, "target_T_MS_15m", MODELS_DIR / "model_future_15m.joblib", predict_delta=True)
    evaluate_target(df, "target_T_MS_30m", MODELS_DIR / "model_future_30m.joblib", predict_delta=True)


if __name__ == "__main__":
    main()
