"""Classify each grid cell as empty, X or O.

Grayscale only, no color filtering (DECISIONS.md D-003) and no training data needed.

Method: oriented chamfer matching against ideal X and O outlines.
- Take the straight-on board image from grid.Grid.warp(), one cell = CELL px.
- Find edges (Canny) in each cell and note each edge pixel's direction.
- Draw an ideal X (two crossed bars) and an ideal O (ring) and take their outlines,
  also with directions.
- Slide/scale/rotate each outline over the cell and measure the best "coverage": the
  fraction of outline points that have an image edge nearby AND pointing the same way.
  Matching direction is what stops wood grain (mostly horizontal) from faking a shape.
- Highest coverage wins if it clears a threshold; otherwise the cell is empty.

The hook tab on top of each piece is ignored: it's small and both shapes have it.
"""
from __future__ import annotations

import cv2
import numpy as np

CELL = 100                 # px per cell in the warped board
PAD = 0.4                  # cells of border added around the warped board
CROP_EXTRA = 0.2           # each cell crop extends this many cells past its edges
SEARCH = 16                # px: how far a piece may sit from the cell centre
N_BINS = 8                 # edge-direction bins over 0..180 degrees
DIST_TOL = 2.5             # px: how close an image edge must be to count
MIN_SCORE_X = 0.30         # no reference: best shape is X but scores below this -> empty
MIN_SCORE_O = 0.45         # no reference: best shape is O but scores below this -> empty
UNSURE_BAND = 0.04         # scores this close to a threshold are flagged unsure
MIN_MARGIN = 0.05          # X vs O margin below this is flagged unsure
OCCUPIED_FRAC = 0.12       # with reference: fraction of changed pixels that means "occupied"
INTERIOR_WEIGHT = 1.0      # penalty for edges inside the piece body (real pieces are smooth)

EMPTY, X, O = ".", "X", "O"


# ---------- templates ----------

def _shape_points(mask: np.ndarray):
    """Outline points (+ edge direction) and interior points of a filled shape mask, centred at 0,0."""
    h, w = mask.shape
    off = np.array([w / 2, h / 2], np.float32)
    edges = cv2.Canny(mask, 50, 150)
    ys, xs = np.nonzero(edges)
    gx = cv2.Sobel(mask, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(mask, cv2.CV_32F, 0, 1, ksize=3)
    ang = np.degrees(np.arctan2(gy[ys, xs], gx[ys, xs])) % 180
    outline = np.stack([xs, ys], 1).astype(np.float32) - off
    keep = np.arange(0, len(outline), 2)                 # thin out for speed
    # interior: shape body shrunk away from its outline, sampled on a coarse grid
    inner = cv2.erode(mask, np.ones((9, 9), np.uint8))
    iy, ix = np.nonzero(inner[::6, ::6])
    interior = np.stack([ix * 6, iy * 6], 1).astype(np.float32) - off
    return outline[keep], ang[keep], interior


def _make_templates(size=200):
    """Ideal shapes drawn at 'cell = size px'. Proportions measured from the real pieces."""
    c = size // 2
    o = np.zeros((size, size), np.uint8)
    cv2.circle(o, (c, c), int(0.34 * size), 255, -1)
    cv2.circle(o, (c, c), int(0.19 * size), 0, -1)

    x = np.zeros((size, size), np.uint8)
    half, bar = 0.36 * size, 0.075 * size
    for sgn in (1, -1):
        d = np.array([1, sgn]) / np.sqrt(2)
        n = np.array([-d[1], d[0]])
        poly = np.array([c + half * d + bar * n, c + half * d - bar * n,
                         c - half * d - bar * n, c - half * d + bar * n], np.int32)
        cv2.fillPoly(x, [poly], 255)
    scale = CELL / size
    out = {}
    for k, m in ((X, x), (O, o)):
        pts, ang, interior = _shape_points(m)
        if k == X:
            # the X's hook stem runs down to the crossing, so don't expect a smooth centre
            interior = interior[np.hypot(*interior.T) > 0.14 * size]
        out[k] = (pts * scale, ang, interior * scale)
    return out


TEMPLATES = _make_templates()


# ---------- matching ----------

def _edge_maps(cell_gray: np.ndarray):
    """Distance transforms: one per edge-direction bin (each bin also accepts its
    neighbours), plus one for edges of any direction."""
    bl = cv2.GaussianBlur(cell_gray, (5, 5), 0)
    edges = cv2.Canny(bl, 25, 75)
    gx = cv2.Sobel(bl, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(bl, cv2.CV_32F, 0, 1, ksize=3)
    ang = np.degrees(np.arctan2(gy, gx)) % 180
    b = (ang / (180 / N_BINS)).astype(int) % N_BINS
    dts = []
    for k in range(N_BINS):
        sel = (edges > 0) & ((b == k) | (b == (k - 1) % N_BINS) | (b == (k + 1) % N_BINS))
        dts.append(cv2.distanceTransform(np.where(sel, 0, 255).astype(np.uint8), cv2.DIST_L2, 3))
    dt_any = cv2.distanceTransform(np.where(edges > 0, 0, 255).astype(np.uint8), cv2.DIST_L2, 3)
    return np.stack(dts), dt_any


def _frac_hits(dt, xs, ys, tol, bins=None):
    """For (N points x M offsets) positions, fraction of the N points within tol of an edge."""
    h, w = dt.shape[-2:]
    ok = (xs >= 0) & (xs < w) & (ys >= 0) & (ys < h)
    yc, xc = np.clip(ys, 0, h - 1), np.clip(xs, 0, w - 1)
    d = dt[yc, xc] if bins is None else dt[np.broadcast_to(bins[:, None], xs.shape), yc, xc]
    return (ok & (d <= tol)).sum(0) / xs.shape[0]


def _score_at(maps, tpl, pose, center, DX, DY):
    """Score for each offset in DX/DY at one pose: outline coverage minus interior clutter."""
    dts, dt_any = maps
    pts, angs, interior = tpl
    rot, s, asp = pose
    r = np.radians(rot)
    R = np.array([[np.cos(r), -np.sin(r)], [np.sin(r), np.cos(r)]], np.float32)
    S = np.array([s * asp, s / asp], np.float32)
    bins = (((angs + rot) % 180) / (180 / N_BINS)).astype(int) % N_BINS
    p = (pts * S) @ R.T + center
    q = (interior * S) @ R.T + center
    cov = _frac_hits(dts, np.round(p[:, :1] + DX).astype(int), np.round(p[:, 1:] + DY).astype(int),
                     DIST_TOL, bins)
    clutter = _frac_hits(dt_any, np.round(q[:, :1] + DX).astype(int), np.round(q[:, 1:] + DY).astype(int),
                         1.0)
    return cov - INTERIOR_WEIGHT * clutter


POSES = [(rot, s, asp) for rot in (-20, -10, 0, 10, 20)
         for s in (0.85, 0.97, 1.1, 1.25) for asp in (0.82, 1.0, 1.22)]


def _best_score(maps, tpl, center):
    """Best score over poses and offsets. Returns (score, (pose, dx, dy))."""
    g = np.arange(-SEARCH, SEARCH + 1, 4)
    DX, DY = [a.ravel()[None, :] for a in np.meshgrid(g, g)]
    best, arg = -1.0, None
    for pose in POSES:
        sc = _score_at(maps, tpl, pose, center, DX, DY)
        j = int(sc.argmax())
        if sc[j] > best:
            best, arg = float(sc[j]), (pose, int(DX[0, j]), int(DY[0, j]))
    pose, dx0, dy0 = arg
    f = np.arange(-3, 4)
    FX, FY = [a.ravel()[None, :] for a in np.meshgrid(f + dx0, f + dy0)]
    sc = _score_at(maps, tpl, pose, center, FX, FY)
    j = int(sc.argmax())
    if sc[j] > best:
        best, arg = float(sc[j]), (pose, int(FX[0, j]), int(FY[0, j]))
    return best, arg


def _outline_contrast(grad, tpl, center, where):
    """How strong the image edges are under the matched outline, relative to the cell overall.
    Real piece outlines are strong edges; wood grain that happens to line up is weak."""
    pts = tpl[0]
    (rot, s, asp), dx, dy = where
    r = np.radians(rot)
    R = np.array([[np.cos(r), -np.sin(r)], [np.sin(r), np.cos(r)]], np.float32)
    p = (pts * [s * asp, s / asp]) @ R.T + center + [dx, dy]
    h, w = grad.shape
    xs, ys = np.clip(np.round(p[:, 0]).astype(int), 0, w - 1), np.clip(np.round(p[:, 1]).astype(int), 0, h - 1)
    g = cv2.dilate(grad, np.ones((3, 3), np.uint8))       # allow ~1 px misalignment
    return float(np.median(g[ys, xs]) / (np.median(grad) + 1.0))


def score_cell(cell_gray: np.ndarray) -> dict:
    """Match scores for X and O in one padded grayscale cell crop (see read_board).
    Returns {'X': score, 'O': score, 'X_contrast': .., 'O_contrast': ..}."""
    maps = _edge_maps(cell_gray)
    # Pieces hang from a hook, so their body sits a little below the cell centre
    center = np.array([cell_gray.shape[1] / 2, cell_gray.shape[0] / 2 + 4], np.float32)
    bl = cv2.GaussianBlur(cell_gray, (5, 5), 0).astype(np.float32)
    grad = cv2.magnitude(cv2.Sobel(bl, cv2.CV_32F, 1, 0, ksize=3), cv2.Sobel(bl, cv2.CV_32F, 0, 1, ksize=3))
    out = {}
    for k in (X, O):
        sc, where = _best_score(maps, TEMPLATES[k], center)
        out[k] = sc
        out[k + "_contrast"] = _outline_contrast(grad, TEMPLATES[k], center, where)
    return out


def classify_scores(sc: dict, occupied: bool | None = None):
    """Return (label, unsure).

    occupied: result of the empty-board comparison if a reference was captured, else None.
    Without a reference, each shape has its own threshold: on empty wood the O outline can
    partly line up with grain and cracks (scores up to ~0.45), the X outline almost never
    does (<0.30). Thresholds fitted on the sample videos (see vision/README.md)."""
    best = X if sc[X] >= sc[O] else O
    other = O if best == X else X
    margin = sc[best] - sc[other]
    thresh = MIN_SCORE_X if best == X else MIN_SCORE_O
    if occupied is None:
        occupied = sc[best] >= thresh
        unsure = abs(sc[best] - thresh) < UNSURE_BAND or (occupied and margin < MIN_MARGIN)
    else:
        unsure = occupied and margin < MIN_MARGIN
    return (best if occupied else EMPTY), bool(unsure)


def _cell_crop(gray, grid, i, extra=CROP_EXTRA):
    H, W = gray.shape
    x0, y0, x1, y1 = grid.cell_rect(i)
    cx, cy = int(((x0 + x1) / 2 + PAD) * CELL), int(((y0 + y1) / 2 + PAD) * CELL)
    half = int((max(x1 - x0, y1 - y0) / 2 + extra) * CELL)
    return gray[max(0, cy - half):min(H, cy + half), max(0, cx - half):min(W, cx + half)]


def warp_gray(img_bgr, grid):
    warped = grid.warp(img_bgr, CELL, pad=PAD)
    return warped if warped.ndim == 2 else cv2.cvtColor(warped, cv2.COLOR_BGR2GRAY)


def empty_reference(img_bgr, grid):
    """Per-cell crops of the EMPTY board, used later to tell occupied cells from empty ones."""
    g = warp_gray(img_bgr, grid)
    return [_norm(_cell_crop(g, grid, i, extra=-0.1)) for i in range(9)]


def _norm(crop):
    c = cv2.GaussianBlur(crop, (7, 7), 0).astype(np.float32)
    return (c - c.mean()) / (c.std() + 1e-6)


def _differs(crop_now, crop_ref):
    """True if the cell clearly changed since the empty reference (a piece was hung)."""
    a = _norm(crop_now)
    b = cv2.resize(crop_ref, (a.shape[1], a.shape[0]))
    return float(np.mean(np.abs(a - b) > 1.0)) > OCCUPIED_FRAC


def read_board(img_bgr: np.ndarray, grid, reference=None):
    """Read all 9 cells (row-major, 0 = top-left).

    Returns (labels[9], unsure[9], scores[9]). labels are '.', 'X' or 'O'.
    reference: output of empty_reference(); strongly recommended for empty-cell detection."""
    gray = warp_gray(img_bgr, grid)
    labels, unsure, scores = [], [], []
    for i in range(9):
        sc = score_cell(_cell_crop(gray, grid, i))
        occ = None if reference is None else _differs(_cell_crop(gray, grid, i, extra=-0.1), reference[i])
        lab, u = classify_scores(sc, occ)
        labels.append(lab); unsure.append(u); scores.append(sc)
    return labels, unsure, scores
