"""
Perspective transformation from the raw camera view into a bird's-eye
representation of the elevator floor.

Why this matters: a person standing near the camera occupies far more pixels
than a person standing at the back of the elevator, even though they may take
up the same physical floor space. Warping into a top-down rectangle removes
this perspective distortion so footprint sizes become comparable regardless of
where someone stands.
"""
from __future__ import annotations

from typing import Optional, Tuple

import cv2
import numpy as np

from geometry.calibration import CalibrationData


class FloorPlane:
    """
    Wraps a homography that maps image-space points to bird's-eye floor-plane
    points, plus the metadata needed to convert pixel areas to real-world
    square meters (when calibration data is available).
    """

    def __init__(self, calibration: Optional[CalibrationData], frame_shape: Tuple[int, int]):
        self.calibration = calibration
        self.frame_h, self.frame_w = frame_shape[:2]

        if calibration is not None and calibration.is_valid():
            self.is_calibrated = True
            self.output_width = calibration.output_width
            self.output_height = calibration.output_height
            self.floor_width_m = calibration.floor_width
            self.floor_depth_m = calibration.floor_depth
            src = np.array(calibration.corners, dtype=np.float32)
        else:
            # Uncalibrated fallback: treat the whole frame as the floor.
            # Results are still produced but must be labeled as rough estimates
            # (see AppConfig.calibration is None handling in main.py).
            self.is_calibrated = False
            self.output_width = 600
            self.output_height = 800
            self.floor_width_m = None
            self.floor_depth_m = None
            src = np.array(
                [[0, 0], [self.frame_w, 0], [self.frame_w, self.frame_h], [0, self.frame_h]],
                dtype=np.float32,
            )

        dst = np.array(
            [
                [0, 0],
                [self.output_width, 0],
                [self.output_width, self.output_height],
                [0, self.output_height],
            ],
            dtype=np.float32,
        )
        self.homography = cv2.getPerspectiveTransform(src, dst)

        if self.is_calibrated:
            self.pixels_per_meter_x = self.output_width / self.floor_width_m
            self.pixels_per_meter_y = self.output_height / self.floor_depth_m
        else:
            # No physical scale known; assume the floor maps to output canvas 1:1
            # so relative/percentage calculations are still meaningful, but absolute
            # meter-based numbers should not be trusted (and are not reported).
            self.pixels_per_meter_x = None
            self.pixels_per_meter_y = None

    def warp_image(self, frame: np.ndarray) -> np.ndarray:
        return cv2.warpPerspective(frame, self.homography, (self.output_width, self.output_height))

    def warp_points(self, points: np.ndarray) -> np.ndarray:
        """points: Nx2 array of (x, y) image coordinates -> Nx2 bird's-eye coordinates."""
        pts = np.array(points, dtype=np.float32).reshape(-1, 1, 2)
        warped = cv2.perspectiveTransform(pts, self.homography)
        return warped.reshape(-1, 2)

    def floor_mask(self) -> np.ndarray:
        """Binary mask (uint8, 0/1) of the usable floor within the bird's-eye canvas."""
        return np.ones((self.output_height, self.output_width), dtype=np.uint8)

    def meters_to_pixels_radius(self, radius_m: float) -> float:
        """Approximate a metric radius as a pixel radius in the bird's-eye canvas."""
        if self.pixels_per_meter_x is None:
            # Uncalibrated: fall back to a fraction of the canvas size instead of a
            # real physical unit. This keeps footprints proportionate but the
            # resulting areas are NOT physically meaningful (see is_calibrated).
            return radius_m * (self.output_width / 1.5)
        avg_ppm = (self.pixels_per_meter_x + self.pixels_per_meter_y) / 2.0
        return radius_m * avg_ppm
