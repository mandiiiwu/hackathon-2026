"""Find the tic-tac-toe grid in a camera frame.

Grayscale only (no color filtering, see DECISIONS.md D-003).

How it works:
1. Downscale, convert to grayscale.
2. Black-hat morphology highlights thin dark structures on a lighter background:
   the tape lines on the wood (and, less strongly, the pieces).
3. Otsu threshold -> binary mask -> connected components. The 4 tape strips cross,
   so the whole grid is one component shaped like '#'.
4. For each large component, run a Hough transform and look for 2 near-vertical and
   2 near-horizontal lines with '#'-like spacing. Score it.
5. Repeat at a few kernel sizes (the board can be near or far) and keep the best.
6. The 4 inner intersections give a homography to a flat, straight-on board where
   each cell is one unit square. Outer cells are assumed to be as wide as the middle.
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

WORK_SIZE = 960            # longest image side used for detection (fast pass)
FINE_SIZE = 1920           # second pass for small/far boards if the fast pass finds nothing
BLACKHAT_SIZES = (9, 15, 25, 41, 67)
ANGLE_TOL = np.deg2rad(25)  # how far from vertical/horizontal a grid line may be
MIN_OUTER = 0.55            # outer rows/cols must be at least this many cells wide
MIN_TAPE_CONTRAST = 12      # grey levels: tape must be darker than the wood beside it
MIN_CELL = 0.025            # smallest cell we accept, as a fraction of the image's long side


@dataclass
class Grid:
    # Inner intersections in ORIGINAL image pixels, keyed (col_line, row_line), each 0 or 1:
    # (0,0)=top-left, (1,0)=top-right, (0,1)=bottom-left, (1,1)=bottom-right
    inner: dict
    H: np.ndarray            # 3x3 homography: original image -> board units (cell = 1x1, board 0..3)
    score: float
    # Board edges in board units (left, top, right, bottom). Inner lines are always at 1 and 2,
    # but the outer rows/columns of the real board aren't the same size as the middle ones.
    bounds: tuple = (0.0, 0.0, 3.0, 3.0)

    def cell_rect(self, i: int):
        """Cell i (0..8, row-major, 0 = top-left) as (x0, y0, x1, y1) in board units."""
        l, t, r, b = self.bounds
        xs, ys = (l, 1.0, 2.0, r), (t, 1.0, 2.0, b)
        row, col = divmod(i, 3)
        return xs[col], ys[row], xs[col + 1], ys[row + 1]

    def to_image(self, pts_board: np.ndarray) -> np.ndarray:
        """Map Nx2 board-unit points (0..3) to image pixels."""
        Hinv = np.linalg.inv(self.H)
        p = cv2.perspectiveTransform(pts_board.reshape(-1, 1, 2).astype(np.float64), Hinv)
        return p.reshape(-1, 2)

    def warp(self, img: np.ndarray, cell_px: int = 100, pad: float = 0.0) -> np.ndarray:
        """Return a straight-on board image, cell_px pixels per cell.
        pad adds that many cells of border on every side (board unit -pad .. 3+pad),
        useful because pieces in the outer cells can spill past the assumed cell edge."""
        S = np.array([[cell_px, 0, pad * cell_px], [0, cell_px, pad * cell_px], [0, 0, 1.0]])
        size = int(round((3 + 2 * pad) * cell_px))
        return cv2.warpPerspective(img, S @ self.H, (size, size))

    def cell_center(self, i: int) -> np.ndarray:
        """Image pixel (x, y) at the centre of cell i. For aiming: the target to steer toward."""
        x0, y0, x1, y1 = self.cell_rect(i)
        return self.to_image(np.array([[(x0 + x1) / 2, (y0 + y1) / 2]], float))[0]

    def board_width_px(self) -> float:
        """Apparent width of the board in pixels (mean of top and bottom edges).
        With the board's real width and the camera's focal length (calibration, T-010):
        distance ~= focal_px * real_width / board_width_px."""
        c = self.outer_corners()
        return float((np.linalg.norm(c[1] - c[0]) + np.linalg.norm(c[2] - c[3])) / 2)

    def outer_corners(self) -> np.ndarray:
        l, t, r, b = self.bounds
        return self.to_image(np.array([[l, t], [r, t], [r, b], [l, b]], float))


def _intersect(l1, l2):
    (r1, t1), (r2, t2) = l1, l2
    A = np.array([[np.cos(t1), np.sin(t1)], [np.cos(t2), np.sin(t2)]])
    if abs(np.linalg.det(A)) < 1e-6:
        return None
    return np.linalg.solve(A, np.array([r1, r2]))


def _cluster(lines, tol):
    """lines: list of (rho, theta, votes). Non-maximum suppression on rho: keep the strongest
    line, drop anything within tol of a kept line. Returns kept lines, strongest first."""
    kept = []
    for l in sorted(lines, key=lambda l: -l[2]):
        if all(abs(l[0] - k[0]) >= tol for k in kept):
            kept.append(l)
    return kept


def _refine(line, ys, xs, band):
    """Re-fit a (rho, theta, votes) line to the centre of the tape strip it lies on."""
    rho, theta, votes = line
    c, s = np.cos(theta), np.sin(theta)
    d = xs * c + ys * s - rho
    sel = np.abs(d) < band
    if sel.sum() < 20:
        return line
    along = (-xs * s + ys * c)[sel]
    d = d[sel]
    # mean offset of the strip in short slices along the line -> centre points (fitLine is robust)
    bins = np.round(along / 3).astype(int)
    bins -= bins.min()
    cnt = np.bincount(bins)
    keep = cnt >= 2
    if keep.sum() < 10:
        return line
    a = (np.nonzero(keep)[0] + np.round(along.min() / 3)) * 3
    off = np.bincount(bins, weights=d)[keep] / cnt[keep]
    pts = np.stack([a * -s + (rho + off) * c, a * c + (rho + off) * s], 1).astype(np.float32)
    vx, vy, x0, y0 = cv2.fitLine(pts, cv2.DIST_HUBER, 0, 0.01, 0.01).ravel()
    t2 = np.arctan2(vx, -vy)                      # normal of the fitted direction
    if abs(((t2 - theta + np.pi / 2) % np.pi) - np.pi / 2) > np.radians(10):
        return line                               # fit went somewhere odd; keep Hough line
    if abs(t2 - theta) > np.pi / 2:
        t2 += np.pi if t2 < theta else -np.pi
    r2 = x0 * np.cos(t2) + y0 * np.sin(t2)
    # must still describe the same strip: compare where both lines cross the strip's middle
    mid = np.median(along)
    p_old = np.array([mid * -s + rho * c, mid * c + rho * s])
    if abs(p_old[0] * np.cos(t2) + p_old[1] * np.sin(t2) - r2) > band:
        return line
    return (r2, t2, votes)


def _grid_from_component(mask: np.ndarray, min_cell: float):
    """Find 2 vertical + 2 horizontal tape lines forming a '#' in a component mask.
    Returns (score, vlines, hlines) or None."""
    h, w = mask.shape
    side = min(w, h)
    found = cv2.HoughLinesWithAccumulator(mask, 1, np.pi / 180, int(side * 0.3))
    if found is None:
        return None
    vert, horz = [], []
    for rho, theta, votes in found[:, 0]:
        if theta > np.pi / 2 + np.pi / 4:      # normalise near-vertical lines with theta ~ pi
            rho, theta = -rho, theta - np.pi
        if abs(theta) < ANGLE_TOL:
            vert.append((rho, theta, votes))
        elif abs(theta - np.pi / 2) < ANGLE_TOL:
            horz.append((rho, theta, votes))
    tol = side * 0.1
    vc, hc = _cluster(vert, tol)[:5], _cluster(horz, tol)[:5]
    if len(vc) < 2 or len(hc) < 2:
        return None
    m = cv2.dilate(mask, np.ones((5, 5), np.uint8))

    def seg_support(p, q):
        t = np.linspace(0.05, 0.95, 25)[:, None]
        seg = (p * (1 - t) + q * t).round().astype(int)
        ok = (seg[:, 0] >= 0) & (seg[:, 0] < w) & (seg[:, 1] >= 0) & (seg[:, 1] < h)
        return m[seg[ok, 1], seg[ok, 0]].astype(bool).sum() / len(seg)

    cache = {}
    mys, mxs = np.nonzero(mask)
    mys, mxs = mys.astype(np.float32), mxs.astype(np.float32)

    def refine(line, band):
        key = (float(line[0]), float(line[1]), int(band / 3))
        if key not in cache:
            cache[key] = _refine(line, mys, mxs, band)
        return cache[key]

    best = None
    for i1 in range(len(vc)):
        for i2 in range(i1 + 1, len(vc)):
            for j1 in range(len(hc)):
                for j2 in range(j1 + 1, len(hc)):
                    v = sorted([vc[i1], vc[i2]], key=lambda l: l[0])
                    hl = sorted([hc[j1], hc[j2]], key=lambda l: l[0])
                    dv, dh = v[1][0] - v[0][0], hl[1][0] - hl[0][0]
                    if min(dv, dh) < min_cell or not (0.7 < dv / dh < 1.45):
                        continue
                    # Hough peaks on a thick strip can sit off-centre or skewed: re-fit each
                    # line to the middle of its tape strip
                    band = 0.15 * (dv + dh) / 2
                    v = [refine(l, band) for l in v]
                    hl = [refine(l, band) for l in hl]
                    pts = {(i, j): _intersect(v[i][:2], hl[j][:2]) for i in (0, 1) for j in (0, 1)}
                    if any(p is None for p in pts.values()):
                        continue
                    # the refined inner square must still look like one cell
                    sides = [np.linalg.norm(pts[a] - pts[b]) for a, b in
                             (((0, 0), (0, 1)), ((1, 0), (1, 1)), ((0, 0), (1, 0)), ((0, 1), (1, 1)))]
                    if min(sides) < 0.7 * min(dv, dh) or max(sides) > 1.4 * max(dv, dh):
                        continue
                    # inner stretches: tape between the two crossing lines
                    inner = [seg_support(pts[a], pts[b]) for a, b in
                             (((0, 0), (0, 1)), ((1, 0), (1, 1)), ((0, 0), (1, 0)), ((0, 1), (1, 1)))]
                    if min(inner) < 0.7:
                        continue
                    # outer stretches: the tape keeps going ~half a cell past every intersection
                    outer = []
                    for i in (0, 1):
                        for j in (0, 1):
                            p = pts[(i, j)]
                            outer.append(seg_support(p, p + (p - pts[(i, 1 - j)]) * 0.5))
                            outer.append(seg_support(p, p + (p - pts[(1 - i, j)]) * 0.5))
                    if np.mean(outer) < 0.6 or min(outer) < 0.25:
                        continue
                    # long, well-supported lines. Each tape line should be ~3 cells long, so
                    # normalise by that to compare near and far boards fairly.
                    length = min(min(l[2] for l in v) / (3 * dh), min(l[2] for l in hl) / (3 * dv))
                    score = min(length, 1.0) * min(min(inner), float(np.mean(outer)))
                    if best is None or score > best[0]:
                        best = (score, v, hl)
    return best


def detect_grid(img: np.ndarray) -> Grid | None:
    """Find the grid in a BGR (or grayscale) frame. Returns None if no grid is found.
    Tries a fast downscaled pass first, then full resolution (for far-away boards)."""
    gray = img if img.ndim == 2 else cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    g = _detect_at(gray, WORK_SIZE)
    if g is None and max(gray.shape) > WORK_SIZE * 1.3:
        g = _detect_at(gray, min(max(gray.shape), FINE_SIZE), BLACKHAT_SIZES[:3])
    return g


def _tape_contrast(gray, v, hl, x0, y0) -> float:
    """Median brightness difference between the wood on either side of each inner tape
    segment and the tape itself. Real tape on wood: clearly positive on both sides.
    Clutter that happens to form a '#' usually isn't."""
    pts = {(i, j): _intersect(v[i][:2], hl[j][:2]) + [x0, y0] for i in (0, 1) for j in (0, 1)}
    h, w = gray.shape
    diffs = []
    for a, b in (((0, 0), (0, 1)), ((1, 0), (1, 1)), ((0, 0), (1, 0)), ((0, 1), (1, 1))):
        p, q = pts[a], pts[b]
        d = q - p
        L = np.linalg.norm(d)
        n = np.array([-d[1], d[0]]) / L * 0.3 * L          # 0.3 cell sideways, into the cells
        for t in np.linspace(0.15, 0.85, 15):
            c = p + d * t
            vals = []
            for o in (np.zeros(2), n, -n):
                xx, yy = int(round(c[0] + o[0])), int(round(c[1] + o[1]))
                if not (0 <= xx < w and 0 <= yy < h):
                    break
                vals.append(float(gray[yy, xx]))
            if len(vals) == 3:
                diffs.append(min(vals[1], vals[2]) - vals[0])
    return float(np.median(diffs)) if diffs else 0.0


def _detect_at(gray: np.ndarray, work: int, sizes=BLACKHAT_SIZES) -> Grid | None:
    s = min(1.0, work / max(gray.shape))
    small = cv2.resize(gray, None, fx=s, fy=s, interpolation=cv2.INTER_AREA) if s < 1 else gray
    min_cell = MIN_CELL * WORK_SIZE * s * max(gray.shape) / WORK_SIZE   # same physical limit at any work size
    min_side = 2.5 * min_cell

    cands = []
    for k in sizes:
        kern = cv2.getStructuringElement(cv2.MORPH_RECT, (k, k))
        bh = cv2.morphologyEx(small, cv2.MORPH_BLACKHAT, kern)
        _, m = cv2.threshold(bh, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        n, lab, st, _ = cv2.connectedComponentsWithStats(m)
        for i in np.argsort(-st[1:, 4])[:6] + 1:
            x, y, w, h, area = st[i]
            if min(w, h) < min_side or not (0.5 < w / h < 2.0):
                continue
            comp = (lab[y:y + h, x:x + w] == i).astype(np.uint8) * 255
            r = _grid_from_component(comp, min_cell)
            if r is None:
                continue
            contrast = _tape_contrast(small, r[1], r[2], x, y)
            if contrast < MIN_TAPE_CONTRAST:
                continue
            score = r[0] * min(1.0, contrast / 40.0)
            cands.append((score, r[1], r[2], x, y, comp))

    # best first; skip candidates that fail the board-edge check
    for cand in sorted(cands, key=lambda c: -c[0]):
        g = _build_grid(cand, s)
        if g is not None:
            return g
    return None


def _build_grid(cand, s):
    score, v, hl, x0, y0, comp = cand
    inner = {}
    for ci, vl in enumerate(v):
        for ri, hl_ in enumerate(hl):
            p = _intersect(vl[:2], hl_[:2])
            if p is None:
                return None
            inner[(ci, ri)] = (p + [x0, y0]) / s   # back to original pixels
    src = np.array([inner[(0, 0)], inner[(1, 0)], inner[(0, 1)], inner[(1, 1)]], np.float32)
    dst = np.array([[1, 1], [2, 1], [1, 2], [2, 2]], np.float32)
    H = cv2.getPerspectiveTransform(src, dst)
    # component-crop pixels -> original pixels -> board units
    M = H @ np.array([[1 / s, 0, x0 / s], [0, 1 / s, y0 / s], [0, 0, 1]])
    bounds = _measure_bounds(comp, M)
    l, t, r, b = bounds
    # On the real board the tape runs ~1 cell past the inner lines on every side. Printed
    # lines on boxes etc. can form a '#' too, but their lines stop short.
    if min(-l, -t, r - 3, b - 3) + 1 < MIN_OUTER:
        return None
    return Grid(inner=inner, H=H, score=float(score), bounds=bounds)


def _measure_bounds(comp: np.ndarray, M: np.ndarray, cp: int = 50, pad: float = 0.8):
    """The tape strips run to the edges of the board, so find where each strip ends."""
    S = np.array([[cp, 0, pad * cp], [0, cp, pad * cp], [0, 0, 1.0]])
    n = int(round((3 + 2 * pad) * cp))
    m = cv2.warpPerspective(comp, S @ M, (n, n), flags=cv2.INTER_NEAREST) > 0
    u = lambda v: int(round((v + pad) * cp))          # board units -> warped px
    band = max(1, int(0.06 * cp))
    gap = int(0.15 * cp)

    def extent(profile, lo, hi):
        """Walk outward from [lo, hi] while the tape continues (allowing short gaps)."""
        def walk(start, step):
            last, i, miss = start, start, 0
            while 0 <= i < len(profile) and miss <= gap:
                if profile[i]:
                    last, miss = i, 0
                else:
                    miss += 1
                i += step
            return last
        return walk(lo, -1), walk(hi, 1)

    tops, bots, lefts, rights = [], [], [], []
    for line in (1, 2):
        col = m[:, u(line) - band:u(line) + band + 1].mean(1) > 0.4
        a, b = extent(col, u(1), u(2))
        tops.append(a); bots.append(b)
        row = m[u(line) - band:u(line) + band + 1, :].mean(0) > 0.4
        a, b = extent(row, u(1), u(2))
        lefts.append(a); rights.append(b)
    to_units = lambda px: px / cp - pad
    l = float(np.clip(to_units(np.mean(lefts)), -0.5, 0.5))
    t = float(np.clip(to_units(np.mean(tops)), -0.5, 0.5))
    r = float(np.clip(to_units(np.mean(rights)), 2.5, 3.5))
    b = float(np.clip(to_units(np.mean(bots)), 2.5, 3.5))
    return (l, t, r, b)


def draw_grid(img: np.ndarray, grid: Grid) -> np.ndarray:
    """Overlay grid lines and cell indices on a copy of img."""
    out = img.copy()
    t = max(2, img.shape[1] // 400)
    l, tp, r, bt = grid.bounds
    for xv, yv in zip((l, 1, 2, r), (tp, 1, 2, bt)):
        a = grid.to_image(np.array([[xv, tp], [xv, bt]], float)).astype(int)
        b = grid.to_image(np.array([[l, yv], [r, yv]], float)).astype(int)
        cv2.line(out, tuple(a[0]), tuple(a[1]), (0, 0, 255), t)
        cv2.line(out, tuple(b[0]), tuple(b[1]), (0, 0, 255), t)
    for p in grid.inner.values():
        cv2.circle(out, tuple(np.int32(p)), 3 * t, (0, 255, 255), -1)
    return out
