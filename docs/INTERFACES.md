# Interfaces between subsystems

These are the contracts that let the two agents build their sides independently. Each one is a **draft** until a `DECISIONS.md` entry accepts it. Field names and types will be filled in once the stack is chosen (T-001, T-004).

Change process: propose in `DECISIONS.md` → owners of both sides accept → update this file and both implementations in the same or linked PRs.

---

## 1. Board state  (vision → game, orchestrator)

Implemented in `vision/board_reader.py`: `BoardReader(rotate=180).read_stable(frames) -> BoardState` (or `.read(frame)`):
- `ok: bool`: False if the board can't be read. `reason` says why: `"no grid"`, `"board not fully visible"`, `"too blurry"`.
- `cells: list[str]` of 9, values `'.'` (empty), `'X'`, `'O'`, row-major, index `0` = top-left of the **upright** board as seen from the camera.
- `unsure: list[bool]` of 9: borderline readings. The orchestrator should re-capture, or ask a human.
- `guidance`: where the turret should move for a better view (always set, even when `ok` is False). `pan` (+ = right), `tilt` (+ = up) as a fraction of the frame; `hint` text; `source` = `grid` / `partial` / `blur` / `none`; `too_close`. With `source == "none"`, sweep to search.
- `grid.cell_center(i)`: image pixel of cell i's centre (in the rotated/upright frame), for aiming.
- `grid.board_width_px()`: apparent board width, for a distance estimate once calibrated.
- Optional: `BoardReader.calibrate_empty(frame)` with the empty board at game start.
- Read with the turret **stopped**.

Open question: if the camera and the robot see the board from different sides, someone needs to map indices. Assumed same side for now.

## 2. Move  (game → orchestrator → aim)

Draft:
- Target cell index `0..8`.
- Game also reports win / loss / draw / in-progress.

## 3. Throw command  (aim → control)

Draft:
- Whatever parameters the mechanism needs (e.g. pan angle, tilt angle, launch power/speed), in physical units.
- Must be in a range `control` declares as safe; `control` rejects anything outside it.

Open questions: depends entirely on the mechanism design.

## 4. Throw result  (control → orchestrator)

Draft:
- Success / fault, and any error message.
- Orchestrator then re-reads the board via vision to see where the dart actually landed.

## 5. Transport

Laptop ↔ Arduino Nano over USB serial, 115200 baud, one ASCII command per line (implemented in `control/turret.ino`, Python side `control/turret_control.py`):
- `P <deg>` pan, `T <deg>` tilt, `M <pan> <tilt>` both, `R/L/U/D <deg>` relative, `F` fire, `?` report.
- Replies: `OK pan=<deg> tilt=<deg>`, `OK fired`, `READY pan=.. tilt=..` (on boot or `?`), `ERR ...`.
- Angles: pan 0..180 (90 = centre, higher = right), tilt 45..135 (higher = up). Firmware clamps.
- PCA9685 channels: 0 = trigger, 1 = pan, 2 = tilt.
- Opening the port resets the Nano. It remembers its angles in EEPROM, so it doesn't move on reset.

Everything else runs in one Python process on the laptop (`orchestrator/play.py`).
