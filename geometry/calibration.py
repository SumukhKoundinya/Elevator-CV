"""
Calibration data model: the four image-space corner points of the usable
elevator floor, the physical dimensions they correspond to, and persistence
to/from config/calibration.json.

This file only deals with *data* (load/save/validate). The actual homography
math lives in geometry/floor_plane.py so calibration.py stays a small, testable
data layer.
"""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from typing import List, Optional, Tuple

Point = Tuple[float, float]

DEFAULT_CALIBRATION_PATH = os.path.join("config", "calibration.json")


@dataclass
class CalibrationData:
    # Image-space corners of the usable floor, in this order:
    # top-left, top-right, bottom-right, bottom-left
    corners: List[Point]
    floor_width: float = 1.5   # meters
    floor_depth: float = 1.8   # meters
    output_width: int = 600    # bird's-eye canvas size in pixels
    output_height: int = 800
    source_frame_width: int = 0
    source_frame_height: int = 0

    def is_valid(self) -> bool:
        return len(self.corners) == 4

    def to_dict(self) -> dict:
        return asdict(self)

    @staticmethod
    def from_dict(data: dict) -> "CalibrationData":
        return CalibrationData(
            corners=[tuple(p) for p in data["corners"]],
            floor_width=data.get("floor_width", 1.5),
            floor_depth=data.get("floor_depth", 1.8),
            output_width=data.get("output_width", 600),
            output_height=data.get("output_height", 800),
            source_frame_width=data.get("source_frame_width", 0),
            source_frame_height=data.get("source_frame_height", 0),
        )


def save_calibration(calibration: CalibrationData, path: str = DEFAULT_CALIBRATION_PATH) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w") as f:
        json.dump(calibration.to_dict(), f, indent=2)


def load_calibration(path: str = DEFAULT_CALIBRATION_PATH) -> Optional[CalibrationData]:
    if not os.path.exists(path):
        return None
    with open(path, "r") as f:
        data = json.load(f)
    return CalibrationData.from_dict(data)
