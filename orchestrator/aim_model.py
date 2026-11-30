"""Where the dart lands in the camera image, as a function of distance.

Why it changes with distance: the camera sits below the barrel (that gap looks big up close and
small far away), the barrel and camera may not be exactly parallel, and the dart drops more the
farther it flies. In the image that adds up to roughly

    offset = a * (1/D) + b + c * D

The robot doesn't need to know D: the board looks smaller the farther it is, so
1/D is proportional to s = board_width_px / frame_width. We fit, for x and y separately,

    aim(s) = a * s + b + c / s          (fraction of the frame; 0.5, 0.5 = image centre)

Data: one CSV file per calibration round in orchestrator/calibration/rounds/ (one file per
round, so two people calibrating at two stations never get git merge conflicts).
The fitted model goes to orchestrator/calibration/aim_model.json; play.py uses it when present.
"""
from __future__ import annotations

import csv
import json
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from . import config as cfg

CAL_DIR = Path(__file__).resolve().parent / "calibration"
ROUNDS_DIR = CAL_DIR / "rounds"
MODEL_FILE = CAL_DIR / "aim_model.json"

FIELDS = ["time", "station", "distance_m", "shot", "result",       # result: hit / missed
          "frame_w", "frame_h", "board_width_px", "scale",
          "hit_x", "hit_y",                 # where the dart hit, fraction of the frame (upright image)
          "hit_bx", "hit_by",               # same point in board units (cells are 1 x 1, inner lines at 1 and 2)
          "pred_x", "pred_y",               # where the model at the time said it would hit (blank: no model yet)
          "pan", "tilt"]


# ---------- data ----------

def new_round_file(distance_m, station=""):
    ROUNDS_DIR.mkdir(parents=True, exist_ok=True)
    tag = f"{distance_m:.2f}m" if distance_m else "unknown-m"
    name = time.strftime("%Y%m%d_%H%M%S") + f"_{tag}" + (f"_{station}" if station else "") + ".csv"
    p = ROUNDS_DIR / name
    with open(p, "w", newline="") as f:
        csv.DictWriter(f, FIELDS).writeheader()
    return p


def append_shot(path, row: dict):
    with open(path, "a", newline="") as f:
        csv.DictWriter(f, FIELDS).writerow({k: row.get(k, "") for k in FIELDS})


def drop_last_shot(path):
    lines = Path(path).read_text().splitlines(keepends=True)
    if len(lines) > 1:
        Path(path).write_text("".join(lines[:-1]))


def load_rounds():
    """{round file name: list of row dicts}, oldest first."""
    out = {}
    if ROUNDS_DIR.exists():
        for p in sorted(ROUNDS_DIR.glob("*.csv")):
            with open(p, newline="") as f:
                out[p.name] = list(csv.DictReader(f))
    return out


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def hits(rows):
    return [r for r in rows if r.get("result") == "hit" and _f(r.get("scale"))]


def round_summary(rows):
    """Spread of one round in cells (board units), and how far it lands from the camera centre."""
    h = hits(rows)
    out = dict(shots=len(rows), hits=len(h), missed=len(rows) - len(h),
               distance_m=_f(rows[0]["distance_m"]) if rows else None,
               scale=float(np.median([_f(r["scale"]) for r in h])) if h else None)
    b = np.array([[_f(r["hit_bx"]), _f(r["hit_by"])] for r in h if _f(r["hit_bx"]) is not None])
    if len(b) >= 2:
        # typical distance of a dart from the group's centre, in cells
        out["spread_cells"] = float(np.median(np.linalg.norm(b - b.mean(0), axis=1)))
    p = [(r, _f(r["pred_x"])) for r in h]
    errs = [np.hypot(_f(r["hit_x"]) - _f(r["pred_x"]), _f(r["hit_y"]) - _f(r["pred_y"])) * _f(r["frame_w"])
            / (_f(r["board_width_px"]) / 3) for r, px in p if px is not None]
    if errs:
        out["model_error_cells"] = float(np.median(errs))   # rough: board ~3 cells wide
    return out


# ---------- model ----------

def _design(s, n_terms):
    s = np.asarray(s, float)
    cols = [np.ones_like(s), s, 1 / s][:n_terms]
    return np.stack(cols, 1)


@dataclass
class AimModel:
    coef_x: list = field(default_factory=lambda: [cfg.AIM_POINT[0]])
    coef_y: list = field(default_factory=lambda: [cfg.AIM_POINT[1]])
    n_shots: int = 0
    n_distances: int = 0
    fit_error_cells: float | None = None
    holdout_error_cells: float | None = None
    distance_k: float | None = None      # distance_m ~= distance_k / scale (if distances were entered)
    fitted: str = ""

    def predict(self, scale):
        """(x, y) aim point as a fraction of the upright frame, for a board of this apparent size."""
        s = max(float(scale), 1e-3)
        x = float(_design([s], len(self.coef_x))[0] @ np.array(self.coef_x))
        y = float(_design([s], len(self.coef_y))[0] @ np.array(self.coef_y))
        return x, y

    def distance(self, scale):
        return self.distance_k / scale if self.distance_k and scale else None


def _terms_for(n_distances):
    return 1 if n_distances <= 1 else 2 if n_distances == 2 else 3


def _fit_xy(s, x, y, n_terms):
    A = _design(s, n_terms)
    cx = np.linalg.lstsq(A, x, rcond=None)[0]
    cy = np.linalg.lstsq(A, y, rcond=None)[0]
    return cx, cy


def fit(rounds=None) -> AimModel | None:
    rounds = load_rounds() if rounds is None else rounds
    rows = [r for rs in rounds.values() for r in hits(rs)]
    if not rows:
        return None
    s = np.array([_f(r["scale"]) for r in rows])
    x = np.array([_f(r["hit_x"]) for r in rows])
    y = np.array([_f(r["hit_y"]) for r in rows])
    cell = np.array([_f(r["board_width_px"]) / 3 / _f(r["frame_w"]) for r in rows])   # cell size, frame fractions
    # group shots into distances by apparent board size (5% bins), so a typed distance isn't required
    groups = np.round(np.log(s) / np.log(1.05)).astype(int)
    n_dist = len(set(groups))
    n_terms = _terms_for(n_dist)
    cx, cy = _fit_xy(s, x, y, n_terms)
    A = _design(s, n_terms)
    resid = np.hypot(A @ cx - x, A @ cy - y) / cell
    m = AimModel(list(map(float, cx)), list(map(float, cy)), len(rows), n_dist,
                 float(np.median(resid)), fitted=time.strftime("%Y-%m-%d %H:%M"))
    # honest check: leave one distance out, predict it from the others
    if n_dist >= 3:
        errs = []
        for g in set(groups):
            tr, te = groups != g, groups == g
            k = _terms_for(len(set(groups[tr])))
            hx, hy = _fit_xy(s[tr], x[tr], y[tr], k)
            At = _design(s[te], k)
            errs += list(np.hypot(At @ hx - x[te], At @ hy - y[te]) / cell[te])
        m.holdout_error_cells = float(np.median(errs))
    d = np.array([_f(r["distance_m"]) or np.nan for r in rows])
    if np.isfinite(d).any():
        m.distance_k = float(np.nanmedian(d * s))
    return m


def save(m: AimModel):
    CAL_DIR.mkdir(parents=True, exist_ok=True)
    MODEL_FILE.write_text(json.dumps(m.__dict__, indent=2))


def load() -> AimModel | None:
    if not MODEL_FILE.exists():
        return None
    try:
        return AimModel(**json.loads(MODEL_FILE.read_text()))
    except (ValueError, TypeError):
        return None


def aim_point(board_width_px, frame_w, model: AimModel | None = None):
    """Aim point for play.py: the fitted model if there is one, else config.AIM_POINT."""
    model = model if model is not None else load()
    if model is None:
        return cfg.AIM_POINT
    return model.predict(board_width_px / frame_w)
