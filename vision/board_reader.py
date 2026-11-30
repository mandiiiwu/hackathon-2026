"""High-level vision API: camera frame in, tic-tac-toe board out.

    from vision.board_reader import BoardReader
    reader = BoardReader()
    reader.calibrate_empty(frame_of_empty_board)   # once, at game start (recommended)
    state = reader.read(frame)
    state.cells    # ['.', 'X', 'O', ...] row-major, index 0 = top-left as seen by the camera
    state.unsure   # [bool]*9 -> re-capture / ask a human if any are True
    state.ok       # False if the grid wasn't found

Grayscale only, no color filtering (DECISIONS.md D-003).
"""
from __future__ import annotations

from collections import Counter, deque
from dataclasses import dataclass, field

import numpy as np

try:                                   # works both as `vision.board_reader` and from inside vision/
    from . import cells as C
    from .grid import Grid, detect_grid
except ImportError:
    import cells as C
    from grid import Grid, detect_grid


@dataclass
class BoardState:
    ok: bool
    cells: list = field(default_factory=lambda: [C.EMPTY] * 9)
    unsure: list = field(default_factory=lambda: [True] * 9)
    grid: Grid | None = None

    def __str__(self):
        if not self.ok:
            return "(no grid found)"
        rows = []
        for r in range(3):
            rows.append(" ".join(c + ("?" if u else " ")
                                 for c, u in zip(self.cells[3 * r:3 * r + 3], self.unsure[3 * r:3 * r + 3])))
        return "\n".join(rows)


class BoardReader:
    def __init__(self, smooth_frames: int = 1):
        """smooth_frames > 1: majority vote over the last N reads (for a live feed)."""
        self.grid: Grid | None = None
        self.reference = None
        self.history = deque(maxlen=smooth_frames)

    def find_grid(self, frame) -> Grid | None:
        g = detect_grid(frame)
        if g is not None:
            self.grid = g
        return self.grid            # camera is fixed, so fall back to the last good grid

    def calibrate_empty(self, frame) -> bool:
        """Capture the empty board. Makes empty-cell detection much more reliable."""
        g = self.find_grid(frame)
        if g is None:
            return False
        self.reference = C.empty_reference(frame, g)
        return True

    def read(self, frame) -> BoardState:
        g = self.find_grid(frame)
        if g is None:
            return BoardState(ok=False)
        cells, unsure, _ = C.read_board(frame, g, self.reference)
        self.history.append((cells, unsure))
        if len(self.history) > 1:
            voted, vunsure = [], []
            for i in range(9):
                votes = Counter(h[0][i] for h in self.history)
                lab, n = votes.most_common(1)[0]
                voted.append(lab)
                vunsure.append(n < len(self.history) * 0.7 or unsure[i])
            cells, unsure = voted, vunsure
        return BoardState(ok=True, cells=cells, unsure=unsure, grid=g)
