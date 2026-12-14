import { useEffect, useState } from "react";
import { API_URL, fetchHistory, fetchLatest, fetchPrediction, fetchRecent } from "./api.js";
import Forecast from "./components/Forecast.jsx";
import ReadingsTable from "./components/ReadingsTable.jsx";
import Thermometer from "./components/Thermometer.jsx";
import TrendChart from "./components/TrendChart.jsx";
import {
  DEVICE_ID, DEVICE_NAME, FORECAST_STALE_MIN, POLL_MS, PREDICTION_POLL_MS, RANGES, SAFE_MAX_C, SAFE_MIN_C, STALE_AFTER_S,
} from "./config.js";
import { ago, linkLabel, num, tempState } from "./format.js";
import { usePolling } from "./usePolling.js";

const VERDICT = {
  safe: { title: "Within the safe range", detail: `The chamber is between ${SAFE_MIN_C} and ${SAFE_MAX_C} °C.` },
  heat: { title: "Too warm", detail: `The chamber is above ${SAFE_MAX_C} °C. Check that the door is closed and the cooling is running.` },
  cold: { title: "Too cold", detail: `The chamber is below ${SAFE_MIN_C} °C. Vaccines can be damaged by freezing.` },
  unknown: { title: "Waiting for data", detail: "No temperature has been received yet." },
};

function useNow(intervalMs = 1000) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), intervalMs);
    return () => clearInterval(id);
  }, [intervalMs]);
  return now;
}

function LinkStatus({ latest, error, now }) {
  let state = "live";
  let text = "Receiving data";
  if (error) {
    state = "down";
    text = "Backend unreachable";
  } else if (!latest) {
    state = "idle";
    text = "No readings yet";
  } else if ((now - new Date(latest.recorded_at).getTime()) / 1000 > STALE_AFTER_S) {
    state = "idle";
    text = "No recent data";
  }
  return (
    <span className={`link is-${state}`} role="status">
      <span className="link-dot" aria-hidden="true" />
      {text}
    </span>
  );
}

/** Forecast points to draw after the chamber line, only while the forecast is fresh. */
function forecastPoints(status, now) {
  const p = status?.prediction;
  if (!p || (now - new Date(p.predicted_at).getTime()) / 60000 > FORECAST_STALE_MIN) return null;
  const base = new Date(p.data_until).getTime();
  return [
    { t: base + 15 * 60000, v: p.chamber_temperature_15m },
    { t: base + 30 * 60000, v: p.chamber_temperature_30m },
  ];
}

export default function App() {
  const [rangeIndex, setRangeIndex] = useState(1);
  const range = RANGES[rangeIndex];
  const now = useNow();

  const { data: latest, error: latestError } = usePolling(() => fetchLatest(DEVICE_ID), POLL_MS);
  const { data: history, error: historyError } = usePolling(
    () => fetchHistory(DEVICE_ID, range.minutes, range.bucket),
    POLL_MS,
    [rangeIndex],
  );
  const { data: recent } = usePolling(() => fetchRecent(DEVICE_ID), POLL_MS);
  const { data: forecast, error: forecastError } = usePolling(() => fetchPrediction(DEVICE_ID), PREDICTION_POLL_MS);

  const error = latestError || historyError;
  const rows = history || [];
  const state = tempState(latest?.temperature);
  const verdict = VERDICT[state];
  // Judged with the dashboard's own range, like the red points, so older readings stored under another limit agree.
  const leftRange = rows.some((r) => ["heat", "cold"].includes(tempState(r.temperature)));
  const loading = latest === undefined && !error;

  return (
    <div className="page">
      <header className="top">
        <div>
          <h1>{DEVICE_NAME}</h1>
          <p className="muted">Vaccine storage, device {DEVICE_ID}</p>
        </div>
        <LinkStatus latest={latest} error={error} now={now} />
      </header>

      {error && (
        <div className="notice is-error" role="alert">
          <strong>Can’t reach the backend at {API_URL}.</strong> Start it with{" "}
          <code>docker compose up</code> in the <code>backend</code> folder, or set <code>VITE_API_URL</code> in{" "}
          <code>.env</code> if it runs somewhere else.
        </div>
      )}

      {!error && latest === null && (
        <div className="notice">
          <strong>No readings stored yet.</strong> Check that the ESP32 is on and that the MQTT subscriber is
          connected to the same broker and topic as the firmware (<code>warehouse/sensors</code>):{" "}
          <code>docker compose logs -f subscriber</code>.
        </div>
      )}

      <section className={`hero is-${state}`} aria-busy={loading}>
        <Thermometer temperature={latest?.temperature} state={state} />
        <div className="hero-body">
          <p className="muted hero-label">Chamber temperature</p>
          <p className="reading">
            <span className="reading-value">{num(latest?.temperature)}</span>
            <span className="reading-unit">°C</span>
          </p>
          <h2 className="verdict">{verdict.title}</h2>
          <p className="verdict-detail">{verdict.detail}</p>

          <dl className="facts">
            <div>
              <dt>Chamber humidity</dt>
              <dd>{num(latest?.humidity)} %</dd>
            </div>
            <div>
              <dt>Room</dt>
              <dd>
                {num(latest?.ambient_temperature)} °C, {num(latest?.ambient_humidity, 0)} %
              </dd>
            </div>
            <div>
              <dt>Sent over</dt>
              <dd>{linkLabel(latest?.connection_type)}</dd>
            </div>
            <div>
              <dt>Last reading</dt>
              <dd>{latest ? ago(latest.recorded_at, now) : "–"}</dd>
            </div>
          </dl>
        </div>
      </section>

      <section className="panel">
        <div>
          <h2>Forecast</h2>
          <p className="muted">From the ML models, run every 5 minutes on the readings above.</p>
        </div>
        <Forecast status={forecast} error={forecastError} now={now} />
      </section>

      <section className="panel">
        <div className="panel-head">
          <div>
            <h2>Chamber temperature</h2>
            <p className="muted">
              {leftRange
                ? `Left the ${SAFE_MIN_C}–${SAFE_MAX_C} °C range during this period (red points).`
                : `Stayed within ${SAFE_MIN_C}–${SAFE_MAX_C} °C during this period.`}
              {forecastPoints(forecast, now) && " Dashed line: the 15 and 30 minute forecast."}
            </p>
          </div>
          <div className="range" role="group" aria-label="Time range">
            {RANGES.map((r, i) => (
              <button key={r.minutes} type="button" aria-pressed={rangeIndex === i} onClick={() => setRangeIndex(i)}>
                {r.label}
              </button>
            ))}
          </div>
        </div>
        <TrendChart
          rows={rows}
          field="temperature"
          unit="°C"
          label="Chamber temperature"
          band={{ min: SAFE_MIN_C, max: SAFE_MAX_C }}
          forecast={forecastPoints(forecast, now)}
        />
      </section>

      <div className="pair">
        <section className="panel">
          <h2>Room temperature</h2>
          <TrendChart rows={rows} field="ambient_temperature" unit="°C" label="Room temperature" height={170} />
        </section>
        <section className="panel">
          <h2>Humidity</h2>
          <TrendChart
            rows={rows}
            series={[
              { field: "humidity", label: "Chamber" },
              { field: "ambient_humidity", label: "Room" },
            ]}
            unit="%"
            label="Humidity"
            height={170}
          />
        </section>
      </div>

      <section className="panel">
        <h2>Recent readings</h2>
        <ReadingsTable rows={recent} />
      </section>

      <footer className="muted">
        Door status and shelf inventory will appear here once the firmware sends them.
      </footer>
    </div>
  );
}
