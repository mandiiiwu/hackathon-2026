"""Dart aim calibration, in small steps that can be done whenever a station is free.

    python3 -m orchestrator.calibrate                  # menu (fire the dart by hand)
    python3 -m orchestrator.calibrate --fire           # menu, the robot pulls the trigger (type ARM, F per shot)

Each ROUND = one distance, about 5 shots, a couple of minutes. Every shot is saved the moment you
confirm it, so you can stop at any time and continue later, at any station, in any order.
Rounds are separate files in orchestrator/calibration/rounds/: commit them so the team shares them.

The turret is NEVER moved by this script. Point it at the board yourself; only the trigger is used
(and only with --fire).

Other commands (same as the menu items):
    python3 -m orchestrator.calibrate status           # what's done, what to do next
    python3 -m orchestrator.calibrate round --distance 1.5
    python3 -m orchestrator.calibrate fit              # fit the aim model from all saved rounds
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import cv2
import numpy as np

from . import aim_model as AM
from .devices import LiveCamera, SerialTurret

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "vision"))
from board_reader import fully_visible, orient  # noqa: E402
from grid import detect_grid, draw_grid          # noqa: E402

TARGET_DISTANCES = [1.0, 1.5, 2.0, 2.5, 3.0]   # demo range is 1..3 m
SHOTS_PER_ROUND = 5
WINDOW = "aim calibration"
GOOD_SPREAD, OK_SPREAD = 0.25, 0.4             # cells (median distance of a dart from its group centre)

def rel(p):
    try:
        return Path(p).relative_to(ROOT)
    except ValueError:
        return p


GREEN, YELLOW, RED, WHITE, CYAN = (0, 220, 0), (0, 220, 255), (0, 0, 255), (255, 255, 255), (255, 255, 0)


# ---------- terminal helpers ----------

def ask(prompt, default=None):
    d = f" [{default}]" if default not in (None, "") else ""
    try:
        v = input(f"{prompt}{d}: ").strip()
    except EOFError:
        v = ""
    return v or ("" if default is None else str(default))


def ask_distance(suggest):
    while True:
        v = ask("How far is the board from the turret, in metres? (tape-measure it; Enter = skip)", suggest)
        if v == "":
            return None
        try:
            d = float(v)
            if 0.3 <= d <= 6:
                return d
        except ValueError:
            pass
        print("  please type a number like 1.5")


def _near(d, target):
    return d is not None and abs(d - target) <= 0.2


# ---------- status ----------

def status_text():
    rounds = AM.load_rounds()
    sums = {name: AM.round_summary(rows) for name, rows in rounds.items() if rows}
    lines = ["", "=== Calibration progress ==="]
    for t in TARGET_DISTANCES:
        rs = [s for s in sums.values() if _near(s["distance_m"], t)]
        n = sum(s["hits"] for s in rs)
        bar = "#" * min(n, 10) + "." * max(0, 5 - n)
        spreads = [s["spread_cells"] for s in rs if "spread_cells" in s]
        sp = f"  spread {np.median(spreads):.2f} cell ({verdict(np.median(spreads))})" if spreads else ""
        lines.append(f"  {t:.1f} m  {bar:<10} {n} good shots{sp}")
    other = [s for s in sums.values() if not any(_near(s["distance_m"], t) for t in TARGET_DISTANCES)]
    if other:
        lines.append(f"  other distances: {sum(s['hits'] for s in other)} good shots in {len(other)} rounds")
    m = AM.load()
    if m:
        hold = f", ~{m.holdout_error_cells:.2f} at a new distance" if m.holdout_error_cells is not None else ""
        lines.append(f"  aim model: fitted {m.fitted} from {m.n_shots} shots at {m.n_distances} distances; "
                     f"error ~{m.fit_error_cells:.2f} cell{hold}")
    else:
        lines.append("  aim model: not fitted yet (play.py uses the guess in config.py)")
    lines.append(f"  next: {next_step(sums, m)}")
    return "\n".join(lines)


def next_step(sums, m):
    done = [t for t in TARGET_DISTANCES
            if sum(s["hits"] for s in sums.values() if _near(s["distance_m"], t)) >= 3]
    wide = [s for s in sums.values() if s.get("spread_cells", 0) > OK_SPREAD]
    if wide:
        return ("darts scatter a lot (spread > 0.4 cell): fix the mechanics first "
                "(mount, darts, batteries, trigger) - see orchestrator/CALIBRATION.md")
    todo = [t for t in TARGET_DISTANCES if t not in done]
    if todo:
        return f"shoot a round at {todo[0]:.1f} m" + (f" (then {', '.join(f'{t:.1f}' for t in todo[1:])} m)" if len(todo) > 1 else "")
    n_rows = sum(s["hits"] for s in sums.values())
    if m is None or m.n_shots < n_rows:
        return "fit the model (menu 2)"
    return "check: shoot a round at an in-between distance (e.g. 1.3 or 2.7 m) and look at 'model error'"


def verdict(spread):
    return "good" if spread <= GOOD_SPREAD else "ok" if spread <= OK_SPREAD else "too wide"


# ---------- one round ----------

class Events:
    """Keyboard + mouse from the OpenCV window."""

    def __init__(self):
        self.clicks = []
        cv2.namedWindow(WINDOW, cv2.WINDOW_NORMAL)
        cv2.setMouseCallback(WINDOW, self._mouse)
        self.scale = 1.0

    def _mouse(self, ev, x, y, *_):
        if ev == cv2.EVENT_LBUTTONDOWN:
            self.clicks.append((x / self.scale, y / self.scale))

    def show(self, img):
        h, w = img.shape[:2]
        self.scale = min(1.0, 1400 / w)   # big frames are shown smaller; clicks are scaled back
        cv2.imshow(WINDOW, cv2.resize(img, None, fx=self.scale, fy=self.scale) if self.scale < 1 else img)
        key = cv2.waitKey(30) & 0xFF
        return None if key == 255 else chr(key).lower() if key < 128 else None

    def take_click(self):
        return self.clicks.pop() if self.clicks else None

    def close(self):
        cv2.destroyWindow(WINDOW)
        cv2.waitKey(1)


def banner(img, lines, color=WHITE):
    s = max(0.7, img.shape[1] / 1600)
    y = int(45 * s)
    for i, t in enumerate(lines):
        c = color if i == 0 else WHITE
        cv2.putText(img, t, (20, y), cv2.FONT_HERSHEY_SIMPLEX, 1.0 * s, (0, 0, 0), int(6 * s))
        cv2.putText(img, t, (20, y), cv2.FONT_HERSHEY_SIMPLEX, 1.0 * s, c, int(2 * s))
        y += int(42 * s)


def run_round(cam, rotate, distance, n_shots, turret=None, station="", events=None):
    """Shoot n_shots at one distance, clicking where each dart hit. Returns the round file."""
    events = events or Events()
    model = AM.load()
    path = AM.new_round_file(distance, station)
    saved, phase, mark, grid = 0, "aim", None, None
    dist_txt = f"{distance:.2f} m" if distance else "unknown distance"
    print(f"\nRound at {dist_txt}: {n_shots} shots. Saving to {rel(path)}")
    try:
        while saved < n_shots:
            raw = cam.frames(1)[0]
            frame = orient(raw, rotate)
            h, w = frame.shape[:2]
            g = detect_grid(frame)
            board_ok = g is not None and fully_visible(g, frame.shape)
            if board_ok:
                grid = g
            out = draw_grid(frame, grid) if grid is not None else frame.copy()
            pred = model.predict(grid.board_width_px() / w) if (model and grid is not None) else None
            if pred:
                cv2.drawMarker(out, (int(pred[0] * w), int(pred[1] * h)), YELLOW, cv2.MARKER_TILTED_CROSS, 50, 3)
            head = f"Shot {saved + 1}/{n_shots}   {dist_txt}"
            if phase == "aim":
                if not board_ok:
                    banner(out, [head, "Can't see the WHOLE board. Point the turret at it (don't move it during the round).",
                                 "Q = end round"], RED)
                else:
                    how = "F = robot fires" if turret else "Fire the dart BY HAND now, then press SPACE"
                    tip = "Yellow X = where the current model expects the hit." if pred else ""
                    banner(out, [head, how, "Q = end round" + ("    " + tip if tip else "")], GREEN)
            else:  # phase == "click"
                c = events.take_click()
                if c is not None:
                    mark = c
                if mark is not None:
                    cv2.circle(out, (int(mark[0]), int(mark[1])), 18, CYAN, 3)
                    cv2.drawMarker(out, (int(mark[0]), int(mark[1])), CYAN, cv2.MARKER_CROSS, 50, 2)
                banner(out, [head, "CLICK where the dart hit the board (click again to move the mark).",
                             "ENTER/SPACE = save    M = missed the board    R = didn't fire, redo    Q = end"],
                       CYAN)
            key = events.show(out)
            if key == "q":
                break
            if phase == "aim" and board_ok:
                if turret is not None and key == "f":
                    turret.fire()
                    phase, mark = "click", None
                elif turret is None and key == " ":
                    phase, mark = "click", None
                events.clicks.clear()
            elif phase == "click":
                if key == "r":
                    phase = "aim"
                elif key == "m" or (key in (" ", "\r", "\n") and mark is not None):
                    row = dict(time=time.strftime("%Y-%m-%d %H:%M:%S"), station=station,
                               distance_m=distance or "", shot=saved + 1, frame_w=w, frame_h=h,
                               board_width_px=round(grid.board_width_px(), 1),
                               scale=round(grid.board_width_px() / w, 5),
                               pan=getattr(turret, "pan", ""), tilt=getattr(turret, "tilt", ""))
                    if pred:
                        row.update(pred_x=round(pred[0], 5), pred_y=round(pred[1], 5))
                    if key == "m":
                        row["result"] = "missed"
                        print(f"  shot {saved + 1}: missed the board (saved)")
                    else:
                        bx, by = cv2.perspectiveTransform(np.array([[mark]], np.float64), grid.H)[0, 0]
                        row.update(result="hit", hit_x=round(mark[0] / w, 5), hit_y=round(mark[1] / h, 5),
                                   hit_bx=round(float(bx), 4), hit_by=round(float(by), 4))
                        where = f"cell row {min(max(int(by), 0), 2)}, col {min(max(int(bx), 0), 2)}"
                        print(f"  shot {saved + 1}: hit at {where} (saved)")
                    AM.append_shot(path, row)
                    saved += 1
                    phase, mark = "aim", None
    finally:
        events.close()
    rows = AM.load_rounds().get(path.name, [])
    if not rows:
        path.unlink(missing_ok=True)
        print("  no shots saved; round discarded")
        return None
    print_round(rows)
    return path


def print_round(rows):
    s = AM.round_summary(rows)
    print(f"\n  Round done: {s['hits']} hits, {s['missed']} missed the board.")
    if "spread_cells" in s:
        print(f"  Spread: {s['spread_cells']:.2f} cell -> {verdict(s['spread_cells'])}"
              f"  (good <= {GOOD_SPREAD}, ok <= {OK_SPREAD})")
    elif s["hits"] < 2:
        print("  Need at least 2 hits to measure the spread.")
    if "model_error_cells" in s:
        print(f"  Model error this round: {s['model_error_cells']:.2f} cell (smaller is better; < 0.3 is good)")


# ---------- fit ----------

def do_fit():
    m = AM.fit()
    if m is None:
        print("No saved hits yet. Shoot a round first.")
        return None
    AM.save(m)
    print(f"\nFitted from {m.n_shots} hits at {m.n_distances} distance(s). Saved to "
          f"{rel(AM.MODEL_FILE)} (play.py uses it automatically).")
    print(f"  fit error: {m.fit_error_cells:.2f} cell")
    if m.holdout_error_cells is not None:
        print(f"  error at a distance it wasn't fitted on: {m.holdout_error_cells:.2f} cell  <- the honest number")
    if m.n_distances < 3:
        print(f"  Only {m.n_distances} distance(s): the model is simplified. 3+ distances across 1-3 m is much better.")
    scales = [m.distance_k / d for d in (1.0, 2.0, 3.0)] if m.distance_k else [0.1, 0.2, 0.3]
    for s in scales:
        d = m.distance(s)
        x, y = m.predict(s)
        dtxt = f"at ~{d:.1f} m" if d else f"board {s:.0%} of frame width"
        print(f"  {dtxt:>26}: dart lands at x={x:.3f}, y={y:.3f} of the frame (0.5, 0.5 = centre)")
    return m


# ---------- menu ----------

def make_turret(a):
    if not a.fire:
        return None
    print("\nThe robot will pull the trigger when you press F in the window.")
    if ask("Clear the area in front of the turret, then type ARM") != "ARM":
        print("Not armed: you'll fire by hand instead.")
        return None
    return SerialTurret(a.port, allow_fire=True)


def round_cmd(a, turret, cam):
    sums = {n: AM.round_summary(r) for n, r in AM.load_rounds().items() if r}
    todo = [t for t in TARGET_DISTANCES
            if sum(s["hits"] for s in sums.values() if _near(s["distance_m"], t)) < 3]
    d = a.distance if a.distance is not None else ask_distance(todo[0] if todo else "")
    n = int(ask("How many shots this round?", a.shots) if a.distance is None else a.shots)
    print("\nIn the window: wait until the board has a grid drawn on it, then follow the instructions at the top.")
    run_round(cam, a.rotate, d, n, turret, a.station)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", nargs="?", choices=["menu", "status", "round", "fit"], default="menu")
    ap.add_argument("--camera", type=int, default=0)
    ap.add_argument("--rotate", type=int, default=180, help="prototype camera is upside down (180)")
    ap.add_argument("--fire", action="store_true", help="robot pulls the trigger (otherwise fire by hand)")
    ap.add_argument("--port", default=None)
    ap.add_argument("--distance", type=float, default=None, help="for 'round': distance in metres")
    ap.add_argument("--shots", type=int, default=SHOTS_PER_ROUND)
    ap.add_argument("--station", default="", help="optional label, e.g. your name or station 1/2")
    a = ap.parse_args(argv)

    if a.command == "status":
        print(status_text())
        return
    if a.command == "fit":
        do_fit()
        return

    cam = turret = None
    try:
        if a.command == "round":
            turret, cam = make_turret(a), LiveCamera(a.camera)
            round_cmd(a, turret, cam)
            print(status_text())
            return
        while True:
            print(status_text())
            print("\n  1  Shoot a round (one distance, ~2 min)\n  2  Fit the aim model\n"
                  "  3  Undo: delete the most recent round\n  q  Quit")
            c = ask("Choose").lower()
            if c == "1":
                if cam is None:
                    turret, cam = make_turret(a), LiveCamera(a.camera)
                a.distance = None
                round_cmd(a, turret, cam)
            elif c == "2":
                do_fit()
            elif c == "3":
                files = sorted(AM.ROUNDS_DIR.glob("*.csv")) if AM.ROUNDS_DIR.exists() else []
                if not files:
                    print("No rounds saved.")
                elif ask(f"Delete {files[-1].name}? (y/n)", "n").lower() == "y":
                    files[-1].unlink()
                    print("Deleted. Re-fit the model (2) to update it.")
            elif c in ("q", "quit", "exit"):
                break
    except KeyboardInterrupt:
        print("\nstopped (everything confirmed so far is saved)")
    finally:
        if turret is not None:
            turret.close()
        if cam is not None:
            cam.close()


if __name__ == "__main__":
    main()
