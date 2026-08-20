import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { fetchSites, SiteSnapshot } from "../api";
import StatusBadge from "../components/StatusBadge";

const POLL_MS = 4000;

export default function Dashboard() {
  const [sites, setSites] = useState<SiteSnapshot[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;

    async function load() {
      try {
        const data = await fetchSites();
        if (!cancelled) {
          setSites(data);
          setError(null);
        }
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
  }, []);

  return (
    <div className="page">
      <h1>Elevator Occupancy - All Sites</h1>
      {error && <p className="error">Could not reach cloud backend: {error}</p>}
      {sites.length === 0 && !error && <p>No sites have reported yet.</p>}

      <div className="site-grid">
        {sites.map((site) => (
          <Link to={`/site/${site.site_id}`} key={site.site_id} className="site-card">
            <div className="site-card-header">
              <h2>{site.site_id}</h2>
              <StatusBadge status={site.status} />
            </div>
            <p>
              People: <strong>{site.people_count}</strong> ({site.people_capacity_percentage.toFixed(0)}% capacity)
            </p>
            <p>
              Floor Occupancy: <strong>{site.occupancy_percentage.toFixed(0)}%</strong>
              {"  "}| Available: {site.available_percentage.toFixed(0)}%
            </p>
            {!site.is_calibrated && <p className="estimate-tag">Uncalibrated - estimate only</p>}
            <p className="timestamp">Last update: {site.timestamp}</p>
          </Link>
        ))}
      </div>
    </div>
  );
}
