import { linkLabel, num, tempState, timeOfDay } from "../format.js";

/** Individual readings, newest first (as the API returns them). */
export default function ReadingsTable({ rows }) {
  if (!rows || rows.length === 0) {
    return <p className="muted">No readings yet.</p>;
  }
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th scope="col">Time</th>
            <th scope="col" className="n">Chamber</th>
            <th scope="col" className="n">Chamber humidity</th>
            <th scope="col" className="n">Room</th>
            <th scope="col" className="n">Room humidity</th>
            <th scope="col">Sent over</th>
            <th scope="col">Status</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => {
            const state = tempState(r.temperature);
            return (
              <tr key={r.id} className={r.is_alert ? "row-alert" : undefined}>
                <td>{timeOfDay(r.recorded_at)}</td>
                <td className="n">{num(r.temperature)} °C</td>
                <td className="n">{num(r.humidity)} %</td>
                <td className="n">{num(r.ambient_temperature)} °C</td>
                <td className="n">{num(r.ambient_humidity)} %</td>
                <td>{linkLabel(r.connection_type)}</td>
                <td>
                  <span className={`tag is-${state}`}>
                    {state === "heat" ? "Too warm" : state === "cold" ? "Too cold" : "In range"}
                  </span>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
