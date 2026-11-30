"""Run the board reader on image or video files (for testing without a camera).

    python vision/run_on_file.py vision/samples/board_full_01.jpg
    python vision/run_on_file.py vision/samples/webcam_01.mov --every 30 --expect OXOOXOXOX
    python vision/run_on_file.py some.jpg --empty empty_board.jpg      # with empty-board reference
    python vision/run_on_file.py some.jpg --show                       # display the overlay
    python vision/run_on_file.py webcam_02.mov --rotate 180            # upside-down camera

--expect: the true board, row-major, '.' for empty. Prints accuracy.
"""
import argparse
import sys
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).parent))
from board_reader import BoardReader  # noqa: E402
from board_reader import orient       # noqa: E402
from live import draw_move, draw_state  # noqa: E402
from move_advisor import best_move     # noqa: E402

VIDEO_EXT = {".mov", ".mp4", ".avi", ".mkv", ".m4v"}


def frames(path, every):
    if Path(path).suffix.lower() in VIDEO_EXT:
        cap = cv2.VideoCapture(str(path))
        i = 0
        while True:
            ok, f = cap.read()
            if not ok:
                break
            if i % every == 0:
                yield f"{Path(path).name}#{i}", f
            i += 1
    else:
        yield Path(path).name, cv2.imread(str(path))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--every", type=int, default=30, help="video: read every Nth frame")
    ap.add_argument("--expect", help="true board, e.g. OXOOXOXOX")
    ap.add_argument("--empty", help="image of the empty board to use as reference")
    ap.add_argument("--rotate", type=int, default=0, help="rotate frames clockwise (prototype camera: 180)")
    ap.add_argument("--guide", action="store_true", help="also print where to move the camera")
    ap.add_argument("--me", choices=["X", "O"], help="also print our best move, playing as X or O")
    ap.add_argument("--show", action="store_true")
    a = ap.parse_args()

    reader = BoardReader(rotate=a.rotate)
    if a.empty:
        print("empty reference:", "ok" if reader.calibrate_empty(cv2.imread(a.empty)) else "GRID NOT FOUND")

    n_frames = n_found = n_right = n_cells = 0
    for name, img in (x for f in a.files for x in frames(f, a.every)):
        n_frames += 1
        st = reader.read(img)
        line = "".join(st.cells) if st.ok else st.reason
        if st.ok:
            n_found += 1
        if a.expect and st.ok:
            right = sum(p == t for p, t in zip(st.cells, a.expect))
            n_right += right; n_cells += 9
            line += "  OK" if right == 9 else f"  {right}/9"
        if st.ok and any(st.unsure):
            line += f"  unsure: {[i for i, u in enumerate(st.unsure) if u]}"
        if a.me and st.ok:
            line += f"  best for {a.me}: {best_move(st.cells, a.me)}"
        if a.guide and st.guidance is not None:
            line += f"  -> {st.guidance.hint}"
        print(f"{name:30s} {line}")
        if a.show:
            cv2.imshow("board", draw_move(draw_state(orient(img, a.rotate), st), st, a.me or "X"))
            if cv2.waitKey(0) & 0xFF == ord("q"):
                break
    print(f"\ngrid found in {n_found}/{n_frames} frames")
    if n_cells:
        print(f"cells correct: {n_right}/{n_cells} ({100 * n_right / n_cells:.1f}%)")


if __name__ == "__main__":
    main()
