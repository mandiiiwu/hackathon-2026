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
| T-011 | Orchestrator loop: use `state.guidance` to point the camera at the board, then `read_stable()` with the turret still | orchestrator | | todo | See D-008, D-009 |
