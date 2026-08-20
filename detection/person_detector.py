"""
Person filtering layer.

Does not run its own inference - it filters the raw `Detection` list produced
by a single `BaseDetector.detect()` call (shared with object_detector.py) so a
frame is only run through the model once. This keeps the pipeline efficient
on edge hardware while still giving "person detection" its own module as
requested by the architecture.
"""
from __future__ import annotations

from typing import List

from detection.detector import Detection

PERSON_CLASS = "person"


class PersonDetector:
    def __init__(self, min_confidence: float = 0.0):
        self.min_confidence = min_confidence

    def filter(self, detections: List[Detection]) -> List[Detection]:
        return [
            d for d in detections
            if d.class_name == PERSON_CLASS and d.confidence >= self.min_confidence
        ]
