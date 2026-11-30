# vision

Owner: **A** (see README).

Reads the tic-tac-toe board from a camera frame: finds the grid, then says whether each of the 9 cells is empty, X or O.

## Constraints
- **No color filtering** (DECISIONS.md D-003). Everything runs on grayscale. Piece color (blue/green) means nothing in the game.
- The camera rides on the turret just below the Nerf gun (D-007). It moves, and the prototype is mounted **upside down** (`rotate=180`).
- The platform's distance from the board is unknown and can't be tuned for on the day: everything must work automatically across distances.
- No darts to detect: Nerf darts fall off, and a human hangs the piece (D-004).

## Quick start

```bash
pip install -r vision/requirements.txt
python3 vision/live.py 0 --rotate 180   # live webcam (prototype camera is upside down). p = switch our side X/O, space = print board
python3 vision/run_on_file.py vision/samples/webcam_03.mov --rotate 180 --expect XO.XOX.X. --guide
```

From code (the orchestrator should do this **with the turret stopped**):

```python
from vision.board_reader import BoardReader
reader = BoardReader(rotate=180)              # prototype camera is mounted upside down
frames = [grab() for _ in range(5)]           # ~0.5 s of frames, turret still
state = reader.read_stable(frames)            # or reader.read(frame) for a single frame
state.ok       # False -> state.reason: "no grid" / "board not fully visible" / "too blurry"
state.cells    # ['.', 'X', 'O', ...] row-major, index 0 = top-left of the upright board
state.unsure   # True where the reading is borderline -> re-capture
state.guidance                # where to turn for a better view: .pan, .tilt, .hint ("pan left, tilt up")
state.grid.cell_center(i)     # pixel to aim at (in the rotated/upright frame)
state.grid.board_width_px()   # for distance estimate once calibrated (T-010)
```

`calibrate_empty(frame)` (empty board photo at game start) is optional. The shape-only empty detection is now tuned on real empty cells.

## How it works

**Grid** (`grid.py`)
1. Grayscale → black-hat morphology highlights thin dark things on lighter surroundings (the tape on the wood) → Otsu threshold. The 4 tape strips cross, so the grid is one `#`-shaped blob. Tried at 5 kernel sizes, plus a full-resolution second pass if nothing is found, so near and far boards both work.
2. Hough lines on each blob → try pairs of near-vertical + near-horizontal lines. Each line is re-fit to the centre of its tape strip. A candidate counts only if the tape actually runs between the intersections **and** keeps going past them toward the board edges.
3. The 4 inner intersections give a homography to a flat, straight-on board (cells = 1×1 units). Where each tape strip ends gives the real board edges. The outer rows/columns aren't the same size as the middle ones; the bottom row is ~25% taller.

**Cells** (`cells.py`)
- **X vs O:** oriented chamfer matching. Ideal X and O outlines are slid, scaled, stretched and rotated over each cell's edge map. A pose scores well when the outline lands on image edges *pointing the same way* (so horizontal wood grain can't fake a shape) and the piece's body lands on a smooth, edge-free area (real acrylic is smooth). Best of X and O wins.
- **Empty vs occupied:** each shape has its own threshold, fitted on the 4 empty cells in the test videos. Empty wood can partly match the O outline (grain, cracks: scores up to ~0.45) but almost never the X (<0.30), so `MIN_SCORE_X = 0.30` and `MIN_SCORE_O = 0.45`. Optionally, with an empty-board reference (`calibrate_empty`), a cell counts as occupied when it changed a lot since then.

**Refusing bad frames** (`board_reader.py`)
- No grid, or a grid whose tape doesn't continue to the board edges or isn't darker than the wood beside it (this rejects printed lines on boxes and cable clutter).
- Board not fully inside the image.
- Too blurry: sharpness is measured in the blurriest direction, because a turning turret smears sideways. Slightly blurry frames are read but marked all-unsure.
- `read_stable` combines several frames and only trusts cells they agree on. That also catches motion "ghosting", which looks sharp in a single frame.

**Best move** (`move_advisor.py`): `best_move(state.cells, me="X")` returns the cell to play. It reuses `winner`/`terminal`/`actions`/`utility` from `game/tictactoe.py` (teammate's code), but takes our side as input instead of guessing whose turn it is from piece counts. It prefers immediate wins and blocks. In `live.py`, a green dot marks the move; it's hollow if any cell reading is unsure. Press `p` to switch between X and O.

**Camera guidance** (`guidance.py`): every read also says where the turret should move.
- `pan` > 0 = turn right, `tilt` > 0 = tilt up, as a fraction of the frame (0.5 = half a frame). In degrees: `pan × horizontal FOV`, after calibration. These are estimates: move, re-read, repeat.
- **Grid found** (fully visible or partly outside the frame): we know where the whole board is, so the hint centres it. `too_close` is set if the board is bigger than the frame.
- **No full grid:** looks for fragments of tape, meaning dark strips with similar light wood on both sides that cross at right angles in a `+` with wood in the corners. Crossing segments are grouped and the biggest group is kept. Wherever that tape runs off the frame edge, the rest of the board is that way.
- **Too blurry:** `hold still`. **Nothing board-like:** `board not found`. The orchestrator should then sweep (scan pan/tilt) until something shows up.
- Tested:
  - Simulated pans (crops with the board partly out of view): right direction **80/80**.
  - Crops with no board at all: **0/29** false hints.
  - Real cut-off frames from the videos: right direction **12/16**; the other 4 (a sliver of board, or heavy blur) say "board not found".

We used template matching instead of a trained classifier because the footage so far covers only 2 board layouts, too little variety to train on safely. If we collect varied data later, a grayscale classifier can replace `score_cell` without changing anything else.

## Test results (2026-11-30)

Test footage: `webcam_01` (full board, camera upright), `webcam_02..04` (board `XO.XOX.X.`, 4 empty cells, prototype camera upside down, moving, different distances). Every 10th frame:

| Mode | Board read | Cells correct | Wrong *and* not flagged unsure |
|------|-----------|---------------|------|
| Single frame `read()` | 191 / 322 frames | 1689 / 1719 (98.3%) | 8 |
| 5-frame burst `read_stable()` | 69 / 107 bursts | 617 / 621 (99.4%) | 1 |
| Phone photo | 1 / 1 | 9 / 9 | 0 |

Frames that weren't read are correctly refused: the board is cut off by the image edge, not in view, or the camera was moving. Almost all errors are in frames where the camera was swinging. Motion causes blur or a "ghost" double image, so **read only with the turret still**, ideally with `read_stable`.

**Distance** (simulated by shrinking sharp frames; 1.0 = the distance in the videos):

| Board size vs videos | 1.0 | 0.5 | 0.4 | 0.33 | 0.25 |
|---|---|---|---|---|---|
| Fully correct | 9/9 | 9/9 | 9/9 | 7/9 | 3/9 |

So the board can be up to roughly **3× farther** than in the test videos. At that point each cell is only ~40 px wide.

Speed: ~0.5–0.7 s per frame on a laptop.

**Not yet tested:** a board with the camera much closer than the videos, other rooms or lighting, and the final camera.

## Files
| File | What |
|------|------|
| `board_reader.py` | High-level API (`BoardReader`) |
| `grid.py` | Grid detection, homography, board edges |
| `cells.py` | Per-cell X / O / empty |
| `guidance.py` | Where to move the camera for a better view |
| `move_advisor.py` | Our best next move (green dot in `live.py`), using the rules in `game/tictactoe.py` |
| `live.py` | Live webcam demo |
| `run_on_file.py` | Run on images/videos, with optional `--expect` accuracy check |
| `camera_test.py` | Bare camera feed test |
| `samples/` | Test images (videos are git-ignored) |

## Useful next data
- A fully **empty** board, and different partly filled layouts (so far only one layout has empty cells).
- The board **closer** than in the videos, and as **far** as the platform might be.
- The real camera, still (turret stopped), at a few angles.
