"""
Space-occupying object filtering layer (luggage, boxes, strollers, wheelchairs, ...).

Like person_detector.py, this filters the shared raw `Detection` list rather than
running a second inference pass. The class list is fully configurable
(`detection.object_classes` in elevator_config.yaml) so new classes can be added
without touching code, as long as the underlying model can produce them.

NOTE / LIMITATION: standard COCO-pretrained YOLO models only recognize
`backpack`, `suitcase`, and `handbag` out of the box. `stroller`, `wheelchair`,
and `box` are included in the default config as placeholders for a future
fine-tuned/custom model (see detection/detector.py - swap the BaseDetector
implementation and these class names will start matching real detections).
"""
from __future__ import annotations

from typing import List

from detection.detector import Detection

DEFAULT_OBJECT_CLASSES = ["backpack", "suitcase", "handbag", "stroller", "wheelchair", "box"]


class ObjectDetector:
    def __init__(self, object_classes: List[str] = None, min_confidence: float = 0.0):
        self.object_classes = set(object_classes or DEFAULT_OBJECT_CLASSES)
        self.min_confidence = min_confidence

    def filter(self, detections: List[Detection]) -> List[Detection]:
        return [
            d for d in detections
            if d.class_name in self.object_classes and d.confidence >= self.min_confidence
        ]
