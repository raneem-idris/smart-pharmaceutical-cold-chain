import { useEffect, useRef, useState } from "react";
import { num, timeOfDay } from "../format.js";

const PAD = { top: 12, right: 16, bottom: 26, left: 40 };

function useWidth() {
  const ref = useRef(null);
  const [width, setWidth] = useState(600);
  useEffect(() => {
    if (!ref.current) return;
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width));
    observer.observe(ref.current);
    return () => observer.disconnect();
  }, []);
  return [ref, width];
}

function niceTicks(min, max, count = 4) {
  const span = max - min || 1;
  const raw = span / count;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => span / s <= count) || mag * 10;
  const ticks = [];
  for (let v = Math.ceil(min / step) * step; v <= max + 1e-9; v += step) ticks.push(Number(v.toFixed(6)));
  return ticks;
}

/**
 * Line chart over time of one or more fields of the same unit.
 * series:   [{ field, label }]; the first is drawn strongest. (`field` alone = one series.)
 * band:     optional { min, max } drawn as the safe range; points of the first series outside it are marked.
 * forecast: optional [{ t (ms), v, label }] continuing the first series as a dashed line.
 */
/** Axis values from band.min in steps of 2 (or 4 on a tall range), always including band.max. */
function bandTicks(band, vMin, vMax) {
  const step = vMax - vMin > 16 ? 4 : 2;
  const ticks = [];
  for (let v = band.min - step * Math.ceil((band.min - vMin) / step); v <= vMax; v += step) {
    if (v >= vMin) ticks.push(v);
  }
  if (ticks.includes(band.max)) return ticks;
  // band.max is off the grid: add it and drop grid labels too close to it to read.
  return [...ticks.filter((v) => Math.abs(v - band.max) >= step / 2 + 0.01), band.max].sort((a, b) => a - b);
}

export default function TrendChart({ rows, field, series, unit, band, forecast, height = 220, label }) {
  const [ref, width] = useWidth();
  const [hover, setHover] = useState(null);
  const lines = series || [{ field, label }];

  const timed = rows.map((r) => ({ t: new Date(r.recorded_at).getTime(), row: r }));
  const perLine = lines.map((s) =>
    timed.filter(({ row }) => row[s.field] !== null && row[s.field] !== undefined)
      .map(({ t, row }) => ({ t, v: Number(row[s.field]), row })),
  );
  const main = perLine[0];

  if (main.length < 2) {
    return (
      <div ref={ref} className="chart-empty" style={{ height }}>
        Not enough readings in this time range to draw a trend yet.
      </div>
    );
  }

  const future = (forecast || []).filter((f) => f.v !== null && f.v !== undefined);
  const values = [...perLine.flat().map((p) => p.v), ...future.map((f) => f.v)];
  let vMin = Math.min(...values);
  let vMax = Math.max(...values);
  if (band) {
    vMin = Math.min(vMin, band.min - 1);
    vMax = Math.max(vMax, band.max + 1);
  }
  const vPad = (vMax - vMin) * 0.08 || 1;
  vMin -= vPad;
  vMax += vPad;
  const tMin = Math.min(...perLine.map((p) => (p.length ? p[0].t : Infinity)));
  const tLast = Math.max(...perLine.map((p) => (p.length ? p[p.length - 1].t : -Infinity)));
  const tMax = Math.max(tLast, ...future.map((f) => f.t));

  const innerW = Math.max(10, width - PAD.left - PAD.right);
  const innerH = height - PAD.top - PAD.bottom;
  const x = (t) => PAD.left + ((t - tMin) / (tMax - tMin || 1)) * innerW;
  const y = (v) => PAD.top + (1 - (v - vMin) / (vMax - vMin)) * innerH;
  const pathOf = (pts) => pts.map((p, i) => `${i ? "L" : "M"}${x(p.t).toFixed(1)},${y(p.v).toFixed(1)}`).join("");

  const outside = band ? main.filter((p) => p.v > band.max || p.v < band.min) : [];
  const lastMain = main[main.length - 1];
  const forecastPath = future.length ? pathOf([lastMain, ...future]) : null;
  // With a band, step the labels from its lower limit so both limits appear on the axis.
  const yTicks = band ? bandTicks(band, vMin, vMax) : niceTicks(vMin, vMax);
  const xTicks = [0, 0.5, 1].map((f) => tMin + f * (tMax - tMin));

  function onMove(event) {
    const box = event.currentTarget.getBoundingClientRect();
    const px = event.clientX - box.left;
    let best = timed[0];
    for (const p of timed) if (Math.abs(x(p.t) - px) < Math.abs(x(best.t) - px)) best = p;
    setHover(best);
  }

  return (
    <div ref={ref} className="chart">
      {lines.length > 1 && (
        <ul className="legend">
          {lines.map((s, i) => (
            <li key={s.field} className={`legend-${i}`}>
              <span className="legend-swatch" aria-hidden="true" />
              {s.label}
            </li>
          ))}
        </ul>
      )}
      <svg
        width={width}
        height={height}
        role="img"
        aria-label={`${label}: ${main.length} points from ${timeOfDay(main[0].row.recorded_at)} to ${timeOfDay(
          lastMain.row.recorded_at,
        )}`}
        onMouseMove={onMove}
        onMouseLeave={() => setHover(null)}
      >
        {band && (
          <rect className="chart-band" x={PAD.left} width={innerW} y={y(band.max)} height={y(band.min) - y(band.max)} />
        )}
        {yTicks.map((v) => (
          <g key={v}>
            <line className="chart-grid" x1={PAD.left} x2={PAD.left + innerW} y1={y(v)} y2={y(v)} />
            <text className="chart-axis" x={PAD.left - 8} y={y(v) + 4} textAnchor="end">
              {v}
            </text>
          </g>
        ))}
        {xTicks.map((t, i) => (
          <text key={i} className="chart-axis" x={x(t)} y={height - 6} textAnchor={i === 0 ? "start" : i === 2 ? "end" : "middle"}>
            {new Date(t).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
          </text>
        ))}
        {perLine
          .map((pts, i) => (pts.length > 1 ? <path key={lines[i].field} className={`chart-line line-${i}`} d={pathOf(pts)} /> : null))
          .reverse()}
        {forecastPath && <path className="chart-forecast" d={forecastPath} />}
        {future.map((f) => (
          <circle key={f.t} className="chart-forecast-dot" cx={x(f.t)} cy={y(f.v)} r="4" />
        ))}
        {outside.map((p) => (
          <circle key={p.row.id} className="chart-alert" cx={x(p.t)} cy={y(p.v)} r="3.5" />
        ))}
        {hover && (
          <g>
            <line className="chart-cursor" x1={x(hover.t)} x2={x(hover.t)} y1={PAD.top} y2={PAD.top + innerH} />
            {lines.map((s, i) =>
              hover.row[s.field] === null || hover.row[s.field] === undefined ? null : (
                <circle key={s.field} className={`chart-dot line-${i}`} cx={x(hover.t)} cy={y(Number(hover.row[s.field]))} r="4.5" />
              ),
            )}
          </g>
        )}
      </svg>
      {hover && (
        <div className="chart-tip" style={{ left: Math.min(Math.max(x(hover.t), 80), width - 80), top: 0 }}>
          {lines.map((s) => (
            <strong key={s.field}>
              {lines.length > 1 ? `${s.label} ` : ""}
              {num(hover.row[s.field])} {unit}
            </strong>
          ))}
          <span>{timeOfDay(hover.row.recorded_at)}</span>
        </div>
      )}
    </div>
  );
}
