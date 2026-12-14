# Dashboard

Web interface for monitoring the pharmaceutical refrigerator.

## What it shows

- **Chamber temperature:** shown on a thermometer with the 2–18 °C normal range, with a plain
  "in range / too warm / too cold" message.
- **Current conditions:** chamber humidity, room temperature and humidity, whether the last reading
  came over MQTT or the HTTP backup, and how long ago.
- **Connection status:** receiving data, no recent data (nothing for 90 s), or backend unreachable.
- **ML forecast:**
  - the estimated product temperature now,
  - the chamber temperature in 15 and 30 minutes,
  - forecasts start with the first reading; until 2 hours of live readings exist they are marked
    as early forecasts (the rest of the history comes from the training data).
- **Charts for 15 min, 1 h, 6 h or 24 h:**
  - chamber temperature, with out-of-range points in red and the forecast as a dashed line,
  - room temperature,
  - chamber vs room humidity.
- **Recent readings:** a table of the newest individual readings.

Long time ranges use averaged points from the backend, so the 24-hour view loads about 360 points
instead of about 29,000 readings.

## Technologies

- React 18 + Vite
- Charts drawn as plain SVG (no chart library)
- Polls the REST API every 5 s (forecast every 30 s)

## Run

Needs Node.js 18+ and the backend running (see `backend/README.md`).

```bash
cd dashboard/src
npm install
npm run dev
```

Open http://localhost:5173.

The backend address defaults to `http://localhost:8000`. To change it, copy `.env.example` to `.env`
and edit `VITE_API_URL`.

## Files

| File | Purpose |
| --- | --- |
| `app/App.jsx` | Page layout and data loading |
| `app/components/Thermometer.jsx` | Thermometer scale with the safe range |
| `app/components/Forecast.jsx` | ML forecast cards / history progress |
| `app/components/TrendChart.jsx` | History chart (one or two lines, optional safe band and forecast) |
| `app/components/ReadingsTable.jsx` | Recent readings table |
| `app/api.js` | Calls to the backend |
| `app/config.js` | Device ID, safe range, polling intervals, time ranges |
| `app/styles.css` | Colours (light and dark mode) and layout |

If you change the safe range, update both `app/config.js` and `TEMP_MIN_C` / `TEMP_MAX_C` in the
backend's `.env`.
