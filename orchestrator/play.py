"""Game loop: find the board -> read it -> pick our move -> aim at that cell -> fire -> wait for the
other player -> repeat.

    python3 -m orchestrator.play --sim --me O                     # no hardware: simulated camera + turret
    python3 -m orchestrator.play --camera 0 --me X                # real camera, turret DRY-RUN (prints moves)
    python3 -m orchestrator.play --camera 0 --move --me X         # turret pans/tilts for real, never fires
    python3 -m orchestrator.play --camera 0 --move --fire --me X  # can fire: type ARM at start, press f per shot

Window keys:  q / Esc = stop (no more commands are sent)   x = disarm (no more shots)
              f = fire when asked                           space = stop waiting, read the board now

Safety: dry-run is the default. Moving needs --move, firing needs --move --fire, typing ARM, and
pressing f for every shot. The real kill switch is still the servo power.
Run from the repo root. Settings and calibration guesses: orchestrator/config.py.
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import cv2
import numpy as np

from . import aim_model as AM
from . import config as cfg
from .devices import DryRunTurret, LiveCamera, SerialTurret, SimCamera, SimTurret, settle

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "vision"))
from board_reader import BoardReader, BoardState, orient  # noqa: E402
from grid import detect_grid                              # noqa: E402
from guidance import CENTERED                             # noqa: E402
from live import draw_move, draw_state                    # noqa: E402
from move_advisor import best_move                        # noqa: E402

WINDOW = "tic-tac-toe robot"
MODEL = AM.load()   # calibrated aim model (orchestrator/calibrate.py), or None -> config.AIM_POINT


class Quit(Exception):
    pass


class UI:
    def __init__(self, show=True, rotate=180):
        self.show_window, self.rotate = show, rotate
        self.armed = False
        self.status = ""
        self.aim_pt = cfg.AIM_POINT     # updated by aim() from the calibrated model

    def say(self, msg):
        self.status = msg
        print(msg)

    def show(self, raw, st: BoardState | None = None, me="X", aim=None, wait_ms=1):
        """Draw the current view; returns the key pressed (or -1). q/Esc raises Quit."""
        if not self.show_window:
            return -1
        frame = orient(raw, self.rotate)
        out = draw_move(draw_state(frame, st), st, me) if st is not None else frame.copy()
        h, w = out.shape[:2]
        ax, ay = int(self.aim_pt[0] * w), int(self.aim_pt[1] * h)
        cv2.drawMarker(out, (ax, ay), (0, 0, 255), cv2.MARKER_CROSS, 40, 3)     # where the dart goes
        if aim is not None:
            cv2.line(out, (ax, ay), tuple(int(v) for v in aim), (0, 0, 255), 2)
        line = ("ARMED  " if self.armed else "") + self.status
        cv2.putText(out, line, (20, h - 70), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 0), 6)
        cv2.putText(out, line, (20, h - 70), cv2.FONT_HERSHEY_SIMPLEX, 1.0,
                    (0, 0, 255) if self.armed else (255, 255, 255), 2)
        cv2.imshow(WINDOW, out)
        key = cv2.waitKey(wait_ms) & 0xFF
        if key in (ord("q"), 27):
            raise Quit()
        if key == ord("x") and self.armed:
            self.armed = False
            self.say("disarmed: no more shots this run")
        return key if key != 255 else -1


def deg_per_px(width):
    return cfg.CAMERA_HFOV_DEG / width


def nudge(turret, dx_px, dy_px, width):
    """Turn so that something dx_px right / dy_px below the aim point moves onto it."""
    k = deg_per_px(width) * cfg.GAIN
    dpan = float(np.clip(cfg.PAN_SIGN * dx_px * k, -cfg.MAX_STEP_DEG, cfg.MAX_STEP_DEG))
    dtilt = float(np.clip(cfg.TILT_SIGN * -dy_px * k, -cfg.MAX_STEP_DEG, cfg.MAX_STEP_DEG))
    turret.move_to(turret.pan + dpan, turret.tilt + dtilt)
    return dpan, dtilt


# ---------- steps ----------

def find_board(cam, turret, reader, ui, me) -> BoardState:
    """Turn until the whole board is in view and roughly centred."""
    sweep_i, last_hint = 0, None
    while True:
        raw = cam.frames(1)[0]
        st = reader.read(raw)
        gd = st.guidance
        ui.show(raw, st, me)
        centred = gd.source == "grid" and abs(gd.pan) < CENTERED and abs(gd.tilt) < CENTERED
        if st.ok and (centred or gd.too_close or not turret.moves_camera):
            return st
        if gd.hint != last_hint:
            ui.say(f"looking for the board: {gd.hint}")
            last_hint = gd.hint
        if not turret.moves_camera:          # dry-run: a person points the camera
            ui.show(raw, st, me, wait_ms=300)
            continue
        h, w = orient(raw, reader.rotate).shape[:2]
        if gd.source in ("grid", "partial"):
            nudge(turret, gd.pan * w, -gd.tilt * h, w)
        elif gd.source == "blur":
            pass                              # just look again once the turret has settled
        else:
            turret.move_to(*cfg.SWEEP[sweep_i % len(cfg.SWEEP)])
            sweep_i += 1
        settle(turret)


JITTER = [(1, 0), (-1, -1), (0, 1), (-1, 0), (1, 1)]   # small moves (deg) for a fresh view


def read_board(cam, turret, reader, ui, me, tries=4) -> BoardState:
    """read_stable() on a burst of frames, re-trying while any cell is unsure. Re-reading the
    same view gives the same answer, so between tries the turret shifts by a degree or so."""
    st = None
    for i in range(tries):
        st = reader.read_stable(cam.frames(cfg.STABLE_FRAMES))
        ui.show(cam.frames(1)[0], st, me)
        if st.ok and not any(st.unsure):
            return st
        if turret.moves_camera:
            dp, dt = JITTER[i % len(JITTER)]
            turret.move_to(turret.pan + dp, turret.tilt + dt)
        settle(turret)
    return st


def our_turn(cells, me, first):
    them = "O" if me == "X" else "X"
    n_me, n_them = cells.count(me), cells.count(them)
    return n_me == n_them if first == "me" else n_me < n_them


def aim(cam, turret, reader, ui, me, cell) -> bool:
    """Visual servoing: move until the target cell's centre sits on the aim point.
    Re-measures after every move, so a wrong FOV guess only costs extra steps."""
    misses = 0
    for step in range(cfg.MAX_AIM_STEPS):
        raw = cam.frames(1)[0]
        frame = orient(raw, reader.rotate)
        g = detect_grid(frame)
        if g is None:
            misses += 1
            if misses > 3:
                ui.say("lost the board while aiming")
                return False
            settle(turret)
            continue
        h, w = frame.shape[:2]
        target = g.cell_center(cell)
        ui.aim_pt = AM.aim_point(g.board_width_px(), w, MODEL)     # depends on distance
        err = target - np.array([ui.aim_pt[0] * w, ui.aim_pt[1] * h])
        ui.show(raw, None, me, aim=target)
        off = np.linalg.norm(err) / w
        if off < cfg.AIM_TOL:
            ui.say(f"aimed at cell {cell} (pan={turret.pan} tilt={turret.tilt}, {step} steps)")
            return True
        dpan, dtilt = nudge(turret, err[0], err[1], w)
        if not turret.moves_camera:
            ui.say(f"aim: turn {dpan:+.1f} deg pan, {dtilt:+.1f} deg tilt (dry-run, not moving)")
            return True
        settle(turret)
    ui.say(f"aim did not converge in {cfg.MAX_AIM_STEPS} steps (check PAN_SIGN/TILT_SIGN in config)")
    return False


def fire(cam, turret, ui, me):
    if isinstance(turret, SerialTurret) and turret.allow_fire:
        if not ui.armed:
            ui.say("not armed: skipping the shot")
            return False
        ui.say("press f to FIRE, space to skip")
        while True:
            key = ui.show(cam.frames(1)[0], None, me, wait_ms=50)
            if key == ord("f") and ui.armed:
                turret.fire()
                return True
            if key == ord(" ") or not ui.armed:
                ui.say("shot skipped")
                return False
    turret.fire()
    if isinstance(cam, SimCamera):
        cam.dart_hit(ui.aim_pt)
    return True


def wait_for_other_player(cam, turret, reader, ui, me, first, before):
    """Poll until the board changed and it's our turn again (or the game is over)."""
    ui.say("waiting: hang our piece, then the other player moves (space = read now)")
    while True:
        key = ui.show(cam.frames(1)[0], None, me, wait_ms=700)
        st = reader.read_stable(cam.frames(cfg.STABLE_FRAMES))
        if not st.ok or any(st.unsure):
            if key == ord(" "):
                ui.say(f"can't read the board yet ({st.reason or 'unsure cells'})")
            continue
        over = best_move(st.cells, me).cell is None
        if st.cells != before and (our_turn(st.cells, me, first) or over):
            return st


def play(cam, turret, reader, ui, me, first, turns):
    done = unsure_rounds = 0
    while turns is None or done < turns:
        find_board(cam, turret, reader, ui, me)
        st = read_board(cam, turret, reader, ui, me)
        if not st.ok:
            ui.say(f"can't read the board: {st.reason}")
            continue
        board = "".join(st.cells)
        if any(st.unsure):
            ui.say(f"board {board}: cells {[i for i, u in enumerate(st.unsure) if u]} unsure, reading again")
            unsure_rounds += 1
            if unsure_rounds >= 3:
                if not ui.show_window:
                    return "gave up: board unclear"
                ui.say("board still unclear: fix lighting/view, then press space to retry")
                while ui.show(cam.frames(1)[0], st, me, wait_ms=100) != ord(" "):
                    pass
                unsure_rounds = 0
            continue
        unsure_rounds = 0
        adv = best_move(st.cells, me)
        if adv.cell is None:
            ui.say(f"board {board}: game over, {adv.status}")
            return adv.status
        if not our_turn(st.cells, me, first):
            ui.say(f"board {board}: not our turn")
            st = wait_for_other_player(cam, turret, reader, ui, me, first, st.cells)
            continue
        ui.say(f"board {board}, we are {me}: {adv}")
        if aim(cam, turret, reader, ui, me, adv.cell) and fire(cam, turret, ui, me):
            done += 1
            if turns is not None and done >= turns:
                break
            wait_for_other_player(cam, turret, reader, ui, me, first, st.cells)
    return "stopped"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--camera", type=int, default=0)
    ap.add_argument("--rotate", type=int, default=180, help="camera rotation; prototype is upside down (180)")
    ap.add_argument("--me", choices=["X", "O"], default="X", help="which side the robot plays")
    ap.add_argument("--first", choices=["me", "them"], default="them", help="who moved first this game")
    ap.add_argument("--move", action="store_true", help="really move the turret (otherwise dry-run)")
    ap.add_argument("--fire", action="store_true", help="allow firing (needs --move, ARM, and f per shot)")
    ap.add_argument("--port", default=None, help="Arduino serial port (default: control/turret_control.py)")
    ap.add_argument("--sim", action="store_true", help="simulated camera + turret, no hardware")
    ap.add_argument("--sim-photo", default=str(ROOT / "vision/samples/board_partial_01.jpg"))
    ap.add_argument("--sim-start", type=float, nargs=2, default=(105, 82), metavar=("PAN", "TILT"))
    ap.add_argument("--turns", type=int, default=None, help="stop after this many shots (sim default: 1)")
    ap.add_argument("--no-window", action="store_true")
    a = ap.parse_args(argv)

    if a.fire and not a.move:
        ap.error("--fire needs --move")
    if a.sim and (a.move or a.fire):
        ap.error("--sim never uses hardware; drop --move/--fire")

    ui = UI(show=not a.no_window, rotate=a.rotate)
    if a.sim:
        turret = SimTurret(*[int(v) for v in a.sim_start])
        cam = SimCamera(a.sim_photo, turret, rotate=a.rotate)
        turns = a.turns or 1
    else:
        if a.fire:
            if input("Firing is enabled. Clear the area, then type ARM to continue: ").strip() != "ARM":
                sys.exit("not armed, exiting")
            ui.armed = True
        turret = SerialTurret(a.port, allow_fire=a.fire) if a.move else DryRunTurret()
        cam = LiveCamera(a.camera)
        turns = a.turns
    reader = BoardReader(rotate=a.rotate)
    print(f"mode: {'sim' if a.sim else 'fire' if a.fire else 'move' if a.move else 'dry-run'}, we are {a.me}, "
          f"aim: {'calibrated model ' + MODEL.fitted if MODEL else 'config.AIM_POINT (not calibrated)'}")
    try:
        result = play(cam, turret, reader, ui, a.me, a.first, turns)
        print("result:", result)
    except (Quit, KeyboardInterrupt):
        print("stopped by user")
    finally:
        turret.close()
        cam.close()
        if ui.show_window:
            cv2.destroyAllWindows()
    return turret


if __name__ == "__main__":
    main()
