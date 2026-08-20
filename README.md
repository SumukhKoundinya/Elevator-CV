# Elevator CV Occupancy System

A production-oriented MVP that analyzes a camera feed mounted inside an
elevator and estimates **spatial floor occupancy** - not just a people count.

## Why not just count people?

Two people carrying large suitcases can occupy as much floor space as four
people standing close together. This system treats "how many people" and
"how much usable floor space is left" as two separate, complementary
measurements, and computes both.

## Project layout

```
elevator_cv/
├── main.py                    # local OpenCV desktop entry point
├── engine.py                  # OccupancyEngine - the shared pipeline (used by main.py AND edge_service)
├── config.py                  # loads/merges YAML config + calibration.json
├── requirements.txt
├── detection/
│   ├── detector.py             # BaseDetector interface + YoloDetector implementation
│   ├── person_detector.py      # filters raw detections down to "person"
│   └── object_detector.py      # filters raw detections down to space-occupying objects
├── tracking/
│   └── tracker.py               # centroid tracker (persistent IDs) + count smoothing
├── geometry/
│   ├── calibration.py           # calibration data model + load/save
│   ├── floor_plane.py            # homography / bird's-eye perspective warp
│   └── occupancy.py              # footprint estimation + occupancy mask + classification
├── visualization/
│   └── overlay.py                # camera-view + bird's-eye drawing helpers
├── analytics/
│   └── metrics.py                 # CSV/JSON metrics logging (anonymous only)
├── calibration/
│   └── calibrate.py                # interactive 4-point floor calibration tool
├── config/
│   ├── elevator_config.yaml         # all tunable parameters
│   └── calibration.json              # written by calibration/calibrate.py (gitignored)
├── edge_service/
│   └── app.py                         # FastAPI service: runs the engine + serves JSON/MJPEG locally
├── cloud_service/
│   ├── app.py                          # FastAPI backend: ingest + multi-site history (SQLite)
│   ├── db.py
│   └── config.json
├── frontend/                            # React/Vite dashboard (multi-site overview + live view)
└── deploy/                               # Dockerfiles, systemd unit, deployment guide
```

## Web dashboard & multi-site deployment

The CV pipeline can run standalone (`main.py`, OpenCV windows only) or as a web
service with a browser dashboard:

- **`edge_service/app.py`** wraps `OccupancyEngine` in a FastAPI app, exposing
  `/api/status` (JSON snapshot), `/api/stream` (MJPEG, for the local/on-site
  view), and `/api/history`. Runs on the device attached to the camera.
- **`cloud_service/app.py`** optionally aggregates anonymous snapshots (never
  video) from multiple edge devices into SQLite, for a multi-elevator overview.
- **`frontend/`** is a React dashboard: a grid of all sites with status/occupancy,
  and a per-site detail page with a live view (streamed directly from that
  site's edge device) and a history chart.

See [deploy/README.md](deploy/README.md) for Docker/systemd instructions and an
architecture diagram.

## Installation

```
pip install -r requirements.txt
```

`ultralytics` will download the `yolov8n.pt` checkpoint automatically on first
run (requires internet access once; cached afterwards).

## Step 1: Calibrate the elevator floor

```
python calibration/calibrate.py --source 0
```

- Click the 4 floor corners in order: top-left, top-right, bottom-right, bottom-left.
- Press `p` to enter physical floor width/depth (meters) and preview the bird's-eye warp.
- Press `s` to save to `config/calibration.json`.
- Press `q` to quit.

If you skip this step, the system still runs, but the whole camera frame is
treated as the floor and every metric is clearly labeled `UNCALIBRATED` /
"estimate" in the UI and logs, per the no-fake-measurements requirement.

## Step 2: Run the system

```
python main.py --source 0
python main.py --source test_videos/elevator.mp4
python main.py --source rtsp://user:pass@camera-ip/stream
```

Useful flags:
- `--config path/to/config.yaml` - override the default config file
- `--calibration path/to/calibration.json` - override calibration file
- `--no-display` - run headless (for edge deployment / logging-only mode)

Press `q` in the display window to quit.

## Test videos

Any short MP4 filmed from an elevator-ceiling-like angle works for
development. Put clips under `test_videos/` and pass the path via `--source`.
No live elevator camera is required for development or testing.

## How the occupancy calculation works

1. **Detect** people and objects with a YOLO model (`detection/detector.py`).
   Only this file knows about the model; swapping it for a different
   detector/segmentation model later does not require touching tracking,
   geometry, or visualization code.
2. **Track** each detection across frames with a centroid tracker
   (`tracking/tracker.py`) so IDs stay stable and the people count doesn't
   flicker (a sliding-window mode smooths the displayed count).
3. **Warp to bird's-eye**: the bottom-center point of each bounding box
   (the approximate floor-contact point) is transformed via a homography
   (`cv2.getPerspectiveTransform` / `cv2.warpPerspective`) computed from the
   4 calibrated floor corners, correcting for the fact that people/objects
   closer to the camera appear larger than those farther away.
4. **Footprint estimation**: each person becomes a circle of configurable
   radius (`footprint.person_radius_m`) centered on their warped floor point.
   Each object's footprint radius is derived from its own warped bounding-box
   width, scaled by `footprint.object_radius_scale`.
5. **Occupancy mask**: every footprint is rasterized with `cv2.fillPoly` into
   a binary mask, and combined with `np.maximum` (a union) so overlapping
   people/objects are **never double-counted**.
6. **Metrics**:
   - `occupied_area = sum(occupancy_mask)`, `total_area = sum(floor_mask)`
   - `occupancy_percentage = occupied_area / total_area * 100`
   - `available_percentage = 100 - occupancy_percentage`
   - `people_capacity_percentage = people_count / max_people * 100`
7. **Classification**: occupancy percentage is bucketed into
   `LOW / MODERATE / HIGH / CRITICAL` using configurable thresholds. The
   overall elevator status escalates to `CRITICAL` if **either** spatial
   occupancy **or** people-count capacity is critical.

## Configuration

All tunables live in `config/elevator_config.yaml`: camera source/resolution,
elevator physical dimensions, detection model/confidence/device, footprint
radii, occupancy thresholds, tracking parameters, and logging behavior.
Nothing important is hardcoded in the source.

## Assumptions and limitations

- **Monocular RGB only, no depth.** Footprint sizes are geometric
  approximations (circles derived from a single floor-contact point / bbox
  width), not laser-accurate measurements. When `config/calibration.json` is
  missing, results are explicitly labeled as uncalibrated estimates rather
  than presented as real square-meter measurements.
- **Bounding-box based footprints.** Occluded body parts, unusual poses, or
  people standing very close together can bias the footprint size. This is
  designed to be replaced later by pose estimation or segmentation-based
  foot-contact detection (see "Future improvements" below) without changing
  the rest of the pipeline - `geometry/occupancy.py` only needs a floor-contact
  point + a size estimate per detection.
- **COCO class limitations.** Off-the-shelf YOLO models do not have native
  `stroller`, `wheelchair`, or `box` classes; these are included in the config
  as extension points for a future fine-tuned model.
- **Tracking is centroid-based**, not appearance-based - it can lose an ID if
  two people fully swap positions while both are briefly occluded. Acceptable
  for the low-speed, small-scene conditions inside an elevator, but not a
  general-purpose MOT tracker.
- **Privacy by design.** Raw video is never saved by default
  (`logging.save_raw_video: false`), there is no face recognition, and no
  individual is identified - only anonymous per-frame aggregate statistics are
  logged.

## Future improvements (architecture already allows these)

- Replace `YoloDetector` with a segmentation model and estimate footprints
  directly from person/object masks instead of bounding boxes.
- Use pose estimation to locate actual foot-contact points instead of the
  bounding-box bottom-center.
- Fuse a depth camera to get true 3D floor contact and object volume.
- Fuse multiple camera views into a single occupancy map.
- Train a model that directly predicts remaining usable floor space.
- Once physically calibrated per elevator, express areas in real square
  meters instead of percentages only.
