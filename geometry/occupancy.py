"""
Spatial occupancy estimation.

Core idea (see project README "Occupancy calculation" section): floor space
used by a person or object is NOT the pixel area of its bounding box. Instead:

1. Take the bottom-center of the bounding box as the floor-contact point.
2. Warp that point into the bird's-eye floor-plane coordinate system.
3. Draw an approximate circular/elliptical footprint around it, sized from a
   configurable radius (people) or from the object's warped bbox width (objects).
4. Rasterize every footprint into a shared binary mask with cv2.fillPoly /
   cv2.ellipse, taking the union (np.maximum) so overlapping people/objects are
   never double-counted.
5. occupied_area = sum(mask); total_area = sum(floor_mask); percentages follow.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Tuple

import cv2
import numpy as np

from geometry.floor_plane import FloorPlane
from tracking.tracker import Track

# --- crowding classification -------------------------------------------------

LOW, MODERATE, HIGH, CRITICAL = "LOW", "MODERATE", "HIGH", "CRITICAL"


def classify_crowding(occupancy_pct: float, low_threshold: float, medium_threshold: float, high_threshold: float) -> str:
    if occupancy_pct < low_threshold:
        return LOW
    if occupancy_pct < medium_threshold:
        return MODERATE
    if occupancy_pct < high_threshold:
        return HIGH
    return CRITICAL


def people_capacity_percentage(people_count: int, max_people: int) -> float:
    if max_people <= 0:
        return 0.0
    return min(100.0, (people_count / max_people) * 100.0)


def overall_status(spatial_status: str, people_capacity_pct: float, people_capacity_critical: float) -> str:
    """Elevator is flagged CRITICAL if either spatial occupancy OR people-count capacity is critical."""
    if spatial_status == CRITICAL or people_capacity_pct >= people_capacity_critical:
        return CRITICAL
    return spatial_status


# --- footprint estimation ----------------------------------------------------

def _bottom_center(bbox: Tuple[float, float, float, float]) -> Tuple[float, float]:
    x1, y1, x2, y2 = bbox
    return ((x1 + x2) / 2.0, y2)


def person_footprint_polygon(track: Track, floor_plane: FloorPlane, radius_m: float, n_points: int = 16) -> np.ndarray:
    """Circle polygon (bird's-eye pixel coords) approximating a standing person's floor contact area."""
    center_img = np.array([_bottom_center(track.bbox)])
    center_bev = floor_plane.warp_points(center_img)[0]
    radius_px = floor_plane.meters_to_pixels_radius(radius_m)
    angles = np.linspace(0, 2 * np.pi, n_points, endpoint=False)
    circle = np.stack([
        center_bev[0] + radius_px * np.cos(angles),
        center_bev[1] + radius_px * np.sin(angles),
    ], axis=1)
    return circle.astype(np.int32)


def object_footprint_polygon(track: Track, floor_plane: FloorPlane, radius_scale: float, n_points: int = 16) -> np.ndarray:
    """
    Circle polygon for an object footprint. The radius is derived from the object's
    bounding-box width warped into bird's-eye space (wider box -> larger footprint),
    scaled down by `radius_scale` because a bbox width overestimates true floor contact.
    """
    x1, y1, x2, y2 = track.bbox
    bottom_left = (x1, y2)
    bottom_right = (x2, y2)
    warped = floor_plane.warp_points(np.array([bottom_left, bottom_right]))
    bbox_width_bev = np.linalg.norm(warped[1] - warped[0])
    radius_px = max(4.0, (bbox_width_bev / 2.0) * radius_scale)
    center_bev = warped.mean(axis=0)
    angles = np.linspace(0, 2 * np.pi, n_points, endpoint=False)
    circle = np.stack([
        center_bev[0] + radius_px * np.cos(angles),
        center_bev[1] + radius_px * np.sin(angles),
    ], axis=1)
    return circle.astype(np.int32)


@dataclass
class OccupancyResult:
    occupancy_mask: np.ndarray       # uint8 0/1, bird's-eye canvas size
    floor_mask: np.ndarray           # uint8 0/1, bird's-eye canvas size
    person_footprints: List[np.ndarray]
    object_footprints: List[np.ndarray]
    occupied_area: float
    total_area: float
    occupancy_percentage: float
    available_percentage: float


def build_occupancy(
    floor_plane: FloorPlane,
    person_tracks: List[Track],
    object_tracks: List[Track],
    person_radius_m: float,
    object_radius_scale: float,
) -> OccupancyResult:
    floor_mask = floor_plane.floor_mask()
    occupancy_mask = np.zeros_like(floor_mask)

    person_footprints = [person_footprint_polygon(t, floor_plane, person_radius_m) for t in person_tracks]
    object_footprints = [object_footprint_polygon(t, floor_plane, object_radius_scale) for t in object_tracks]

    for polygon in person_footprints + object_footprints:
        single_mask = np.zeros_like(floor_mask)
        cv2.fillPoly(single_mask, [polygon], 1)
        # union, not sum: overlapping people/objects must not be double-counted
        occupancy_mask = np.maximum(occupancy_mask, single_mask)

    # only count occupancy within the usable floor region
    occupancy_mask = np.minimum(occupancy_mask, floor_mask)

    occupied_area = float(np.sum(occupancy_mask))
    total_area = float(np.sum(floor_mask))
    occupancy_pct = (occupied_area / total_area * 100.0) if total_area > 0 else 0.0
    available_pct = 100.0 - occupancy_pct

    return OccupancyResult(
        occupancy_mask=occupancy_mask,
        floor_mask=floor_mask,
        person_footprints=person_footprints,
        object_footprints=object_footprints,
        occupied_area=occupied_area,
        total_area=total_area,
        occupancy_percentage=occupancy_pct,
        available_percentage=available_pct,
    )
