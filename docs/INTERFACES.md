# Interfaces between subsystems

These are the contracts that let the two agents build their sides independently. Each one is a **draft** until a `DECISIONS.md` entry accepts it. Field names and types will be filled in once the stack is chosen (T-001, T-004).

Change process: propose in `DECISIONS.md` → owners of both sides accept → update this file and both implementations in the same or linked PRs.

---

## 1. Board state  (vision → game, orchestrator)

Draft:
- 3×3 grid, cells indexed `0..8`, row-major, `0` = top-left as seen **from the robot**.
- Each cell: `empty`, `X`, or `O`.
- Plus a confidence or "unsure" flag so the orchestrator can re-capture.

Open questions: which side is the robot? How are X and O physically marked (dart colors? two dart types?)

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
