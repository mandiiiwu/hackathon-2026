"""Where should the camera (turret) move to get a better view of the board?

Works on the UPRIGHT frame (after BoardReader's rotation), so directions are physical:
  pan  > 0 -> turn right,  pan  < 0 -> turn left
  tilt > 0 -> tilt up,     tilt < 0 -> tilt down
Values are the fraction of the frame the view should shift (0.5 = half a frame width/height).
To convert to degrees: pan * horizontal FOV, tilt * vertical FOV (FOV from calibration, T-010).
The amounts are estimates: move, re-check, repeat.

Two sources:
- 'grid'    : the full grid was found (maybe partly outside the frame). We know where the whole
              board is, so the hint centres it.
- 'partial' : no full grid, but pieces of tape are visible. Tape is dark strips on lighter wood,
              crossing at right angles. Wherever the visible tape runs off the edge of the frame,
              the rest of the board is that way.
Grayscale only (no color filtering).
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

CENTERED = 0.08       # |offset| below this counts as centred
MIN_SEG_CONTRAST = 30 # grey levels a tape segment must be darker than the wood beside it
MIN_TAPE_LENGTH = 5.2 # total tape segment length (summed over scales) / WORK; clutter < 4.5, real > 6
BORDER = 0.03         # tape ending within this fraction of an edge "runs off" that edge
WORK = 960


@dataclass
class Guidance:
    pan: float = 0.0
    tilt: float = 0.0
    hint: str = ""            # human-readable, e.g. "pan right, tilt up"
    source: str = "none"      # 'grid', 'partial', 'blur' or 'none'
    too_close: bool = False   # board is bigger than the frame: moving won't fit it all in

    def __str__(self):
        return f"{self.hint} (pan {self.pan:+.2f}, tilt {self.tilt:+.2f}, from {self.source})"


def _words(pan, tilt, too_close=False):
    parts = []
    if abs(pan) >= CENTERED:
        parts.append("pan right" if pan > 0 else "pan left")
    if abs(tilt) >= CENTERED:
        parts.append("tilt up" if tilt > 0 else "tilt down")
    if too_close:
        parts.append("board too big for the frame")
    return ", ".join(parts) if parts else "centered"


def from_grid(grid, shape) -> Guidance:
    """Centre the board, using the full grid (corners may lie outside the image)."""
    h, w = shape[:2]
    c = grid.outer_corners()
    cx, cy = c[:, 0].mean(), c[:, 1].mean()
    pan = (cx - w / 2) / w
    tilt = (h / 2 - cy) / h
    bw = c[:, 0].max() - c[:, 0].min()
    bh = c[:, 1].max() - c[:, 1].min()
    too_close = bool(bw > 0.97 * w or bh > 0.97 * h)
    return Guidance(float(pan), float(tilt), _words(pan, tilt, too_close), "grid", too_close)


# ---------- partial board ----------

def _tape_segments(gray):
    """Line segments that look like tape: long, roughly horizontal/vertical, darker than both sides."""
    segs = []
    for k in (9, 15, 25, 41):
        kern = cv2.getStructuringElement(cv2.MORPH_RECT, (k, k))
        bh = cv2.morphologyEx(gray, cv2.MORPH_BLACKHAT, kern)
        _, m = cv2.threshold(bh, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        found = cv2.HoughLinesP(m, 1, np.pi / 180, 50, minLineLength=int(0.06 * WORK), maxLineGap=8)
        if found is None:
            continue
        for x1, y1, x2, y2 in found[:, 0][:300]:
            ang = np.degrees(np.arctan2(y2 - y1, x2 - x1)) % 180
            if min(ang, 180 - ang) < 25:
                orient = "h"
            elif abs(ang - 90) < 25:
                orient = "v"
            else:
                continue
            p, q = np.array([x1, y1], float), np.array([x2, y2], float)
            if _contrast(gray, p, q, off=0.8 * k + 3) >= MIN_SEG_CONTRAST:
                segs.append((orient, p, q, k))
    return segs


def _contrast(gray, p, q, off):
    """How tape-like a segment is: median of (darker side - line), but only if the two sides
    look alike (wood on both sides). Returns 0 if they don't."""
    h, w = gray.shape
    d = q - p
    L = np.linalg.norm(d)
    if L < 1:
        return 0.0
    n = np.array([-d[1], d[0]]) / L * off
    rows = []
    for t in np.linspace(0.1, 0.9, 15):
        c = p + d * t
        pts = [c, c + n, c - n]
        if not all(0 <= x < w and 0 <= y < h for x, y in pts):
            continue
        rows.append([float(gray[int(y), int(x)]) for x, y in pts])
    if len(rows) < 5:
        return 0.0
    line, s1, s2 = np.median(np.array(rows), 0)
    contrast = min(s1, s2) - line
    if abs(s1 - s2) > 0.6 * max(contrast, 1):
        return 0.0
    return float(contrast)


def _crosses(a, b, tol=40):
    """Does a horizontal segment a cross a vertical segment b (both (orient, p, q))?
    tol: tape segments stop short of a crossing (the crossing is a wide dark patch), so allow a gap."""
    (_, p1, q1, _), (_, p2, q2, _) = a, b
    d1, d2 = q1 - p1, q2 - p2
    A = np.array([d1, -d2]).T
    if abs(np.linalg.det(A)) < 1e-6:
        return None
    t, u = np.linalg.solve(A, p2 - p1)
    L1, L2 = np.linalg.norm(d1), np.linalg.norm(d2)
    if -tol / L1 <= t <= 1 + tol / L1 and -tol / L2 <= u <= 1 + tol / L2:
        return p1 + t * d1
    return None


def _is_tape_cross(gray, c, a, b, min_diff=40):
    """A real tape crossing looks like '+': dark in the middle, light wood in (at least 3 of)
    the 4 diagonal corners. Cables over boxes, door frames etc. rarely look like that."""
    h, w = gray.shape
    o = 0.9 * max(a[3], b[3]) + 4                    # a bit more than a tape width
    da = (a[2] - a[1]) / (np.linalg.norm(a[2] - a[1]) + 1e-6)
    db = (b[2] - b[1]) / (np.linalg.norm(b[2] - b[1]) + 1e-6)

    def mean_at(pt, r=3):
        x, y = int(round(pt[0])), int(round(pt[1]))
        if not (r <= x < w - r and r <= y < h - r):
            return None
        return float(gray[y - r:y + r + 1, x - r:x + r + 1].mean())

    # the two tape lines should be close to perpendicular (some perspective allowed)
    if abs(float(np.dot(da, db))) > np.cos(np.radians(70)):
        return False
    centre = mean_at(c)
    if centre is None:
        return False
    quads = [mean_at(c + sa * o * da + sb * o * db) for sa in (1, -1) for sb in (1, -1)]
    quads = [q for q in quads if q is not None]
    if len(quads) < 3:
        return False
    good = [q for q in quads if q - centre >= min_diff]
    # at least 3 light corners, and those corners look alike (all wood)
    return len(good) >= 3 and (max(good) - min(good)) < 0.6 * (np.mean(good) - centre)


def find_partial_board(gray_upright):
    """Visible tape evidence of a (partly visible) board, in WORK-scaled coords, or None.
    Tape segments that cross each other are linked into groups; the group with the most tape
    is taken as the board (cables, box corners etc. form small separate groups)."""
    s = WORK / max(gray_upright.shape)
    g = cv2.resize(gray_upright, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    segs = _tape_segments(g)
    hs = [i for i, x in enumerate(segs) if x[0] == "h"]
    vs = [i for i, x in enumerate(segs) if x[0] == "v"]
    parent = list(range(len(segs)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    cross = []
    for i in hs:
        for j in vs:
            c = _crosses(segs[i], segs[j])
            if c is not None and _is_tape_cross(g, c, segs[i], segs[j]):
                parent[find(i)] = find(j)
                cross.append((i, c))
    if not cross:
        return None
    length = lambda i: float(np.linalg.norm(segs[i][2] - segs[i][1]))
    groups = {}
    for i, _ in cross:
        groups.setdefault(find(i), set())
    for i in range(len(segs)):
        r = find(i)
        if r in groups:
            groups[r].add(i)
    best = max(groups.values(), key=lambda idx: sum(length(i) for i in idx))
    crossings = np.array([c for i, c in cross if i in best])
    total = sum(length(i) for i in best)
    if total < MIN_TAPE_LENGTH * WORK:   # too little tape to trust (clutter stays well below)
        return None
    return dict(segments=[segs[i] for i in best], crossings=crossings, scale=s, shape=g.shape)


def from_partial(gray_upright) -> Guidance | None:
    part = find_partial_board(gray_upright)
    if part is None:
        return None
    h, w = part["shape"]
    pts = np.array([sg[1] for sg in part["segments"]] + [sg[2] for sg in part["segments"]])
    # which frame edges does the tape run off?
    left = (pts[:, 0] < BORDER * w).any()
    right = (pts[:, 0] > (1 - BORDER) * w).any()
    top = (pts[:, 1] < BORDER * h).any()
    bottom = (pts[:, 1] > (1 - BORDER) * h).any()
    cx, cy = pts[:, 0].mean(), pts[:, 1].mean()      # centre of what we can see
    pan = (cx - w / 2) / w
    tilt = (h / 2 - cy) / h
    # the unseen part of the board lies past the edges the tape runs off: push that way
    if right and not left:
        pan = max(pan, 0.0) + 0.2
    elif left and not right:
        pan = min(pan, 0.0) - 0.2
    if top and not bottom:
        tilt = max(tilt, 0.0) + 0.2
    elif bottom and not top:
        tilt = min(tilt, 0.0) - 0.2
    too_close = bool((left and right) or (top and bottom))
    return Guidance(float(pan), float(tilt), _words(pan, tilt, too_close), "partial", too_close)


def guide(frame_upright, grid=None) -> Guidance:
    """Best available hint for this frame."""
    if grid is not None:
        return from_grid(grid, frame_upright.shape)
    gray = frame_upright if frame_upright.ndim == 2 else cv2.cvtColor(frame_upright, cv2.COLOR_BGR2GRAY)
    g = from_partial(gray)
    return g if g is not None else Guidance(hint="board not found", source="none")
