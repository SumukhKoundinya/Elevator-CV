"""
Structured logging of occupancy metrics for analytics/auditing.

Privacy note: only aggregate, anonymous numbers are recorded (counts, areas,
percentages, status). No raw video, no per-person identity, no face data is
ever written by this module.
"""
from __future__ import annotations

import csv
import json
import os
import time
from dataclasses import asdict, dataclass
from typing import Optional


@dataclass
class OccupancySnapshot:
    timestamp: str
    people_count: int
    people_capacity_percentage: float
    occupied_area: float
    total_area: float
    occupancy_percentage: float
    available_percentage: float
    status: str
    is_calibrated: bool


class MetricsLogger:
    def __init__(self, csv_path: str, json_path: str, interval_seconds: float = 1.0, enabled: bool = True):
        self.enabled = enabled
        self.csv_path = csv_path
        self.json_path = json_path
        self.interval_seconds = interval_seconds
        self._last_log_time = 0.0

        if self.enabled:
            os.makedirs(os.path.dirname(csv_path) or ".", exist_ok=True)
            os.makedirs(os.path.dirname(json_path) or ".", exist_ok=True)
            if not os.path.exists(csv_path):
                with open(csv_path, "w", newline="") as f:
                    writer = csv.writer(f)
                    writer.writerow(list(OccupancySnapshot.__dataclass_fields__.keys()))
            if not os.path.exists(json_path):
                with open(json_path, "w") as f:
                    json.dump([], f)

    def maybe_log(self, snapshot: OccupancySnapshot) -> bool:
        """Logs at most once per `interval_seconds`. Returns True if a log entry was written."""
        if not self.enabled:
            return False
        now = time.time()
        if now - self._last_log_time < self.interval_seconds:
            return False
        self._last_log_time = now
        self._append_csv(snapshot)
        self._append_json(snapshot)
        return True

    def _append_csv(self, snapshot: OccupancySnapshot) -> None:
        with open(self.csv_path, "a", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(list(asdict(snapshot).values()))

    def _append_json(self, snapshot: OccupancySnapshot) -> None:
        with open(self.json_path, "r+") as f:
            try:
                data = json.load(f)
            except json.JSONDecodeError:
                data = []
            data.append(asdict(snapshot))
            f.seek(0)
            json.dump(data, f, indent=2)
            f.truncate()


def make_snapshot(
    people_count: int,
    people_capacity_pct: float,
    occupied_area: float,
    total_area: float,
    occupancy_pct: float,
    available_pct: float,
    status: str,
    is_calibrated: bool,
) -> OccupancySnapshot:
    return OccupancySnapshot(
        timestamp=time.strftime("%Y-%m-%dT%H:%M:%S"),
        people_count=people_count,
        people_capacity_percentage=round(people_capacity_pct, 2),
        occupied_area=round(occupied_area, 2),
        total_area=round(total_area, 2),
        occupancy_percentage=round(occupancy_pct, 2),
        available_percentage=round(available_pct, 2),
        status=status,
        is_calibrated=is_calibrated,
    )
