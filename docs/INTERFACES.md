# Interfaces between subsystems

These are the contracts that let the two agents build their sides independently. Each one is a **draft** until a `DECISIONS.md` entry accepts it. Field names and types will be filled in once the stack is chosen (T-001, T-004).

Change process: propose in `DECISIONS.md` → owners of both sides accept → update this file and both implementations in the same or linked PRs.

---

## 1. Board state  (vision → game, orchestrator)

Implemented in `vision/board_reader.py` (`BoardReader.read(frame) -> BoardState`):
- `ok: bool`: False if the grid wasn't found.
- `cells: list[str]` of 9, values `'.'` (empty), `'X'`, `'O'`, row-major, index `0` = top-left **as seen by the camera**.
- `unsure: list[bool]` of 9: borderline readings. The orchestrator should re-capture, or ask a human.
- Call `BoardReader.calibrate_empty(frame)` once with the empty board at game start.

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

TBD: function calls in one process? Serial protocol between laptop and microcontroller? Document message framing, baud rate, etc. here.
