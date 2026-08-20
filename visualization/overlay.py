"""
Drawing helpers for the two output windows:
  1. The annotated camera view (bboxes, IDs, HUD text, floor boundary).
  2. The bird's-eye occupancy view (footprints, occupied vs free floor).
"""
from __future__ import annotations

from typing import List, Optional, Tuple

import cv2
import numpy as np

from geometry.calibration import CalibrationData
from geometry.occupancy import OccupancyResult
from tracking.tracker import Track

PERSON_COLOR = (60, 200, 60)
OBJECT_COLOR = (60, 140, 240)
TEXT_COLOR = (255, 255, 255)
STATUS_COLORS = {
    "LOW": (60, 200, 60),
    "MODERATE": (0, 200, 240),
    "HIGH": (0, 120, 255),
    "CRITICAL": (0, 0, 255),
}


def draw_tracks(frame: np.ndarray, tracks: List[Track], color: Tuple[int, int, int], label_prefix: str) -> None:
    for t in tracks:
        x1, y1, x2, y2 = [int(v) for v in t.bbox]
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
        label = f"{label_prefix} {t.track_id} ({t.confidence:.2f})"
        cv2.putText(frame, label, (x1, max(0, y1 - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2)


def draw_floor_boundary(frame: np.ndarray, calibration: Optional[CalibrationData]) -> None:
    if calibration is None or not calibration.is_valid():
        return
    pts = np.array(calibration.corners, dtype=np.int32).reshape(-1, 1, 2)
    cv2.polylines(frame, [pts], isClosed=True, color=(0, 255, 255), thickness=2)


def draw_hud(
    frame: np.ndarray,
    people_count: int,
    max_people: int,
    people_capacity_pct: float,
    occupancy: OccupancyResult,
    status: str,
    is_calibrated: bool,
    fps: float,
    inference_ms: float,
) -> None:
    color = STATUS_COLORS.get(status, TEXT_COLOR)
    lines = [
        f"People: {people_count} / {max_people}   (Capacity {people_capacity_pct:.0f}%)",
        f"Floor Occupancy: {occupancy.occupancy_percentage:.0f}%   Available: {occupancy.available_percentage:.0f}%",
        f"Status: {status}",
        f"FPS: {fps:.0f}   Inference: {inference_ms:.0f} ms",
    ]
    if not is_calibrated:
        lines.append("UNCALIBRATED - values are rough relative estimates only")

    y = 24
    for line in lines:
        line_color = color if line.startswith("Status") else TEXT_COLOR
        cv2.putText(frame, line, (10, y), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 3, cv2.LINE_AA)
        cv2.putText(frame, line, (10, y), cv2.FONT_HERSHEY_SIMPLEX, 0.6, line_color, 1, cv2.LINE_AA)
        y += 24


def render_birdseye(occupancy: OccupancyResult, is_calibrated: bool) -> np.ndarray:
    """Free floor = light gray, occupied floor = red-tinted, footprints outlined."""
    h, w = occupancy.floor_mask.shape
    canvas = np.full((h, w, 3), 230, dtype=np.uint8)  # light gray = free floor
    occupied_bgr = np.array([80, 80, 230], dtype=np.uint8)  # muted red = occupied
    canvas[occupancy.occupancy_mask.astype(bool)] = occupied_bgr

    for polygon in occupancy.person_footprints:
        cv2.polylines(canvas, [polygon], isClosed=True, color=PERSON_COLOR, thickness=2)
    for polygon in occupancy.object_footprints:
        cv2.polylines(canvas, [polygon], isClosed=True, color=OBJECT_COLOR, thickness=2)

    cv2.rectangle(canvas, (0, 0), (w - 1, h - 1), (120, 120, 120), 2)
    label = "Bird's-eye floor (estimate)" if not is_calibrated else "Bird's-eye floor"
    cv2.putText(canvas, label, (8, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (30, 30, 30), 1, cv2.LINE_AA)
    return canvas


def compose_display(camera_frame: np.ndarray, birdseye_frame: np.ndarray) -> np.ndarray:
    """Side-by-side composite: camera view (left) + bird's-eye view (right), matched heights."""
    target_h = camera_frame.shape[0]
    scale = target_h / birdseye_frame.shape[0]
    resized_bev = cv2.resize(birdseye_frame, (int(birdseye_frame.shape[1] * scale), target_h))
    return np.hstack([camera_frame, resized_bev])
