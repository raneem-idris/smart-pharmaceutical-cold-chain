"""Shared feature engineering for the 2-DHT cold-chain temperature prediction pipeline."""

from __future__ import annotations

import numpy as np
import pandas as pd

DROP_ZONE_COLS = [
    "T_TS", "RH_TS",
    "T_VD", "RH_VD",
    "T_DS", "RH_DS",
    "T_FC", "RH_FC",
]

RAW_SENSOR_COLS = ["T_MS", "RH_MS", "T_AMB", "RH_AMB"]

FEATURE_COLS = [
    "T_MS",
    "RH_MS",
    "T_AMB",
    "RH_AMB",
    "T_diff",
    "AH_MS",
    "AH_AMB",
    "AH_diff",
    "T_MS_lag_5m",
    "T_MS_lag_15m",
    "T_MS_lag_30m",
    "T_MS_lag_60m",
    "dT_MS_5m",
    "dT_MS_15m",
    "dRH_MS_5m",
    "dRH_MS_15m",
    "dAH_MS_5m",
    "T_MS_roll_mean_30m",
    "T_MS_roll_std_30m",
    "T_MS_roll_mean_60m",
    "T_MS_roll_std_60m",
    "T_MS_roll_mean_120m",
    "T_AMB_roll_mean_60m",
    "T_MS_ema_3h",
    "T_MS_ema_6h",
    "T_MS_ema_12h",
    "T_AMB_ema_3h",
    "steps_since_spike",
    "cycle_pos_mean30",
    "cycle_pos_mean60",
]


def absolute_humidity(temp_c: pd.Series, rh_pct: pd.Series) -> pd.Series:
    """Compute absolute humidity (g/m^3) from temperature (C) and relative humidity (%)."""
    es = 6.112 * np.exp((17.67 * temp_c) / (temp_c + 243.5))
    return (es * rh_pct * 2.1674) / (273.15 + temp_c)


def _steps_since_door_spike(d_temp: pd.Series, d_ah: pd.Series, max_steps: int = 36) -> pd.Series:
    """Estimate steps since last door-open proxy spike (warm + moist air jump)."""
    is_spike = (d_temp > 0.5) & (d_ah > 0.3)
    steps = []
    counter = max_steps
    for flag in is_spike.fillna(False):
        counter = 0 if flag else min(counter + 1, max_steps)
        steps.append(counter)
    return pd.Series(steps, index=d_temp.index, dtype=float)


def build_features(df: pd.DataFrame, include_targets: bool = True) -> pd.DataFrame:
    """Sort by Time, drop unused zones, engineer 2-DHT features, and optionally build targets."""
    data = df.drop(columns=[c for c in DROP_ZONE_COLS if c in df.columns]).copy()
    data = data.sort_values("Time").reset_index(drop=True)

    # Physics features from the 2 DHT sensors
    data["T_diff"] = data["T_AMB"] - data["T_MS"]
    data["AH_MS"] = absolute_humidity(data["T_MS"], data["RH_MS"])
    data["AH_AMB"] = absolute_humidity(data["T_AMB"], data["RH_AMB"])
    data["AH_diff"] = data["AH_AMB"] - data["AH_MS"]

    # Lags (5-minute sampling: 1=5m, 3=15m, 6=30m, 12=60m, 24=120m)
    for label, steps in [("5m", 1), ("15m", 3), ("30m", 6), ("60m", 12)]:
        data[f"T_MS_lag_{label}"] = data["T_MS"].shift(steps)

    # Rates of change
    data["dT_MS_5m"] = data["T_MS"] - data["T_MS"].shift(1)
    data["dT_MS_15m"] = data["T_MS"] - data["T_MS"].shift(3)
    data["dRH_MS_5m"] = data["RH_MS"] - data["RH_MS"].shift(1)
    data["dRH_MS_15m"] = data["RH_MS"] - data["RH_MS"].shift(3)
    data["dAH_MS_5m"] = data["AH_MS"] - data["AH_MS"].shift(1)

    # Rolling thermal history
    data["T_MS_roll_mean_30m"] = data["T_MS"].rolling(6).mean()
    data["T_MS_roll_std_30m"] = data["T_MS"].rolling(6).std()
    data["T_MS_roll_mean_60m"] = data["T_MS"].rolling(12).mean()
    data["T_MS_roll_std_60m"] = data["T_MS"].rolling(12).std()
    data["T_MS_roll_mean_120m"] = data["T_MS"].rolling(24).mean()
    data["T_AMB_roll_mean_60m"] = data["T_AMB"].rolling(12).mean()

    # Multi-hour thermal inertia EMAs (3h=36, 6h=72, 12h=144 steps at 5-min intervals)
    data["T_MS_ema_3h"] = data["T_MS"].ewm(span=36, adjust=False).mean()
    data["T_MS_ema_6h"] = data["T_MS"].ewm(span=72, adjust=False).mean()
    data["T_MS_ema_12h"] = data["T_MS"].ewm(span=144, adjust=False).mean()
    data["T_AMB_ema_3h"] = data["T_AMB"].ewm(span=36, adjust=False).mean()

    # Door-open proxy from sudden temp + absolute-humidity jump
    data["steps_since_spike"] = _steps_since_door_spike(data["dT_MS_5m"], data["dAH_MS_5m"])

    # Compressor / cooling cycle phase relative to recent rolling mean
    data["cycle_pos_mean30"] = data["T_MS"] - data["T_MS_roll_mean_30m"]
    data["cycle_pos_mean60"] = data["T_MS"] - data["T_MS_roll_mean_60m"]

    if include_targets:
        data["target_TP"] = data["TP"]
        data["target_T_MS_15m"] = data["T_MS"].shift(-3)
        data["target_T_MS_30m"] = data["T_MS"].shift(-6)

    # Drop raw Time so the model does not memorize elapsed minutes
    if "Time" in data.columns:
        data = data.drop(columns=["Time"])

    return data
