# vision

Owner: **A** (see README).

Reads the tic-tac-toe board from a camera frame: finds the grid, then says whether each of the 9 cells is empty, X or O.

## Constraints
- **No color filtering** (DECISIONS.md D-003). Everything runs on grayscale. Piece color (blue/green) means nothing in the game.
- Camera is fixed for the whole game, roughly straight on, possibly a bit to the left or right.
- No darts to detect: Nerf darts fall off, and a human hangs the piece (D-004).

## Quick start

```bash
pip install -r vision/requirements.txt
python3 vision/live.py                 # live webcam with overlay (e = capture empty board, space = print board)
python3 vision/run_on_file.py vision/samples/board_full_01.jpg --expect OXOOXOXOX
```

From code:

```python
from vision.board_reader import BoardReader
reader = BoardReader()
reader.calibrate_empty(frame_of_empty_board)  # once at game start, before any piece is hung
state = reader.read(frame)
state.ok       # False if no grid was found
state.cells    # ['.', 'X', 'O', ...] row-major, index 0 = top-left as the camera sees it
state.unsure   # True where the reading is borderline -> re-capture or ask a human
```

## How it works

**Grid** (`grid.py`)
1. Grayscale → black-hat morphology highlights thin dark things on lighter surroundings (the tape on the wood) → Otsu threshold. The 4 tape strips cross, so the grid is one `#`-shaped blob. Tried at 4 kernel sizes so near and far boards both work.
2. Hough lines on each blob → try pairs of near-vertical + near-horizontal lines. Each line is re-fit to the centre of its tape strip. A candidate counts only if the tape actually runs between the intersections **and** keeps going past them toward the board edges.
3. The 4 inner intersections give a homography to a flat, straight-on board (cells = 1×1 units). Where each tape strip ends gives the real board edges. The outer rows/columns aren't the same size as the middle ones; the bottom row is ~25% taller.

**Cells** (`cells.py`)
- **X vs O:** oriented chamfer matching. Ideal X and O outlines are slid, scaled, stretched and rotated over each cell's edge map. A pose scores well when the outline lands on image edges *pointing the same way* (so horizontal wood grain can't fake a shape) and the piece's body lands on a smooth, edge-free area (real acrylic is smooth). Best of X and O wins.
- **Empty vs occupied:** with an empty-board reference (`calibrate_empty`), a cell is occupied if it changed a lot since then. That's the reliable path. Without a reference, a cell is empty if neither shape matches well (threshold `MIN_SCORE`), which is **not yet tested on real empty cells**.

We used template matching instead of a trained classifier because all the sample footage shows the same full board. There's no variety and no empty cells to train on. If we collect varied data later, a grayscale classifier can replace `score_cell` without changing anything else.

## Test results (2026-11-30)

| Data | Grid found | Cells correct |
|------|-----------|---------------|
| `webcam_01.mov`, every 5th frame (214 frames, camera moving) | 214/214 | 1925/1926 (99.9%) |
| `board_full_01.jpg` (phone) | 1/1 | 9/9 |

The one miss was flagged `unsure`. Speed on a laptop: grid ~0.14 s and cells ~0.4 s per frame.

**Not yet tested:** empty cells and partly filled boards (no footage yet), a different room or lighting, and the final camera position.

## Files
| File | What |
|------|------|
| `board_reader.py` | High-level API (`BoardReader`) |
| `grid.py` | Grid detection, homography, board edges |
| `cells.py` | Per-cell X / O / empty |
| `live.py` | Live webcam demo |
| `run_on_file.py` | Run on images/videos, with optional `--expect` accuracy check |
| `camera_test.py` | Bare camera feed test |
| `samples/` | Test images (videos are git-ignored) |

## Useful next data
Record with the real camera in its real spot: an **empty board**, then a few **partly filled** boards (1–5 pieces). With those we can test empty-cell detection properly.
