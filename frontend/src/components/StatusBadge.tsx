import type { SiteSnapshot } from "../api";
import "./StatusBadge.css";

const STATUS_LABEL: Record<string, string> = {
  LOW: "Low",
  MODERATE: "Moderate",
  HIGH: "High",
  CRITICAL: "Critical",
};

export default function StatusBadge({ status }: { status: SiteSnapshot["status"] }) {
  const className = `status-badge status-${status.toLowerCase()}`;
  return <span className={className}>{STATUS_LABEL[status] ?? status}</span>;
}
