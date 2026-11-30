# Decision log

Record anything that affects more than one subsystem: interfaces, stack, hardware limits, pin assignments, coordinate systems, game rules.

**Status:** `proposed` → `accepted` or `rejected`. Don't implement a `proposed` change to a shared interface until it's `accepted` by the owners it affects.

Newest at the top. Copy the template.

---

<!-- TEMPLATE
## D-NNN: <short title>
- **Status:** proposed | accepted | rejected
- **Date:** YYYY-MM-DD
- **Proposed by:** A | B | C
- **Affects:** <subsystems>
- **Decision:** <what we're doing>
- **Why:** <reason, alternatives considered>
-->

## D-009: Vision tells the turret where to look
- **Status:** accepted
- **Date:** 2026-11-30
- **Proposed by:** A
- **Affects:** vision, orchestrator, aim, control
- **Decision:** `BoardState.guidance` gives `pan`/`tilt` (fraction of the frame, + = right/up in the upright view) on every read, including when the board is cut off or only partly visible. It's computed from the full grid when available, otherwise from visible tape fragments. The orchestrator turns by `pan × HFOV`, `tilt × VFOV` (after calibration), re-reads and repeats. On `source == "none"` it sweeps to search.
- **Why:** The camera is on the turret, and the board may start partly or fully out of view at an unknown distance.

## D-008: Vision must handle a moving, upside-down camera at an unknown distance
- **Status:** accepted
- **Date:** 2026-11-30
- **Proposed by:** A
- **Affects:** vision, orchestrator, aim
- **Decision:**
  - `BoardReader(rotate=180)` for the prototype camera, which is mounted upside down. Cell indices refer to the upright board.
  - No reuse of an old grid between frames (the camera moves). Frames are refused with a reason: `no grid`, `board not fully visible`, `too blurry`.
  - The orchestrator should read the board **with the turret stopped**, using `read_stable()` on ~5 frames.
  - Empty cells use per-shape thresholds fitted on real footage, so no empty-board reference is needed.
  - `Grid.cell_center(i)` and `Grid.board_width_px()` are provided for aiming and distance.
- **Why:** The camera is on the turret (D-007). We don't know the distance in advance and can't tune for it on the day. Tested working up to ~3× the test-video distance.

## D-007: Camera rides on the turret, just below the Nerf gun
- **Status:** accepted
- **Date:** 2026-11-30
- **Proposed by:** A
- **Affects:** vision, aim, control, hardware
- **Decision:** The platform holding the servo and Nerf gun can pan 360° and tilt some amount (range TBD, roughly enough to aim). The camera is mounted on the platform a bit below the gun, so it moves with it. The platform's distance from the board is unknown and may change.
  - Vision re-detects the grid every frame, so a moving camera is fine.
  - Proposed aiming: pan/tilt until the target cell's centre sits on a calibrated "aim point" in the image. Because the camera is below the barrel, that aim point shifts with distance (parallax), and dart drop also grows with distance. Distance can be estimated from the board's apparent size once we know its real size and the camera's focal length.
  - Calibration (camera focal length, camera-to-barrel offset, aim point vs distance) happens after the platform and gun are built.
- **Why:** Hardware design. Closed-loop aiming from the camera avoids needing to measure where the platform sits.

## D-006: Vision uses template matching, not a trained classifier (for now)
- **Status:** accepted
- **Date:** 2026-11-30
- **Proposed by:** A
- **Affects:** vision
- **Decision:** Cells are classified by oriented chamfer matching against ideal X/O outlines (grayscale edges), not by a trained classifier. Empty cells are detected by comparing against an empty-board reference captured at game start (`BoardReader.calibrate_empty`). Grid detection as in D-005, plus measuring the real board edges from where the tape ends.
- **Why:** All available footage shows the same full board, so there's not enough variety (and no empty cells) to train on. Matching needs no training data and scores 99.9% on the test video. Can be swapped for a classifier later behind the same `score_cell` function.

## D-005: Vision approach
- **Status:** accepted
- **Date:** 2026-11-30
- **Proposed by:** A
- **Affects:** vision
- **Decision:** Camera is fixed (same position/angle relative to the board for the whole game), roughly straight-on, possibly offset left/right. Pipeline: grayscale → find board quad (auto, or 4-corner click calibrated once at startup) → perspective-warp to square → locate the 4 tape lines via dark full-span stripes (cells are not equal size) → crop 9 cells → classify each crop `empty` / `X` / `O` with a small classifier trained on **grayscale** crops (HOG + SVM to start; tiny CNN if needed). Classical hole-detection kept as a fallback.
- **Why:** No color filtering allowed (D-003). Piece colors are meaningless. A grayscale classifier handles the hooks and screws without special cases, and training data is cheap (one photo = 9 labeled crops).

## D-004: Game workflow
- **Status:** accepted
- **Date:** 2026-11-30
- **Proposed by:** A
- **Affects:** all
- **Decision:** Each robot turn: vision reads the grid → game picks the best move → aim points the launcher at that cell → a servo presses the trigger of a Nerf blaster → if the dart hits the right cell, a human hangs the robot's piece there manually → the other player moves → repeat. Nerf darts don't stay on the board, so vision never has to detect darts. A human judges whether the dart hit the right cell.
- **Why:** Team-defined game rules.

## D-003: Agent A owns vision; no color filtering
- **Status:** accepted
- **Date:** 2026-11-30
- **Proposed by:** A
- **Affects:** vision, game, orchestrator
- **Decision:** Agent A's team owns `vision/`: detecting the tic-tac-toe grid and the X/O shapes in it. Detection must **not** use color filtering (no hue/color masks to separate marks or grid). Use shape/geometry-based methods instead.
- **Why:** Hackathon requirement. Pieces come in blue and green on purpose to discourage color filtering; **piece color has no meaning in the game.** Grid tape is always blue.

## D-002: Hardware platform
- **Status:** accepted
- **Date:** 2026-11-30
- **Proposed by:** A
- **Affects:** control, aim, hardware
- **Decision:** Arduino Nano driving a PCA9685 servo driver over I2C (SDA = A4, SCL = A5 on a classic Nano). Up to 3 servos on the PCA9685; not all may be used. PCA9685 channel assignments are open. External power is already handled.
- **Why:** Hardware we have.

## D-001: Two-agent workflow
- **Status:** accepted
- **Date:** 2026-11-30
- **Proposed by:** A
- **Affects:** all
- **Decision:** Subsystem ownership per agent; GitHub with per-agent branches (`a/`, `b/`, `c/`) and PRs into `main`; `TASKS.md` for claims, `DECISIONS.md` for cross-cutting choices, `docs/INTERFACES.md` for contracts.
- **Why:** Two Claude Code agents can't see each other's sessions, so the repo has to carry all coordination.
