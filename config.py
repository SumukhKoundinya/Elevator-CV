"""
Central configuration loading for the elevator occupancy system.

Loads config/elevator_config.yaml (or a user supplied path) and merges it with
an optional calibration file produced by calibration/calibrate.py. All other
modules receive plain values from the resulting `AppConfig` object instead of
re-parsing YAML themselves.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import yaml

DEFAULT_CONFIG_PATH = os.path.join("config", "elevator_config.yaml")
DEFAULT_CALIBRATION_PATH = os.path.join("config", "calibration.json")


def _get(d: Dict[str, Any], *keys, default=None):
    cur = d
    for k in keys:
        if not isinstance(cur, dict) or k not in cur:
            return default
        cur = cur[k]
    return cur


@dataclass
class CameraConfig:
    source: str = "0"
    inference_width: int = 640
    frame_skip: int = 0
    capture_width: int = 1280
    capture_height: int = 720


@dataclass
class ElevatorConfig:
    floor_width: float = 1.5
    floor_depth: float = 1.8
    output_width: int = 600
    output_height: int = 800
    max_people: int = 10


@dataclass
class DetectionConfig:
    model_name: str = "yolov8n.pt"
    confidence_threshold: float = 0.35
    device: str = "auto"
    object_classes: List[str] = field(default_factory=list)


@dataclass
class FootprintConfig:
    person_radius_m: float = 0.25
    object_radius_scale: float = 0.6


@dataclass
class OccupancyConfig:
    low_threshold: float = 40
    medium_threshold: float = 65
    high_threshold: float = 85
    people_capacity_critical: float = 90


@dataclass
class TrackingConfig:
    max_disappeared: int = 15
    max_distance: float = 0.6
    smoothing_window: int = 10


@dataclass
class LoggingConfig:
    enabled: bool = True
    interval_seconds: float = 1.0
    csv_path: str = "logs/occupancy_log.csv"
    json_path: str = "logs/occupancy_log.json"
    save_raw_video: bool = False


@dataclass
class PerformanceConfig:
    display_fps_cap: int = 30


@dataclass
class EdgeConfig:
    site_id: str = "elevator-01"
    host: str = "0.0.0.0"
    port: int = 8000
    enable_video_stream: bool = True
    public_url: str = ""


@dataclass
class CloudConfig:
    enabled: bool = False
    url: str = "http://localhost:9000"
    api_key: str = "change-me"
    push_interval_seconds: float = 5.0


@dataclass
class AppConfig:
    camera: CameraConfig = field(default_factory=CameraConfig)
    elevator: ElevatorConfig = field(default_factory=ElevatorConfig)
    detection: DetectionConfig = field(default_factory=DetectionConfig)
    footprint: FootprintConfig = field(default_factory=FootprintConfig)
    occupancy: OccupancyConfig = field(default_factory=OccupancyConfig)
    tracking: TrackingConfig = field(default_factory=TrackingConfig)
    logging: LoggingConfig = field(default_factory=LoggingConfig)
    performance: PerformanceConfig = field(default_factory=PerformanceConfig)
    edge: EdgeConfig = field(default_factory=EdgeConfig)
    cloud: CloudConfig = field(default_factory=CloudConfig)

    # Populated from config/calibration.json if present. None means "uncalibrated":
    # the system still runs but must clearly label measurements as rough estimates.
    calibration: Optional[Dict[str, Any]] = None


def load_config(path: str = DEFAULT_CONFIG_PATH, calibration_path: str = DEFAULT_CALIBRATION_PATH) -> AppConfig:
    raw: Dict[str, Any] = {}
    if os.path.exists(path):
        with open(path, "r") as f:
            raw = yaml.safe_load(f) or {}

    cfg = AppConfig(
        camera=CameraConfig(**_merge(CameraConfig(), _get(raw, "camera", default={}))),
        elevator=ElevatorConfig(**_merge(ElevatorConfig(), _get(raw, "elevator", default={}))),
        detection=DetectionConfig(**_merge(DetectionConfig(), _get(raw, "detection", default={}))),
        footprint=FootprintConfig(**_merge(FootprintConfig(), _get(raw, "footprint", default={}))),
        occupancy=OccupancyConfig(**_merge(OccupancyConfig(), _get(raw, "occupancy", default={}))),
        tracking=TrackingConfig(**_merge(TrackingConfig(), _get(raw, "tracking", default={}))),
        logging=LoggingConfig(**_merge(LoggingConfig(), _get(raw, "logging", default={}))),
        performance=PerformanceConfig(**_merge(PerformanceConfig(), _get(raw, "performance", default={}))),
        edge=EdgeConfig(**_merge(EdgeConfig(), _get(raw, "edge", default={}))),
        cloud=CloudConfig(**_merge(CloudConfig(), _get(raw, "cloud", default={}))),
    )

    if os.path.exists(calibration_path):
        import json
        with open(calibration_path, "r") as f:
            cfg.calibration = json.load(f)

    return cfg


def _merge(defaults_obj, overrides: Dict[str, Any]) -> Dict[str, Any]:
    """Return a dict of defaults_obj's fields updated with any keys present in overrides."""
    result = {k: getattr(defaults_obj, k) for k in defaults_obj.__dataclass_fields__}
    if overrides:
        for k, v in overrides.items():
            if k in result:
                result[k] = v
    return result
