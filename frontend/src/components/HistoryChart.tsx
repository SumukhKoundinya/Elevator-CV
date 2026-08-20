import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer } from "recharts";
import type { SiteSnapshot } from "../api";

function formatTime(ts: string): string {
  const d = new Date(ts);
  return isNaN(d.getTime()) ? ts : d.toLocaleTimeString();
}

export default function HistoryChart({ history }: { history: SiteSnapshot[] }) {
  const data = history.map((h) => ({
    time: formatTime(h.timestamp),
    "Occupancy %": h.occupancy_percentage,
    "People Capacity %": h.people_capacity_percentage,
    "People Count": h.people_count,
  }));

  return (
    <ResponsiveContainer width="100%" height={300}>
      <LineChart data={data}>
        <CartesianGrid strokeDasharray="3 3" />
        <XAxis dataKey="time" tick={{ fontSize: 11 }} />
        <YAxis yAxisId="pct" domain={[0, 100]} tick={{ fontSize: 11 }} />
        <YAxis yAxisId="count" orientation="right" allowDecimals={false} tick={{ fontSize: 11 }} />
        <Tooltip />
        <Legend />
        <Line yAxisId="pct" type="monotone" dataKey="Occupancy %" stroke="#e06b1f" dot={false} />
        <Line yAxisId="pct" type="monotone" dataKey="People Capacity %" stroke="#2e6ee0" dot={false} />
        <Line yAxisId="count" type="stepAfter" dataKey="People Count" stroke="#2e9e44" dot={false} />
      </LineChart>
    </ResponsiveContainer>
  );
}
