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

/** The ML models' latest output. */
export default function Forecast({ status, error, now }) {
  if (error) {
    return <p className="muted">The forecast is unavailable while the backend can’t be reached.</p>;
  }
  if (!status) {
    return <p className="muted">Loading the forecast…</p>;
  }

  const { prediction, full_history_minutes: full } = status;

  if (!prediction) {
    return (
      <p className="muted">
        Waiting for the first forecast. It appears within a minute of the first reading reaching the backend.
      </p>
    );
  }

  const ageMin = (now - new Date(prediction.predicted_at).getTime()) / 60000;
  const stale = ageMin > FORECAST_STALE_MIN;
  const early = prediction.history_minutes < full;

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
          : early
            ? `Early forecast, updated ${ago(prediction.predicted_at, now)}: ${prediction.history_minutes} of ${full} minutes are live readings; the rest is filled in from the training data, so accuracy improves as history builds up.`
            : `Updated ${ago(prediction.predicted_at, now)} from ${prediction.history_minutes} minutes of readings.`}
      </p>
    </div>
  );
}
