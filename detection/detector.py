"""
Base detector interface.

Everything downstream (tracking, footprint estimation, occupancy) depends only
on the `Detection` dataclass and `BaseDetector` interface defined here - never
on a specific model implementation. This means the underlying object-detection
model (YOLOv8 today) can be swapped for any other model in the future by
writing a new class that implements `BaseDetector.detect()`.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import List, Tuple

import numpy as np


@dataclass
class Detection:
    class_name: str
    bbox: Tuple[float, float, float, float]  # x1, y1, x2, y2 in pixel coords of the frame passed in
    confidence: float


class BaseDetector(ABC):
    """Abstract detector: takes a BGR frame, returns a list of Detections."""

    @abstractmethod
    def detect(self, frame: np.ndarray) -> List[Detection]:
        raise NotImplementedError


class YoloDetector(BaseDetector):
    """
    Concrete BaseDetector backed by an Ultralytics YOLO model.

    Only this class knows about the `ultralytics` package / model file. Replacing the
    detection model later (e.g. a fine-tuned model with stroller/wheelchair classes,
    or a totally different architecture) only requires writing a new BaseDetector
    subclass - person_detector.py / object_detector.py and everything downstream is
    unaffected as long as it keeps returning `Detection` objects.
    """

    def __init__(self, model_name: str = "yolov8n.pt", confidence_threshold: float = 0.35, device: str = "auto"):
        from ultralytics import YOLO  # imported lazily so the rest of the app works without torch installed

        self.confidence_threshold = confidence_threshold
        self.model = YOLO(model_name)

        if device == "auto":
            import torch
            device = "cuda" if torch.cuda.is_available() else "cpu"
        self.device = device
        self.model.to(device)
        self.class_names = self.model.names  # {id: name}

    def detect(self, frame: np.ndarray) -> List[Detection]:
        results = self.model.predict(
            source=frame,
            conf=self.confidence_threshold,
            device=self.device,
            verbose=False,
        )
        detections: List[Detection] = []
        if not results:
            return detections

        result = results[0]
        if result.boxes is None:
            return detections

        for box in result.boxes:
            cls_id = int(box.cls[0].item())
            class_name = self.class_names.get(cls_id, str(cls_id))
            conf = float(box.conf[0].item())
            x1, y1, x2, y2 = [float(v) for v in box.xyxy[0].tolist()]
            detections.append(Detection(class_name=class_name, bbox=(x1, y1, x2, y2), confidence=conf))
        return detections
