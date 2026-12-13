import { FORECAST_STALE_MIN } from "../config.js";
import { ago, num, tempState } from "../format.js";

const STATE_WORD = { safe: "In range", heat: "Too warm", cold: "Too cold", unknown: "" };

function Value({ label, value, note }) {
  const state = tempState(value);
  return (
    <div className={`forecast-value is-${state}`}>
      <dt>{label}</dt>
      <dd>
        <span className="forecast-number">{num(value)}</span> °C
        <span className="forecast-state">{STATE_WORD[state]}</span>
      </dd>
      {note && <p className="forecast-note">{note}</p>}
    </div>
  );
}

/** The ML models' latest output, or how much history they still need. */
export default function Forecast({ status, error, now }) {
  if (error) {
    return <p className="muted">The forecast is unavailable while the backend can’t be reached.</p>;
  }
  if (!status) {
    return <p className="muted">Loading the forecast…</p>;
  }

  const { prediction, history_minutes: have, required_minutes: need } = status;

  if (!prediction) {
    const pct = Math.min(100, Math.round((have / need) * 100));
    return (
      <div className="forecast-waiting">
        <p>
          Collecting history: <strong>{Math.min(have, need)} of {need} minutes</strong>. The models need 2 hours of
          unbroken readings before the first forecast.
        </p>
        <div className="progress" role="progressbar" aria-valuemin={0} aria-valuemax={need} aria-valuenow={Math.min(have, need)}>
          <span style={{ width: `${pct}%` }} />
        </div>
      </div>
    );
  }

  const ageMin = (now - new Date(prediction.predicted_at).getTime()) / 60000;
  const stale = ageMin > FORECAST_STALE_MIN;

  return (
    <div className={stale ? "is-stale" : undefined}>
      <dl className="forecast">
        <Value
          label="Product now (estimated)"
          value={prediction.product_temperature}
          note="Vials warm and cool more slowly than the air around them."
        />
        <Value label="Chamber in 15 min" value={prediction.chamber_temperature_15m} />
        <Value label="Chamber in 30 min" value={prediction.chamber_temperature_30m} />
      </dl>
      <p className="muted forecast-meta">
        {stale
          ? `Forecast paused: no recent readings. Last forecast ${ago(prediction.predicted_at, now)}.`
          : `Updated ${ago(prediction.predicted_at, now)} from ${prediction.history_minutes} minutes of readings.`}
      </p>
    </div>
  );
}
