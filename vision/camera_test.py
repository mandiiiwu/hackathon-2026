"""Quick camera test: shows the live OpenCV video feed.

Usage:
    python vision/camera_test.py            # default camera (index 0)
    python vision/camera_test.py 1          # try another camera, e.g. a USB webcam

Keys:
    q / Esc  quit
    s        save the current frame to vision/samples/
"""
import sys
import time
from pathlib import Path

import cv2

cam_index = int(sys.argv[1]) if len(sys.argv) > 1 else 0
samples_dir = Path(__file__).parent / "samples"

cap = cv2.VideoCapture(cam_index)
if not cap.isOpened():
    sys.exit(f"Could not open camera {cam_index}. Try another index, "
             "or allow camera access for your terminal in macOS System Settings.")

print(f"Camera {cam_index}: "
      f"{int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))}x{int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))}. "
      "Press q to quit, s to save a frame.")

while True:
    ok, frame = cap.read()
    if not ok:
        print("Failed to read a frame.")
        break

    cv2.imshow(f"camera {cam_index}", frame)

    key = cv2.waitKey(1) & 0xFF
    if key in (ord("q"), 27):
        break
    if key == ord("s"):
        samples_dir.mkdir(exist_ok=True)
        path = samples_dir / f"cam{cam_index}_{time.strftime('%Y%m%d_%H%M%S')}.jpg"
        cv2.imwrite(str(path), frame)
        print(f"Saved {path}")

cap.release()
cv2.destroyAllWindows()
