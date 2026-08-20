export interface SiteSnapshot {
  id: number;
  site_id: string;
  edge_url: string | null;
  timestamp: string;
  people_count: number;
  people_capacity_percentage: number;
  occupied_area: number;
  total_area: number;
  occupancy_percentage: number;
  available_percentage: number;
  status: "LOW" | "MODERATE" | "HIGH" | "CRITICAL" | string;
  is_calibrated: number; // sqlite stores booleans as 0/1
  received_at: string;
}

const CLOUD_API_URL = import.meta.env.VITE_CLOUD_API_URL || "http://localhost:9000";

async function getJson<T>(url: string): Promise<T> {
  const res = await fetch(url);
  if (!res.ok) {
    throw new Error(`Request failed (${res.status}): ${url}`);
  }
  return res.json() as Promise<T>;
}

export function fetchSites(): Promise<SiteSnapshot[]> {
  return getJson<SiteSnapshot[]>(`${CLOUD_API_URL}/api/sites`);
}

export function fetchHistory(siteId: string, limit = 200): Promise<SiteSnapshot[]> {
  return getJson<SiteSnapshot[]>(`${CLOUD_API_URL}/api/sites/${encodeURIComponent(siteId)}/history?limit=${limit}`);
}
