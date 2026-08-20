"""
Edge web service: runs the occupancy pipeline continuously in a background
thread and exposes it over HTTP for a local on-site dashboard (and optionally
pushes anonymous aggregate snapshots to a cloud backend for multi-site
monitoring).

Run:
    uvicorn edge_service.app:app --host 0.0.0.0 --port 8000

Or:
    python -m edge_service.app --source 0

Privacy: only the local dashboard (same network) can see the annotated video
stream. The cloud push (`cloud.enabled` in config) sends ONLY the numeric
snapshot (people count, occupancy %, status, timestamp) - never frames.
"""
from __future__ import annotations

import argparse
import json
import os
import threading
import time
from dataclasses import asdict
from typing import Optional

import cv2
import requests
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse

from config import load_config, AppConfig, DEFAULT_CONFIG_PATH
from geometry.calibration import load_calibration, DEFAULT_CALIBRATION_PATH
from engine import OccupancyEngine


class EdgeState:
    """Thread-safe holder for the most recent frame/snapshot produced by the background loop."""

    def __init__(self):
        self._lock = threading.Lock()
        self.latest_jpeg: Optional[bytes] = None
        self.latest_snapshot: Optional[dict] = None
        self.latest_status: Optional[str] = None
        self.running = False
        self.error: Optional[str] = None

    def update(self, jpeg_bytes: bytes, snapshot: dict, status: str) -> None:
        with self._lock:
            self.latest_jpeg = jpeg_bytes
            self.latest_snapshot = snapshot
            self.latest_status = status

    def snapshot_copy(self) -> Optional[dict]:
        with self._lock:
            return dict(self.latest_snapshot) if self.latest_snapshot else None

    def jpeg_copy(self) -> Optional[bytes]:
        with self._lock:
            return self.latest_jpeg


state = EdgeState()


def _push_to_cloud(cfg: AppConfig, snapshot: dict) -> None:
    payload = {"site_id": cfg.edge.site_id, "edge_url": cfg.edge.public_url or None, **snapshot}
    try:
        requests.post(
            f"{cfg.cloud.url.rstrip('/')}/api/ingest",
            json=payload,
            headers={"X-API-Key": cfg.cloud.api_key},
            timeout=3,
        )
    except requests.RequestException as exc:
        # Cloud connectivity issues must never crash the edge device's local pipeline.
        print(f"[cloud push failed] {exc}")


def _background_loop(engine: OccupancyEngine, cfg: AppConfig) -> None:
    state.running = True
    last_push = 0.0
    try:
        while state.running:
            result = engine.step()
            if not result.ok:
                state.error = "video source ended or disconnected"
                time.sleep(1.0)
                continue

            ok, buf = cv2.imencode(".jpg", result.composite_frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
            snapshot_dict = asdict(result.snapshot)
            if ok:
                state.update(buf.tobytes(), snapshot_dict, result.status)

            if cfg.cloud.enabled:
                now = time.time()
                if now - last_push >= cfg.cloud.push_interval_seconds:
                    last_push = now
                    _push_to_cloud(cfg, snapshot_dict)
    finally:
        engine.release()


def create_app(source: str, config_path: str = DEFAULT_CONFIG_PATH, calibration_path: str = DEFAULT_CALIBRATION_PATH) -> FastAPI:
    cfg = load_config(config_path, calibration_path)
    calibration = load_calibration(calibration_path)

    app = FastAPI(title="Elevator Occupancy Edge Service")
    # NOTE: "*" is convenient for local development. Restrict to the dashboard's
    # actual origin(s) before exposing this service beyond a trusted local network.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["GET"],
        allow_headers=["*"],
    )

    engine = OccupancyEngine(cfg, calibration, source)
    thread = threading.Thread(target=_background_loop, args=(engine, cfg), daemon=True)
    thread.start()

    @app.get("/api/health")
    def health():
        return {"ok": True, "site_id": cfg.edge.site_id, "running": state.running}

    @app.get("/api/status")
    def status():
        snapshot = state.snapshot_copy()
        if snapshot is None:
            raise HTTPException(status_code=503, detail="No frames processed yet")
        return JSONResponse({"site_id": cfg.edge.site_id, **snapshot})

    @app.get("/api/history")
    def history(limit: int = 200):
        if not os.path.exists(cfg.logging.json_path):
            return []
        with open(cfg.logging.json_path, "r") as f:
            try:
                data = json.load(f)
            except json.JSONDecodeError:
                data = []
        return data[-limit:]

    @app.get("/api/stream")
    def stream():
        if not cfg.edge.enable_video_stream:
            raise HTTPException(status_code=403, detail="Video stream disabled in config")

        def frame_generator():
            while True:
                jpeg = state.jpeg_copy()
                if jpeg is not None:
                    yield (b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpeg + b"\r\n")
                time.sleep(0.05)

        return StreamingResponse(frame_generator(), media_type="multipart/x-mixed-replace; boundary=frame")

    return app


def _parse_args():
    parser = argparse.ArgumentParser(description="Elevator occupancy edge web service")
    parser.add_argument("--source", default=None, help="Camera index, video file path, or RTSP URL (overrides config)")
    parser.add_argument("--config", default=DEFAULT_CONFIG_PATH)
    parser.add_argument("--calibration", default=DEFAULT_CALIBRATION_PATH)
    return parser.parse_args()


_args = _parse_args() if __name__ == "__main__" else None
_cfg_for_import = load_config(DEFAULT_CONFIG_PATH, DEFAULT_CALIBRATION_PATH)
app = create_app(
    source=(_args.source if _args and _args.source else _cfg_for_import.camera.source),
    config_path=(_args.config if _args else DEFAULT_CONFIG_PATH),
    calibration_path=(_args.calibration if _args else DEFAULT_CALIBRATION_PATH),
)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=_cfg_for_import.edge.host, port=_cfg_for_import.edge.port)
