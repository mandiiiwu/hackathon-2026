"""Live webcam demo of the board reader.

    python vision/live.py                  # camera 0
    python vision/live.py 1                # another camera
    python vision/live.py 0 --rotate 180   # prototype camera is mounted upside down

Keys:
    p      switch which side WE are (X <-> O). The green dot is our best next move.
    e      capture the EMPTY board as reference (optional)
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
from board_reader import BoardReader, BoardState, orient  # noqa: E402
from grid import detect_grid, draw_grid           # noqa: E402
from move_advisor import best_move                # noqa: E402

READ_EVERY_S = 1.0


def draw_guidance(out, gd):
    """Arrow from the image centre toward where the camera should turn, plus the hint text."""
    if gd is None:
        return out
    h, w = out.shape[:2]
    c = (w // 2, h // 2)
    if gd.source in ("grid", "partial") and gd.hint != "centered":
        end = (int(c[0] + gd.pan * w), int(c[1] - gd.tilt * h))
        cv2.arrowedLine(out, c, end, (0, 200, 255), max(3, w // 300), tipLength=0.15)
    cv2.putText(out, gd.hint, (20, h - 30), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 0), 6)
    cv2.putText(out, gd.hint, (20, h - 30), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 200, 255), 2)
    return out


def draw_move(out, st: BoardState, me: str):
    """Green dot on our best next move (hollow if any cell reading is unsure), plus a status line."""
    w = out.shape[1]
    if st.ok:
        adv = best_move(st.cells, me)
        if adv.cell is not None:
            p = tuple(int(v) for v in st.grid.cell_center(adv.cell))
            r = max(12, int(st.grid.board_width_px() / 18))
            solid = not any(st.unsure)
            cv2.circle(out, p, r + 3, (0, 0, 0), -1 if solid else 6)
            cv2.circle(out, p, r, (0, 255, 0), -1 if solid else 4)
        text = f"we are {me}: {adv}" + ("  (some cells unsure)" if any(st.unsure) and adv.cell is not None else "")
    else:
        text = f"we are {me}"
    cv2.putText(out, text, (20, 95), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 0), 6)
    cv2.putText(out, text, (20, 95), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 255, 0), 2)
    return out


def draw_state(img, st: BoardState):
    if not st.ok:
        out = draw_grid(img, st.grid) if st.grid is not None else img.copy()
        cv2.putText(out, st.reason or "no grid", (20, 50), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 0, 255), 3)
        return draw_guidance(out, st.guidance)
    out = draw_grid(img, st.grid)
    draw_guidance(out, st.guidance)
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
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("camera", nargs="?", type=int, default=0)
    ap.add_argument("--rotate", type=int, default=0, help="rotate frames clockwise; prototype camera: 180")
    ap.add_argument("--me", choices=["X", "O"], default="X", help="which side we play (switch live with p)")
    a = ap.parse_args()
    me = a.me
    cam = a.camera
    cap = cv2.VideoCapture(cam)
    if not cap.isOpened():
        sys.exit(f"Could not open camera {cam}. Allow camera access for your terminal in "
                 "System Settings > Privacy & Security > Camera, or try another index.")
    reader = BoardReader(smooth_frames=3, rotate=a.rotate)
    st, last_read = BoardState(ok=False), 0.0
    samples = Path(__file__).parent / "samples"
    print(__doc__)

    while True:
        ok, raw = cap.read()
        if not ok:
            break
        frame = orient(raw, a.rotate)        # upright view, used for display
        now = time.time()
        if now - last_read > READ_EVERY_S:
            st, last_read = reader.read(raw), now
        else:
            g = detect_grid(frame)          # keep the overlay tracking every frame
            if g is not None and st.ok:
                st.grid = g
        cv2.imshow("tic-tac-toe vision", draw_move(draw_state(frame, st), st, me))

        key = cv2.waitKey(1) & 0xFF
        if key in (ord("q"), 27):
            break
        if key == ord("p"):
            me = "O" if me == "X" else "X"
            print("we are now", me)
        if key == ord("e"):
            print("empty reference captured" if reader.calibrate_empty(raw) else "grid not found, try again")
            reader.history.clear()
        if key == ord(" "):
            st, last_read = reader.read(raw), now
            print(st, "\n", st.guidance, "\n", f"we are {me}:", best_move(st.cells, me) if st.ok else "-", "\n")
        if key == ord("s"):
            samples.mkdir(exist_ok=True)
            p = samples / f"cam{cam}_{time.strftime('%Y%m%d_%H%M%S')}.jpg"
            cv2.imwrite(str(p), raw)
            print("saved", p)

    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
