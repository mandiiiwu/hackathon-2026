# Task board

Shared between both agents and all teammates. **Pull before editing, push right after.**

- **Status:** `todo` → `in-progress` → `review` (PR open) → `done` (merged). Also `blocked` (say on what).
- **Owner:** `A`, `B`, `C`, or blank if unclaimed.
- Claiming or closing a task is the one edit allowed straight to `main`.
- New task? Take the next ID.

| ID    | Task | Subsystem | Owner | Status | Notes / PR |
|-------|------|-----------|-------|--------|------------|
| T-001 | Choose stack (language, compute board, microcontroller) | all | | todo | Log in DECISIONS.md |
| T-002 | Assign subsystem owners in README | all | | todo | |
| T-003 | Create GitHub repo, push, protect `main` | all | | todo | |
| T-004 | Fill in first versions of the contracts in docs/INTERFACES.md | all | | todo | Needs T-001 |
| T-005 | Decide board layout and how cells are marked (X/O) | vision, game | | todo | |
| T-006 | Vision: grid detection + X/O/empty reader (grayscale) | vision | A | review | `vision/`, branch `a/vision` |
| T-007 | Record test footage with the real camera: empty board + partly filled boards | vision | A | todo | Needed to verify empty-cell detection |
| T-008 | Record more footage: different distances, panning/tilting, off-angle views, empty + partly filled boards | vision | A | in-progress | webcam_02..04 received; still need fully empty board, other layouts, closer/farther |
| T-009 | Measure board size (cm) and the platform's max distance from the board | hardware | | todo | Needed for distance estimate |
| T-010 | Calibrate camera (focal length) and camera-to-barrel aim point vs distance | aim, vision | | todo | After platform + gun are built (D-007) |
| T-011 | Orchestrator loop: use `state.guidance` to point the camera at the board, then `read_stable()` with the turret still | orchestrator | A | review | First draft on `a/vision`: `orchestrator/play.py` (dry-run default, `--sim` for no hardware). Uses `control/turret_control.py` unchanged. Owner of orchestrator/ still TBD |
| T-012 | game: `tictactoe.player()` assumes X always moves first (it infers the turn from piece counts). Decide who moves first in our game; `vision/move_advisor.py` passes our side explicitly for now | game | | todo | Note from A |
| T-013 | control: `PAN_MAX` is now 360, but pan past 180 doesn't work yet: `writeAngle()` still caps every servo at 180, and `saveAngles()` stores pan in one EEPROM byte (max 255), so after a reset (opening the serial port) the Nano would think pan is somewhere else. Is pan a continuous-rotation servo? | control | | todo | Note from A: orchestrator keeps pan at 0..180 and tilt at 45..80 (matches turret.ino) in `orchestrator/config.py` until this is settled |
| T-014 | control: small fixes in `turret_control.py`: the `RuntimeError` text says `turret_arduino.ino` (file is `turret.ino`); `pan()/move()/fire()` drop the `OK pan=.. tilt=..` reply (orchestrator calls `send()` directly to read angles back) | control | | todo | Note from A |
| T-015 | control: fill in the channel map in `control/README.md` (from turret.ino: 0 = trigger, 1 = pan, 2 = tilt) and log it in DECISIONS.md (CLAUDE.md: pin/limit changes need an entry) | control | | todo | Note from A |
| T-016 | Calibrate dart aim vs distance (1-3 m) with `python3 -m orchestrator.calibrate` (rounds of ~5 shots, any station, any order; guide: orchestrator/CALIBRATION.md). Also check `CAMERA_HFOV_DEG`, `PAN_SIGN`/`TILT_SIGN`, `SETTLE_S` in config.py | orchestrator, aim | | todo | Part of T-010. Commit the round files in orchestrator/calibration/rounds/ |
