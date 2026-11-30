"""High-level vision API: camera frame in, tic-tac-toe board out.

    from vision.board_reader import BoardReader
    reader = BoardReader()
    reader.calibrate_empty(frame_of_empty_board)   # once, at game start (recommended)
    state = reader.read(frame)
    state.cells    # ['.', 'X', 'O', ...] row-major, index 0 = top-left as seen by the camera
    state.unsure   # [bool]*9 -> re-capture / ask a human if any are True
    state.ok       # False if the grid wasn't found
    state.guidance # where to turn the camera for a better view, e.g. "pan left, tilt up"

Grayscale only, no color filtering (DECISIONS.md D-003).
"""
from __future__ import annotations

from collections import Counter, deque
from dataclasses import dataclass, field

import cv2
import numpy as np

try:                                   # works both as `vision.board_reader` and from inside vision/
    from . import cells as C
    from . import guidance as GD
    from .grid import Grid, detect_grid
except ImportError:
    import cells as C
    import guidance as GD
    from grid import Grid, detect_grid


@dataclass
class BoardState:
    ok: bool
    reason: str = ""          # why ok is False: "no grid", "board not fully visible", "too blurry"
    cells: list = field(default_factory=lambda: [C.EMPTY] * 9)
    unsure: list = field(default_factory=lambda: [True] * 9)
    grid: Grid | None = None
    # Where to move the camera for a better view (always filled in by read()). See guidance.py.
    guidance: "GD.Guidance | None" = None

    def __str__(self):
        if not self.ok:
            return f"({self.reason})"
        rows = []
        for r in range(3):
            rows.append(" ".join(c + ("?" if u else " ")
                                 for c, u in zip(self.cells[3 * r:3 * r + 3], self.unsure[3 * r:3 * r + 3])))
        return "\n".join(rows)


_ROTATIONS = {0: None, 90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180,
              270: cv2.ROTATE_90_COUNTERCLOCKWISE}


def orient(frame, rotate: int = 0):
    """Rotate a raw camera frame so the board appears upright (rotate = 0/90/180/270, clockwise)."""
    code = _ROTATIONS[rotate % 360]
    return frame if code is None else cv2.rotate(frame, code)


MIN_SHARPNESS = 60    # below this the board is too blurry to read at all
SOFT_SHARPNESS = 100  # below this, read it but mark every cell unsure (see vision/README.md)


def sharpness(frame, grid: Grid) -> float:
    """Sharpness of the flattened board in its blurriest direction. A turret that's still
    turning smears the image sideways, which kills vertical edges but not horizontal ones,
    so take the weaker of the two directions."""
    w = cv2.GaussianBlur(C.warp_gray(frame, grid), (3, 3), 0).astype(np.float32)
    sx = cv2.Sobel(w, cv2.CV_32F, 2, 0, ksize=3).var()
    sy = cv2.Sobel(w, cv2.CV_32F, 0, 2, ksize=3).var()
    return float(min(sx, sy))


def fully_visible(grid: Grid, shape, margin: float = 0.01) -> bool:
    """True if all 4 board corners are inside the image (a cut-off board can't be read)."""
    h, w = shape[:2]
    c = grid.outer_corners()
    mx, my = margin * w, margin * h
    return bool(((c[:, 0] >= mx) & (c[:, 0] <= w - mx) & (c[:, 1] >= my) & (c[:, 1] <= h - my)).all())


class BoardReader:
    def __init__(self, smooth_frames: int = 1, rotate: int = 0):
        """smooth_frames > 1: majority vote over the last N reads (for a live feed).
        rotate: how far to rotate raw camera frames (clockwise) so the board is upright.
        The prototype camera is mounted upside down -> rotate=180."""
        self.rotate = rotate
        self.grid: Grid | None = None
        self.reference = None
        self.history = deque(maxlen=smooth_frames)

    def find_grid(self, frame, oriented: bool = False) -> Grid | None:
        if not oriented:
            frame = orient(frame, self.rotate)
        # No fallback to an old grid: the camera rides on the turret, so an old grid is wrong
        self.grid = detect_grid(frame)
        return self.grid

    def calibrate_empty(self, frame) -> bool:
        """Capture the empty board. Makes empty-cell detection much more reliable."""
        frame = orient(frame, self.rotate)
        g = self.find_grid(frame, oriented=True)
        if g is None:
            return False
        self.reference = C.empty_reference(frame, g)
        return True

    def read(self, frame) -> BoardState:
        """Read the board. Note: state.grid refers to the ROTATED (upright) frame."""
        frame = orient(frame, self.rotate)
        g = self.find_grid(frame, oriented=True)
        if g is None:
            return BoardState(ok=False, reason="no grid", guidance=GD.guide(frame, None))
        if not fully_visible(g, frame.shape):
            return BoardState(ok=False, reason="board not fully visible", grid=g, guidance=GD.from_grid(g, frame.shape))
        sharp = sharpness(frame, g)
        if sharp < MIN_SHARPNESS:
            return BoardState(ok=False, reason="too blurry", grid=g,
                              guidance=GD.Guidance(hint="hold still", source="blur"))
        cells, unsure, _ = C.read_board(frame, g, self.reference)
        if sharp < SOFT_SHARPNESS:
            unsure = [True] * 9
        self.history.append((cells, unsure))
        if len(self.history) > 1:
            voted, vunsure = [], []
            for i in range(9):
                votes = Counter(h[0][i] for h in self.history)
                lab, n = votes.most_common(1)[0]
                voted.append(lab)
                vunsure.append(n < len(self.history) * 0.7 or unsure[i])
            cells, unsure = voted, vunsure
        return BoardState(ok=True, cells=cells, unsure=unsure, grid=g, guidance=GD.from_grid(g, frame.shape))

    def read_stable(self, frames, min_agree: float = 0.8) -> BoardState:
        """Read several consecutive frames (e.g. 5 frames over ~0.5 s with the turret still)
        and combine them. A cell is trusted only if at least min_agree of the readable frames
        agree on it; otherwise it's marked unsure. Motion ghosting/blur shows up as frames
        that disagree, so this catches what a single-frame check can't."""
        states = [self.read(f) for f in frames]
        good = [s for s in states if s.ok]
        if len(good) < max(2, len(states) // 2):
            reasons = Counter(s.reason for s in states if not s.ok)
            return BoardState(ok=False, reason=reasons.most_common(1)[0][0] if reasons else "no grid",
                              guidance=states[-1].guidance)
        cells, unsure = [], []
        for i in range(9):
            votes = Counter(s.cells[i] for s in good)
            lab, n = votes.most_common(1)[0]
            sure_votes = sum(1 for s in good if s.cells[i] == lab and not s.unsure[i])
            cells.append(lab)
            unsure.append(n < min_agree * len(good) or sure_votes < len(good) / 2)
        return BoardState(ok=True, cells=cells, unsure=unsure, grid=good[-1].grid, guidance=good[-1].guidance)
