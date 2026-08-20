import { useEffect, useState } from "react";
import { useParams, Link } from "react-router-dom";
import { fetchHistory, fetchSites, SiteSnapshot } from "../api";
import StatusBadge from "../components/StatusBadge";
import HistoryChart from "../components/HistoryChart";

const POLL_MS = 3000;

export default function SiteDetail() {
  const { siteId } = useParams<{ siteId: string }>();
  const [latest, setLatest] = useState<SiteSnapshot | null>(null);
  const [history, setHistory] = useState<SiteSnapshot[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!siteId) return;
    let cancelled = false;

    async function load() {
      try {
        const [sites, hist] = await Promise.all([fetchSites(), fetchHistory(siteId!, 200)]);
        if (cancelled) return;
        setLatest(sites.find((s) => s.site_id === siteId) ?? null);
        setHistory(hist);
        setError(null);
      } catch (err) {
        if (!cancelled) setError((err as Error).message);
      }
    }

    load();
    const interval = setInterval(load, POLL_MS);
    return () => {
      cancelled = true;
      clearInterval(interval);
    };
  }, [siteId]);

  return (
    <div className="page">
      <Link to="/">&larr; Back to all sites</Link>
      <h1>{siteId}</h1>
      {error && <p className="error">Could not reach cloud backend: {error}</p>}

      {latest && (
        <div className="site-summary">
          <StatusBadge status={latest.status} />
          <p>
            People: <strong>{latest.people_count}</strong> ({latest.people_capacity_percentage.toFixed(0)}% of capacity)
          </p>
          <p>
            Floor Occupancy: <strong>{latest.occupancy_percentage.toFixed(0)}%</strong>
            {"  "}| Available: {latest.available_percentage.toFixed(0)}%
          </p>
          {!latest.is_calibrated && <p className="estimate-tag">Uncalibrated - estimate only</p>}
        </div>
      )}

      <h2>Live view</h2>
      {latest?.edge_url ? (
        // The cloud backend never stores video; this loads the MJPEG stream
        // directly from the edge device on the local network.
        <img className="live-stream" src={`${latest.edge_url}/api/stream`} alt="Live elevator feed" />
      ) : (
        <p>No live view configured for this site (set `edge.public_url` in the edge device's config).</p>
      )}

      <h2>History</h2>
      {history.length > 0 ? <HistoryChart history={history} /> : <p>No history yet.</p>}
    </div>
  );
}
