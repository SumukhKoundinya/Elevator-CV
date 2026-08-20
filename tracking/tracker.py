"""
Lightweight multi-object tracker.

Goal: give every detected person (and object) a persistent ID across frames so
the reported people count is stable rather than flickering, without pulling in
a heavy dependency like DeepSORT. This is a centroid tracker with greedy
nearest-neighbour matching, which is enough for the low-speed, small-scene
conditions inside an elevator.
"""
from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import numpy as np

from detection.detector import Detection


def _bottom_center(bbox: Tuple[float, float, float, float]) -> Tuple[float, float]:
    x1, y1, x2, y2 = bbox
    return ((x1 + x2) / 2.0, y2)


@dataclass
class Track:
    track_id: int
    class_name: str
    bbox: Tuple[float, float, float, float]
    confidence: float
    centroid: Tuple[float, float]
    velocity: Tuple[float, float] = (0.0, 0.0)
    disappeared: int = 0
    footprint: Optional[np.ndarray] = None  # polygon points in bird's-eye space, filled in by occupancy module


class CentroidTracker:
    """
    Tracks detections of a single semantic group (e.g. "people" or "objects")
    using the bottom-center point of each bounding box as its floor-contact
    location. Run one instance for people and one for objects so IDs never
    collide between the two groups.
    """

    def __init__(self, max_disappeared: int = 15, max_distance: float = 150.0):
        self.max_disappeared = max_disappeared
        self.max_distance = max_distance  # pixel distance threshold for a valid match
        self._next_id = itertools.count(1)
        self.tracks: Dict[int, Track] = {}

    def update(self, detections: List[Detection]) -> List[Track]:
        centroids = [_bottom_center(d.bbox) for d in detections]

        if not self.tracks:
            for det, centroid in zip(detections, centroids):
                self._register(det, centroid)
            return list(self.tracks.values())

        if not detections:
            for track_id in list(self.tracks.keys()):
                self.tracks[track_id].disappeared += 1
                if self.tracks[track_id].disappeared > self.max_disappeared:
                    del self.tracks[track_id]
            return list(self.tracks.values())

        track_ids = list(self.tracks.keys())
        track_centroids = np.array([self.tracks[tid].centroid for tid in track_ids])
        det_centroids = np.array(centroids)

        # pairwise distance matrix (tracks x detections)
        dist_matrix = np.linalg.norm(track_centroids[:, None, :] - det_centroids[None, :, :], axis=2)

        matched_tracks = set()
        matched_dets = set()

        # greedy matching: repeatedly pick the smallest remaining distance
        flat_order = np.dstack(np.unravel_index(np.argsort(dist_matrix, axis=None), dist_matrix.shape))[0]
        for row, col in flat_order:
            row, col = int(row), int(col)
            if row in matched_tracks or col in matched_dets:
                continue
            if dist_matrix[row, col] > self.max_distance:
                continue
            track_id = track_ids[row]
            det, new_centroid = detections[col], centroids[col]
            old_centroid = self.tracks[track_id].centroid
            velocity = (new_centroid[0] - old_centroid[0], new_centroid[1] - old_centroid[1])
            self.tracks[track_id] = Track(
                track_id=track_id,
                class_name=det.class_name,
                bbox=det.bbox,
                confidence=det.confidence,
                centroid=new_centroid,
                velocity=velocity,
                disappeared=0,
            )
            matched_tracks.add(row)
            matched_dets.add(col)

        # unmatched existing tracks age out
        for row, track_id in enumerate(track_ids):
            if row not in matched_tracks:
                self.tracks[track_id].disappeared += 1
                if self.tracks[track_id].disappeared > self.max_disappeared:
                    del self.tracks[track_id]

        # unmatched detections become new tracks
        for col, (det, centroid) in enumerate(zip(detections, centroids)):
            if col not in matched_dets:
                self._register(det, centroid)

        return list(self.tracks.values())

    def _register(self, detection: Detection, centroid: Tuple[float, float]) -> None:
        track_id = next(self._next_id)
        self.tracks[track_id] = Track(
            track_id=track_id,
            class_name=detection.class_name,
            bbox=detection.bbox,
            confidence=detection.confidence,
            centroid=centroid,
        )


class TemporalSmoother:
    """Smooths a noisy integer signal (e.g. people count) using a sliding-window mode."""

    def __init__(self, window: int = 10):
        self.window = max(1, window)
        self._history: List[int] = []

    def update(self, value: int) -> int:
        self._history.append(value)
        if len(self._history) > self.window:
            self._history.pop(0)
        # mode of the recent window avoids momentary flicker while still reacting
        # quickly to sustained changes (e.g. someone actually entering/leaving)
        values, counts = np.unique(self._history, return_counts=True)
        return int(values[np.argmax(counts)])
