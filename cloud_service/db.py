"""
Minimal SQLite persistence for the cloud backend.

Only anonymous aggregate occupancy snapshots are stored (see analytics/metrics.py
on the edge side) - no video, no images, no per-person identity.
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from typing import Iterator, List, Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    site_id TEXT NOT NULL,
    edge_url TEXT,
    timestamp TEXT NOT NULL,
    people_count INTEGER NOT NULL,
    people_capacity_percentage REAL NOT NULL,
    occupied_area REAL NOT NULL,
    total_area REAL NOT NULL,
    occupancy_percentage REAL NOT NULL,
    available_percentage REAL NOT NULL,
    status TEXT NOT NULL,
    is_calibrated INTEGER NOT NULL,
    received_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_snapshots_site ON snapshots(site_id, id DESC);
"""


def init_db(db_path: str) -> None:
    with sqlite3.connect(db_path) as conn:
        conn.executescript(SCHEMA)


@contextmanager
def get_conn(db_path: str) -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def insert_snapshot(db_path: str, snapshot: dict) -> None:
    with get_conn(db_path) as conn:
        conn.execute(
            """
            INSERT INTO snapshots (
                site_id, edge_url, timestamp, people_count, people_capacity_percentage,
                occupied_area, total_area, occupancy_percentage, available_percentage,
                status, is_calibrated
            ) VALUES (:site_id, :edge_url, :timestamp, :people_count, :people_capacity_percentage,
                      :occupied_area, :total_area, :occupancy_percentage, :available_percentage,
                      :status, :is_calibrated)
            """,
            snapshot,
        )
        conn.commit()


def list_sites(db_path: str) -> List[dict]:
    """Latest snapshot per site_id."""
    with get_conn(db_path) as conn:
        rows = conn.execute(
            """
            SELECT s.* FROM snapshots s
            INNER JOIN (
                SELECT site_id, MAX(id) AS max_id FROM snapshots GROUP BY site_id
            ) latest ON s.site_id = latest.site_id AND s.id = latest.max_id
            ORDER BY s.site_id
            """
        ).fetchall()
        return [dict(r) for r in rows]


def get_history(db_path: str, site_id: str, limit: int = 200) -> List[dict]:
    with get_conn(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM snapshots WHERE site_id = ? ORDER BY id DESC LIMIT ?",
            (site_id, limit),
        ).fetchall()
        return [dict(r) for r in reversed(rows)]
