# orchestrator

Owner: TBD (first draft by A, T-011). It wires together:
- **vision**: `vision/board_reader.py`, `vision/guidance.py`
- **game**: `vision/move_advisor.py` on top of `game/tictactoe.py`
- **control**: `control/turret_control.py` + `control/turret.ino` (teammate's code, used unchanged)

## Run (from the repo root)

```bash
python3 -m orchestrator.play --sim --me O                     # no hardware at all: simulated camera + turret
python3 -m orchestrator.play --camera 0 --me X                # real camera, turret DRY-RUN (prints moves)
python3 -m orchestrator.play --camera 0 --move --me X         # turret pans/tilts for real, never fires
python3 -m orchestrator.play --camera 0 --move --fire --me X  # can fire: type ARM, then press f for each shot
```

Also: `--first me|them` (who moved first; decides whose turn it is), `--port /dev/cu...`, `--turns N`, `--rotate 0` for an upright camera.

Window keys: `q`/Esc stop (nothing more is sent), `x` disarm, `f` fire when asked, space = read now / skip.

**Safety:** dry-run by default. Moving needs `--move`. Firing needs `--move --fire`, typing `ARM`, and a key press per shot. Servo power is still the real kill switch.

## The loop

1. **Find the board.** Read a frame. If the board isn't fully in view and centred, turn by the vision guidance (`pan`/`tilt` as a fraction of the frame, converted to degrees using `CAMERA_HFOV_DEG`). If there's no sign of the board, step through `SWEEP` angles.
2. **Read** with `read_stable()` (5 frames, turret still). If any cell is unsure, shift by about 1° and read again. After 3 unclear rounds, wait for a human (press space).
3. **Decide.** `best_move(cells, me)`. Game over: stop. Not our turn: wait.
4. **Aim** (visual servoing). Find the target cell's centre in the image, turn so it moves onto `AIM_POINT` (where the dart lands), re-check, and repeat until it's within `AIM_TOL`. Because it re-measures every step, a wrong FOV guess only costs extra steps.
5. **Fire.** In dry-run and sim mode the shot is only printed.
6. **Wait** until the board changes and it's our turn again (a human hangs our piece, then the opponent moves).

## Calibration

Dart aim vs distance: **[CALIBRATION.md](CALIBRATION.md)** (`python3 -m orchestrator.calibrate`). Once fitted, `play.py` uses `calibration/aim_model.json` in place of `AIM_POINT`.

Other settings in `config.py` (T-010):

| Setting | Now | How to measure |
|---|---|---|
| `AIM_POINT` | centre of the image (guess) | Fire at the board and note where the dart hits in the upright image. The camera sits below the barrel, so it's probably above the centre, and it may depend on distance. |
| `CAMERA_HFOV_DEG` | 60 (guess) | Pan by 10° and see how far the board moves in the image. |
| `PAN_SIGN` / `TILT_SIGN` | +1 | If the loop turns away from the board, flip the sign. |
| `SETTLE_S` | 0.6 s | Raise it if reads after a move come out blurry. |

## Simulator

`--sim` puts `vision/samples/board_partial_01.jpg` (board `XO.XOX.X.`) in a bigger blank world. The simulated turret's angles pick which part the camera sees, and the frames come out upside down like the prototype camera. The simulated FOV (68°) is deliberately different from the config (60°).

Results (2026-11-30):
- Started from 5 angles, including one with the board fully out of view: each time it found the board, read it, chose cell 6 (the block) and aimed in 2 steps.
- The simulated dart landed 27 px from the cell centre, with cells 255 px wide. Most of the error comes from the firmware taking whole degrees.
