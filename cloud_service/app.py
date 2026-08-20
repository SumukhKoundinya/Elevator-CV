"""
Cloud backend: receives anonymous aggregate occupancy snapshots pushed from one
or more edge devices and serves a multi-site overview + history for the
frontend dashboard.

Run:
    uvicorn cloud_service.app:app --host 0.0.0.0 --port 9000

Security note: this MVP uses a single shared API key (`api_key` in
cloud_service/config.json, overridable via the CLOUD_API_KEY env var) for all
edge devices. For a real multi-tenant deployment, issue a distinct API key per
site_id and store them hashed in the database instead.
"""
from __future__ import annotations

import json
import os
from typing import List, Optional

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from cloud_service.db import init_db, insert_snapshot, list_sites, get_history

CONFIG_PATH = os.path.join(os.path.dirname(__file__), "config.json")


def _load_config() -> dict:
    with open(CONFIG_PATH, "r") as f:
        cfg = json.load(f)
    cfg["api_key"] = os.environ.get("CLOUD_API_KEY", cfg["api_key"])
    cfg["db_path"] = os.environ.get("CLOUD_DB_PATH", cfg["db_path"])
    return cfg


cfg = _load_config()
os.makedirs(os.path.dirname(cfg["db_path"]) or ".", exist_ok=True)
init_db(cfg["db_path"])

app = FastAPI(title="Elevator Occupancy Cloud Backend")
app.add_middleware(
    CORSMiddleware,
    allow_origins=cfg["cors_origins"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


class SnapshotIn(BaseModel):
    site_id: str
    edge_url: Optional[str] = None
    timestamp: str
    people_count: int
    people_capacity_percentage: float
    occupied_area: float
    total_area: float
    occupancy_percentage: float
    available_percentage: float
    status: str
    is_calibrated: bool


def require_api_key(x_api_key: Optional[str] = Header(default=None)) -> None:
    if x_api_key != cfg["api_key"]:
        raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key")


@app.get("/api/health")
def health():
    return {"ok": True}


@app.post("/api/ingest", dependencies=[Depends(require_api_key)])
def ingest(snapshot: SnapshotIn):
    insert_snapshot(cfg["db_path"], {**snapshot.model_dump(), "is_calibrated": int(snapshot.is_calibrated)})
    return {"ok": True}


@app.get("/api/sites")
def sites() -> List[dict]:
    return list_sites(cfg["db_path"])


@app.get("/api/sites/{site_id}/history")
def site_history(site_id: str, limit: int = 200):
    rows = get_history(cfg["db_path"], site_id, limit)
    if not rows:
        # not an error - a real but quiet/new site simply has no data yet
        return []
    return rows
