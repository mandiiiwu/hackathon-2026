"""Live webcam demo of the board reader.

    python vision/live.py          # camera 0
    python vision/live.py 1        # another camera

Keys:
    e      capture the EMPTY board as reference (do this first, with no pieces hung)
    space  read the board now and print it
    s      save the current frame to vision/samples/
    q/Esc  quit

The grid overlay updates every frame; the X/O readout updates about once a second
(reading all 9 cells takes ~0.4 s).
"""
import sys
import time
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).parent))
from board_reader import BoardReader, BoardState  # noqa: E402
from grid import detect_grid, draw_grid           # noqa: E402

READ_EVERY_S = 1.0


def draw_state(img, st: BoardState):
    if not st.ok:
        out = img.copy()
        cv2.putText(out, "no grid", (20, 50), cv2.FONT_HERSHEY_SIMPLEX, 1.5, (0, 0, 255), 3)
        return out
    out = draw_grid(img, st.grid)
    size = max(1.0, img.shape[1] / 900)
    for i, (lab, uns) in enumerate(zip(st.cells, st.unsure)):
        x0, y0, x1, y1 = st.grid.cell_rect(i)
        p = st.grid.to_image(__import__("numpy").array([[(x0 + x1) / 2, (y0 + y1) / 2]]))[0].astype(int)
        txt = (lab if lab != "." else "-") + ("?" if uns else "")
        color = (0, 255, 255) if uns else (255, 255, 255)
        cv2.putText(out, txt, (p[0] - int(15 * size), p[1] + int(15 * size)),
                    cv2.FONT_HERSHEY_SIMPLEX, 1.4 * size, (0, 0, 0), int(6 * size))
        cv2.putText(out, txt, (p[0] - int(15 * size), p[1] + int(15 * size)),
                    cv2.FONT_HERSHEY_SIMPLEX, 1.4 * size, color, int(2 * size))
    return out


def main():
    cam = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    cap = cv2.VideoCapture(cam)
    if not cap.isOpened():
        sys.exit(f"Could not open camera {cam}. Allow camera access for your terminal in "
                 "System Settings > Privacy & Security > Camera, or try another index.")
    reader = BoardReader(smooth_frames=3)
    st, last_read = BoardState(ok=False), 0.0
    samples = Path(__file__).parent / "samples"
    print(__doc__)

    while True:
        ok, frame = cap.read()
        if not ok:
            break
        now = time.time()
        if now - last_read > READ_EVERY_S:
            st, last_read = reader.read(frame), now
        else:
            g = detect_grid(frame)          # keep the overlay tracking every frame
            if g is not None and st.ok:
                st.grid = g
        cv2.imshow("tic-tac-toe vision", draw_state(frame, st))

        key = cv2.waitKey(1) & 0xFF
        if key in (ord("q"), 27):
            break
        if key == ord("e"):
            print("empty reference captured" if reader.calibrate_empty(frame) else "grid not found, try again")
            reader.history.clear()
        if key == ord(" "):
            st, last_read = reader.read(frame), now
            print(st, "\n")
        if key == ord("s"):
            samples.mkdir(exist_ok=True)
            p = samples / f"cam{cam}_{time.strftime('%Y%m%d_%H%M%S')}.jpg"
            cv2.imwrite(str(p), frame)
            print("saved", p)

    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
