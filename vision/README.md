# vision

Owner: **A** (see README).

Job: find the tic-tac-toe grid in the camera image and classify each of the 9 cells as `X`, `O` or empty.

## Constraints
- **No color filtering** (DECISIONS.md D-003). Work in grayscale. Piece color (blue/green) means nothing in the game.
- Camera is fixed for the whole game and looks at the board roughly straight on, possibly a bit to the left or right.
- No darts to detect: Nerf darts fall off, and a human hangs the piece (D-004).

## The board
- Light pine board; the grid is 4 strips of navy tape. Cells are **not** equal size.
- Pieces are thick acrylic X and O shapes, hung on a screw in each cell by a **hook tab with a small hole** at the top. The empty cells still have the screw.
- Sample photo: `samples/board_full_01.jpg`

## Planned pipeline (D-005)
1. Grayscale → find board quad (auto, or click 4 corners once at startup)
2. Perspective-warp to a square
3. Find the 4 tape lines as dark stripes spanning the full board → 9 cell rectangles
4. Classify each cell crop `empty` / `X` / `O` with a small grayscale classifier (HOG + SVM first, tiny CNN if needed)
5. Output board state (docs/INTERFACES.md §1)
