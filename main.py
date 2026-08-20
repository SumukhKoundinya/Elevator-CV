"""
Elevator occupancy system - local desktop entry point.

    python main.py --source 0
    python main.py --source elevator_video.mp4
    python main.py --source rtsp://user:pass@host/stream

This is a thin wrapper around engine.OccupancyEngine, which holds the actual
detect -> track -> occupancy -> classify -> visualize -> log pipeline shared
with the edge web service (edge_service/app.py).
"""
from __future__ import annotations

import argparse

import cv2

from config import load_config, DEFAULT_CONFIG_PATH
from geometry.calibration import load_calibration, DEFAULT_CALIBRATION_PATH
from engine import OccupancyEngine


def main():
    parser = argparse.ArgumentParser(description="Elevator computer-vision occupancy system")
    parser.add_argument("--source", default=None, help="Camera index, video file path, or RTSP URL (overrides config)")
    parser.add_argument("--config", default=DEFAULT_CONFIG_PATH, help="Path to elevator_config.yaml")
    parser.add_argument("--calibration", default=DEFAULT_CALIBRATION_PATH, help="Path to calibration.json")
    parser.add_argument("--no-display", action="store_true", help="Run headless (no OpenCV windows)")
    args = parser.parse_args()

    cfg = load_config(args.config, args.calibration)
    source = args.source if args.source is not None else cfg.camera.source

    calibration = load_calibration(args.calibration)
    if calibration is None:
        print("[WARN] No calibration found. Run calibration/calibrate.py first for physically meaningful "
              "measurements. Continuing with an UNCALIBRATED full-frame estimate.")

    engine = OccupancyEngine(cfg, calibration, source)
    wait_ms = max(1, int(1000 / max(1, cfg.performance.display_fps_cap)))

    try:
        while True:
            result = engine.step()
            if not result.ok:
                print("End of stream / cannot read frame.")
                break

            if not args.no_display:
                cv2.imshow("Elevator Occupancy", result.composite_frame)
                if cv2.waitKey(wait_ms) & 0xFF == ord("q"):
                    break
    finally:
        engine.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()

