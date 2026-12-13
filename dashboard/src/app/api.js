// Calls to the FastAPI backend (see backend/README.md for the endpoints).
export const API_URL = (import.meta.env.VITE_API_URL || "http://localhost:8000").replace(/\/$/, "");

async function getJson(path) {
  const response = await fetch(`${API_URL}${path}`);
  if (!response.ok) {
    throw new Error(`${path} returned ${response.status}`);
  }
  return response.json();
}

function deviceQuery(deviceId) {
  return deviceId ? `?device_id=${encodeURIComponent(deviceId)}` : "";
}

export function fetchLatest(deviceId) {
  return getJson(`/api/v1/telemetry/latest${deviceQuery(deviceId)}`);
}

/**
 * Readings from the last `minutes`, oldest first, for charting.
 * bucketSeconds averages them on the server: the firmware sends every few seconds,
 * so long ranges would otherwise mean tens of thousands of points.
 */
export async function fetchHistory(deviceId, minutes, bucketSeconds = null, limit = 2000) {
  const params = new URLSearchParams({ limit: String(limit) });
  if (deviceId) params.set("device_id", deviceId);
  if (bucketSeconds) params.set("bucket", String(bucketSeconds));
  params.set("from", new Date(Date.now() - minutes * 60_000).toISOString());
  const rows = await getJson(`/api/v1/telemetry?${params}`);
  return rows.slice().reverse();
}

/** The newest individual readings, newest first. */
export function fetchRecent(deviceId, limit = 12) {
  const params = new URLSearchParams({ limit: String(limit) });
  if (deviceId) params.set("device_id", deviceId);
  return getJson(`/api/v1/telemetry?${params}`);
}

/** { prediction, history_minutes, required_minutes, interval_seconds } */
export function fetchPrediction(deviceId) {
  return getJson(`/api/v1/predictions/latest${deviceQuery(deviceId)}`);
}
