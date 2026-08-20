"""
Reusable occupancy pipeline, decoupled from any particular front end.

`OccupancyEngine.step()` runs one frame through detect -> track -> occupancy ->
classify -> visualize -> log, and returns the results. This is used by:
  - main.py            (local OpenCV desktop window)
  - edge_service/app.py (FastAPI service exposing JSON status + MJPEG stream)

Keeping this logic in one place means the desktop app and the web/edge API
never drift out of sync with each other.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Optional

import cv2
import numpy as np

from config import AppConfig
from geometry.calibration import CalibrationData
from geometry.floor_plane import FloorPlane
from geometry.occupancy import build_occupancy, classify_crowding, people_capacity_percentage, overall_status
from detection.detector import YoloDetector
from detection.person_detector import PersonDetector
from detection.object_detector import ObjectDetector
from tracking.tracker import CentroidTracker, TemporalSmoother
from visualization.overlay import (
    draw_tracks, draw_floor_boundary, draw_hud, render_birdseye, compose_display,
    PERSON_COLOR, OBJECT_COLOR,
)
from analytics.metrics import MetricsLogger, make_snapshot, OccupancySnapshot


def _open_capture(source: str, width: int, height: int) -> cv2.VideoCapture:
    src = int(source) if str(source).isdigit() else source
    cap = cv2.VideoCapture(src)
    if not cap.isOpened():
        raise RuntimeError(f"Could not open video source: {source}")
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
    return cap


def _scale_detections(detections, scale_x: float, scale_y: float):
    scaled = []
    for d in detections:
        x1, y1, x2, y2 = d.bbox
        d.bbox = (x1 * scale_x, y1 * scale_y, x2 * scale_x, y2 * scale_y)
        scaled.append(d)
    return scaled


@dataclass
class FrameResult:
    ok: bool
    display_frame: Optional[np.ndarray] = None   # annotated camera view
    birdseye_frame: Optional[np.ndarray] = None  # top-down occupancy view
    composite_frame: Optional[np.ndarray] = None # side-by-side of the above
    snapshot: Optional[OccupancySnapshot] = None
    status: Optional[str] = None
    fps: float = 0.0
    inference_ms: float = 0.0


class OccupancyEngine:
    def __init__(self, cfg: AppConfig, calibration: Optional[CalibrationData], source: str):
        self.cfg = cfg
        self.calibration = calibration
        self.cap = _open_capture(source, cfg.camera.capture_width, cfg.camera.capture_height)

        self.detector = YoloDetector(
            model_name=cfg.detection.model_name,
            confidence_threshold=cfg.detection.confidence_threshold,
            device=cfg.detection.device,
        )
        self.person_filter = PersonDetector()
        self.object_filter = ObjectDetector(object_classes=cfg.detection.object_classes)

        self.person_tracker = CentroidTracker(max_disappeared=cfg.tracking.max_disappeared, max_distance=150.0)
        self.object_tracker = CentroidTracker(max_disappeared=cfg.tracking.max_disappeared, max_distance=150.0)
        self.people_smoother = TemporalSmoother(window=cfg.tracking.smoothing_window)

        self.logger = MetricsLogger(
            csv_path=cfg.logging.csv_path,
            json_path=cfg.logging.json_path,
            interval_seconds=cfg.logging.interval_seconds,
            enabled=cfg.logging.enabled,
        )

        self.floor_plane: Optional[FloorPlane] = None
        self.frame_index = 0
        self._last_person_dets = []
        self._last_object_dets = []
        self._prev_time = time.time()

    def step(self) -> FrameResult:
        ok, frame = self.cap.read()
        if not ok:
            return FrameResult(ok=False)

        if self.floor_plane is None:
            self.floor_plane = FloorPlane(self.calibration, frame.shape)

        cfg = self.cfg
        run_inference = cfg.camera.frame_skip <= 0 or self.frame_index % (cfg.camera.frame_skip + 1) == 0
        inference_ms = 0.0

        if run_inference:
            infer_w = cfg.camera.inference_width
            scale = infer_w / frame.shape[1]
            infer_h = int(frame.shape[0] * scale)
            small_frame = cv2.resize(frame, (infer_w, infer_h))

            t0 = time.time()
            raw_detections = self.detector.detect(small_frame)
            inference_ms = (time.time() - t0) * 1000.0

            raw_detections = _scale_detections(raw_detections, 1.0 / scale, 1.0 / scale)
            self._last_person_dets = self.person_filter.filter(raw_detections)
            self._last_object_dets = self.object_filter.filter(raw_detections)

        person_tracks = self.person_tracker.update(self._last_person_dets)
        object_tracks = self.object_tracker.update(self._last_object_dets)

        occupancy = build_occupancy(
            self.floor_plane,
            person_tracks,
            object_tracks,
            person_radius_m=cfg.footprint.person_radius_m,
            object_radius_scale=cfg.footprint.object_radius_scale,
        )

        raw_people_count = len(person_tracks)
        people_count = self.people_smoother.update(raw_people_count)
        people_capacity_pct = people_capacity_percentage(people_count, cfg.elevator.max_people)

        spatial_status = classify_crowding(
            occupancy.occupancy_percentage,
            cfg.occupancy.low_threshold,
            cfg.occupancy.medium_threshold,
            cfg.occupancy.high_threshold,
        )
        status = overall_status(spatial_status, people_capacity_pct, cfg.occupancy.people_capacity_critical)

        now = time.time()
        fps = 1.0 / max(1e-6, now - self._prev_time)
        self._prev_time = now

        snapshot = make_snapshot(
            people_count=people_count,
            people_capacity_pct=people_capacity_pct,
            occupied_area=occupancy.occupied_area,
            total_area=occupancy.total_area,
            occupancy_pct=occupancy.occupancy_percentage,
            available_pct=occupancy.available_percentage,
            status=status,
            is_calibrated=self.floor_plane.is_calibrated,
        )
        self.logger.maybe_log(snapshot)

        display_frame = frame.copy()
        draw_floor_boundary(display_frame, self.calibration)
        draw_tracks(display_frame, person_tracks, PERSON_COLOR, "Person")
        draw_tracks(display_frame, object_tracks, OBJECT_COLOR, "Object")
        draw_hud(
            display_frame,
            people_count,
            cfg.elevator.max_people,
            people_capacity_pct,
            occupancy,
            status,
            self.floor_plane.is_calibrated,
            fps,
            inference_ms,
        )
        birdseye_frame = render_birdseye(occupancy, self.floor_plane.is_calibrated)
        composite_frame = compose_display(display_frame, birdseye_frame)

        self.frame_index += 1

        return FrameResult(
            ok=True,
            display_frame=display_frame,
            birdseye_frame=birdseye_frame,
            composite_frame=composite_frame,
            snapshot=snapshot,
            status=status,
            fps=fps,
            inference_ms=inference_ms,
        )

    def release(self) -> None:
        self.cap.release()
