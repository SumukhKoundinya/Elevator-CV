"""
Interactive calibration tool.

Usage:
    python calibration/calibrate.py --source 0
    python calibration/calibrate.py --source elevator_video.mp4

Workflow:
    1. Opens the camera/video and shows a single frame.
    2. Click the four floor corners in order: top-left, top-right, bottom-right, bottom-left.
    3. Press 'r' to reset points, 'p' to preview the bird's-eye warp.
    4. Enter the physical floor width/depth (meters) in the terminal.
    5. Press 's' to save to config/calibration.json.
"""
from __future__ import annotations

import argparse
import os
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from geometry.calibration import CalibrationData, save_calibration, DEFAULT_CALIBRATION_PATH  # noqa: E402
from geometry.floor_plane import FloorPlane  # noqa: E402

WINDOW_NAME = "Elevator Calibration - click 4 floor corners (TL, TR, BR, BL)"


def _open_capture(source: str) -> cv2.VideoCapture:
    src = int(source) if source.isdigit() else source
    cap = cv2.VideoCapture(src)
    if not cap.isOpened():
        raise RuntimeError(f"Could not open video source: {source}")
    return cap


def _mouse_callback(event, x, y, flags, param):
    points = param["points"]
    if event == cv2.EVENT_LBUTTONDOWN and len(points) < 4:
        points.append((float(x), float(y)))


def _draw_points(frame: np.ndarray, points: list) -> np.ndarray:
    display = frame.copy()
    labels = ["TL", "TR", "BR", "BL"]
    for i, p in enumerate(points):
        pt = (int(p[0]), int(p[1]))
        cv2.circle(display, pt, 6, (0, 255, 0), -1)
        cv2.putText(display, labels[i], (pt[0] + 8, pt[1] - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
    if len(points) > 1:
        cv2.polylines(display, [np.array(points, dtype=np.int32)], isClosed=len(points) == 4, color=(0, 255, 255), thickness=2)
    return display


def main():
    parser = argparse.ArgumentParser(description="Elevator floor calibration tool")
    parser.add_argument("--source", default="0", help="Camera index, video file path, or RTSP URL")
    parser.add_argument("--output", default=DEFAULT_CALIBRATION_PATH, help="Where to save calibration.json")
    args = parser.parse_args()

    cap = _open_capture(args.source)
    ok, frame = cap.read()
    if not ok:
        raise RuntimeError("Could not read a frame from the source")
    frame_h, frame_w = frame.shape[:2]

    points: list = []
    cv2.namedWindow(WINDOW_NAME)
    cv2.setMouseCallback(WINDOW_NAME, _mouse_callback, {"points": points})

    print("Click the 4 floor corners in order: top-left, top-right, bottom-right, bottom-left.")
    print("Keys: [r] reset  [p] preview bird's-eye warp  [s] save  [q] quit")

    calibration: CalibrationData = None

    while True:
        # keep grabbing frames so the operator sees a live feed while clicking
        ok, live_frame = cap.read()
        if ok:
            frame = live_frame
        display = _draw_points(frame, points)
        cv2.imshow(WINDOW_NAME, display)

        key = cv2.waitKey(30) & 0xFF
        if key == ord("q"):
            break
        elif key == ord("r"):
            points.clear()
        elif key == ord("p") and len(points) == 4:
            width_str = input("Floor width in meters (short side, e.g. 1.5): ").strip()
            depth_str = input("Floor depth in meters (e.g. 1.8): ").strip()
            floor_width = float(width_str) if width_str else 1.5
            floor_depth = float(depth_str) if depth_str else 1.8
            calibration = CalibrationData(
                corners=list(points),
                floor_width=floor_width,
                floor_depth=floor_depth,
                output_width=600,
                output_height=800,
                source_frame_width=frame_w,
                source_frame_height=frame_h,
            )
            floor_plane = FloorPlane(calibration, frame.shape)
            birdseye = floor_plane.warp_image(frame)
            cv2.imshow("Bird's-eye preview", birdseye)
        elif key == ord("s"):
            if calibration is None:
                print("Preview (press 'p') before saving so dimensions are captured.")
                continue
            save_calibration(calibration, args.output)
            print(f"Saved calibration to {args.output}")

    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
