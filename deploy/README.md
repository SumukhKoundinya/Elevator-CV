# Deployment Guide

This system has three independently deployable pieces:

1. **Edge service** - runs on (or near) the device physically connected to the elevator camera.
   Does the actual CV pipeline (detection, tracking, occupancy calc) and serves a local
   dashboard/API. This is the only piece that ever touches raw video.
2. **Cloud backend** - optional, for monitoring multiple elevators from one place.
   Receives anonymous aggregate snapshots only (no video/images) from edge devices.
3. **Frontend** - the React dashboard, talks to the cloud backend (and, per-site, directly
   to an edge device's `/api/stream` for the live view).

```mermaid
flowchart LR
    Cam[Elevator Camera] --> Edge[Edge Service\n(detect/track/occupancy)]
    Edge -- MJPEG local stream --> Dash[On-site viewer]
    Edge -- anonymous snapshot every N sec --> Cloud[Cloud Backend + DB]
    Cloud --> FE[Frontend Dashboard]
    Edge -. live stream link .-> FE
```

## 1. Edge device (per elevator)

Requirements: a camera (USB/RTSP), and a device that can run Python + PyTorch
(mini-PC, Jetson Nano/Orin, or a modern Raspberry Pi with a lighter model).

### Option A: Docker

```
docker build -f Dockerfile.edge -t elevator-edge .
docker run --rm -p 8000:8000 --device=/dev/video0 \
  -v $(pwd)/config:/app/config \
  elevator-edge
```
(Drop `--device` and set `camera.source` to an RTSP URL in
`config/elevator_config.yaml` for IP cameras.)

### Option B: systemd (bare metal, useful on SBCs where camera/GPU passthrough
into Docker is finicky)

```
python -m venv .venv
.venv/bin/pip install -r requirements.txt
sudo cp deploy/elevator-edge.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now elevator-edge
```

Before starting the service, calibrate once:
```
.venv/bin/python calibration/calibrate.py --source 0
```

Set `edge.public_url` in `config/elevator_config.yaml` to this device's LAN
address (e.g. `http://192.168.1.50:8000`) so the frontend can link to its live
stream. Set `edge.site_id` to a unique name per elevator. Enable `cloud.enabled`
and point `cloud.url` / `cloud.api_key` at your cloud backend if you're using one.

## 2. Cloud backend (optional, for multi-site monitoring)

```
docker compose up -d cloud-api
```
Set `CLOUD_API_KEY` to a real secret (must match `cloud.api_key` on every edge
device) before exposing this beyond a trusted network.

## 3. Frontend

```
docker compose up -d frontend
```
Or for local development:
```
cd frontend
npm install
npm run dev
```
Set `VITE_CLOUD_API_URL` (see `frontend/.env.example`) to the cloud backend's
address.

## Notes on scaling to many elevators

- Each edge device only needs outbound HTTPS/HTTP access to the cloud backend's
  `/api/ingest` endpoint - no inbound access required unless you also want to
  view its live stream remotely (in which case put it behind a VPN or reverse
  proxy, since the MJPEG endpoint has no auth in this MVP).
- The cloud backend is stateless aside from its SQLite file; swap in
  Postgres for higher write volume/multi-instance deployments (only `cloud_service/db.py`
  would need to change).
