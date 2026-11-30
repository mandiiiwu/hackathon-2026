"""Turret and camera back-ends for the game loop.

Turrets (all share: .pan, .tilt, .moves_camera, move_to(pan, tilt), fire(), close()):
- DryRunTurret : prints what it would do. Nothing is sent anywhere. The default.
- SerialTurret : the real Arduino, through control/turret_control.py (teammate's code, used as is).
                 Fires only if it was created with allow_fire=True.
- SimTurret    : moves the simulated camera below, so the whole loop can be tested without hardware.

Cameras (all share: frames(n) -> list of raw frames, close()):
- LiveCamera   : an OpenCV camera index.
- SimCamera    : a still photo of the board placed in a bigger blank "world"; the turret's angles
                 decide which part of it the camera sees.
"""
from __future__ import annotations

import re
import sys
import time
from pathlib import Path

import cv2
import numpy as np

from . import config as cfg

ROOT = Path(__file__).resolve().parent.parent


def _clamp(v, lims):
    return int(round(min(max(v, lims[0]), lims[1])))


class DryRunTurret:
    moves_camera = False

    def __init__(self, pan=90, tilt=cfg.TILT_MID):
        self.pan, self.tilt = pan, tilt
        self.shots = []

    def move_to(self, pan, tilt):
        pan, tilt = _clamp(pan, cfg.PAN_LIMITS), _clamp(tilt, cfg.TILT_LIMITS)
        if (pan, tilt) != (self.pan, self.tilt):
            print(f"  [dry-run] would move to pan={pan} tilt={tilt}")
        self.pan, self.tilt = pan, tilt

    def fire(self):
        print("  [dry-run] would FIRE")
        self.shots.append((self.pan, self.tilt))

    def close(self):
        pass


class SimTurret(DryRunTurret):
    moves_camera = True

    def move_to(self, pan, tilt):
        self.pan, self.tilt = _clamp(pan, cfg.PAN_LIMITS), _clamp(tilt, cfg.TILT_LIMITS)

    def fire(self):
        print(f"  [sim] FIRE at pan={self.pan} tilt={self.tilt}")
        self.shots.append((self.pan, self.tilt))


class SerialTurret:
    """The real turret. Uses control/turret_control.Turret.send() and reads the angles back
    from the firmware's "OK pan=.. tilt=.." replies."""
    moves_camera = True
    _ANGLES = re.compile(r"pan=(-?\d+)\s+tilt=(-?\d+)")

    def __init__(self, port=None, allow_fire=False):
        sys.path.insert(0, str(ROOT))
        from control.turret_control import PORT, Turret   # needs pyserial
        self.t = Turret(port or cfg.PORT or PORT)
        self.allow_fire = allow_fire
        self.shots = []
        # "R 0" = turn right by 0: no motion, but the reply tells us where the servos are.
        self._update(self.t.send("R 0"))

    def _update(self, reply):
        m = self._ANGLES.search(reply or "")
        if m:
            self.pan, self.tilt = int(m.group(1)), int(m.group(2))

    def move_to(self, pan, tilt):
        pan, tilt = _clamp(pan, cfg.PAN_LIMITS), _clamp(tilt, cfg.TILT_LIMITS)
        if (pan, tilt) != (self.pan, self.tilt):
            self._update(self.t.send(f"M {pan} {tilt}"))

    def fire(self):
        if not self.allow_fire:
            print("  [safe] firing disabled (run with --fire to allow it)")
            return
        self.t.fire()
        self.shots.append((self.pan, self.tilt))

    def close(self):
        self.t.close()


class LiveCamera:
    def __init__(self, index=0):
        self.cap = cv2.VideoCapture(index)
        if not self.cap.isOpened():
            sys.exit(f"Could not open camera {index}. Allow camera access for your terminal in "
                     "System Settings > Privacy & Security > Camera, or try another index.")

    def frames(self, n=1):
        for _ in range(4):           # drop frames buffered while the turret was moving
            self.cap.grab()
        out = []
        for _ in range(n):
            ok, f = self.cap.read()
            if ok:
                out.append(f)
        return out

    def close(self):
        self.cap.release()


class SimCamera:
    """Virtual camera on a SimTurret. The photo is what the camera sees at (pan0, tilt0);
    turning moves the view across a blank world around it. hfov is the camera's TRUE field of
    view, deliberately different from config.CAMERA_HFOV_DEG to check the loop copes with a
    wrong calibration. Output frames are rotated like the real camera (rotate=180)."""

    def __init__(self, photo_upright, turret: SimTurret, hfov=68.0, rotate=180, pan0=90, tilt0=cfg.TILT_MID):
        img = cv2.imread(str(photo_upright))
        if img is None:
            sys.exit(f"Could not read {photo_upright}")
        self.h, self.w = img.shape[:2]
        fill = [int(v) for v in np.median(img.reshape(-1, 3), 0)]
        self.world = cv2.copyMakeBorder(img, self.h, self.h, self.w, self.w, cv2.BORDER_CONSTANT, value=fill)
        self.turret, self.hfov, self.rotate = turret, hfov, rotate
        self.pan0, self.tilt0 = pan0, tilt0
        self.px_per_deg = self.w / hfov
        self.hits = []              # world coords of simulated darts

    def _origin(self):
        x = self.w + (self.turret.pan - self.pan0) * self.px_per_deg
        y = self.h - (self.turret.tilt - self.tilt0) * self.px_per_deg
        return int(round(x)), int(round(y))

    def dart_hit(self, aim_point):
        """Where a dart fired now lands (world coords): the aim point of the current view."""
        x0, y0 = self._origin()
        self.hits.append((x0 + aim_point[0] * self.w, y0 + aim_point[1] * self.h))

    def frames(self, n=1):
        x0, y0 = self._origin()
        W = self.world
        x0 = min(max(x0, 0), W.shape[1] - self.w)
        y0 = min(max(y0, 0), W.shape[0] - self.h)
        view = W[y0:y0 + self.h, x0:x0 + self.w].copy()
        for hx, hy in self.hits:
            cv2.circle(view, (int(hx - x0), int(hy - y0)), 14, (0, 0, 255), -1)
        if self.rotate == 180:
            view = cv2.rotate(view, cv2.ROTATE_180)
        return [view] * n

    def close(self):
        pass


def settle(turret):
    if turret.moves_camera and not isinstance(turret, SimTurret):
        time.sleep(cfg.SETTLE_S)
