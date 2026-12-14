// Dashboard settings. Keep the normal range in sync with TEMP_MIN_C / TEMP_MAX_C in backend/.env.
// 2–18 °C: in the firmware simulation the chamber starts at room temperature (24–28 °C), shows "too warm"
// for about the first 15 minutes, then cools into the range and settles near 4 °C.
export const DEVICE_ID = "VAULT_FRIDGE_01";
export const DEVICE_NAME = "Refrigerator 1";

export const SAFE_MIN_C = 2.0;
export const SAFE_MAX_C = 18.0;

export const POLL_MS = 5000;
export const PREDICTION_POLL_MS = 30000;
// The ESP32 reports every 3 s; no reading for 90 s means the device is probably offline.
export const STALE_AFTER_S = 90;
// A forecast older than this is shown as paused (the predictor runs every 5 minutes).
export const FORECAST_STALE_MIN = 15;

// bucket: seconds per averaged point (null = every reading). Keeps each chart near 360 points.
export const RANGES = [
  { label: "15 min", minutes: 15, bucket: null },
  { label: "1 hour", minutes: 60, bucket: 10 },
  { label: "6 hours", minutes: 360, bucket: 60 },
  { label: "24 hours", minutes: 1440, bucket: 240 },
];
