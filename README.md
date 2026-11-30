# Dart-Throwing Tic-Tac-Toe Robot

A physical robot that plays tic-tac-toe by throwing darts at a board.

> **Status:** setup. Stack, hardware and subsystem ownership are not decided yet.
> Fill in the `TBD` items as they get decided, and log each decision in [DECISIONS.md](DECISIONS.md).

## Team

3 people. Two of them run their own Claude Code agent on separate machines.

| Person | Role / subsystem | Uses Claude Code? | Branch prefix |
|--------|------------------|-------------------|---------------|
| TBD    | TBD              | yes (Agent A)     | `a/`          |
| TBD    | TBD              | yes (Agent B)     | `b/`          |
| TBD    | TBD              | no                | `c/`          |

## How the system fits together (draft)

```
 camera ──► [vision] ──board state──► [game] ──target cell──► [aim] ──throw params──► [control] ──► robot
                                         ▲                                                  │
                                         └──────────── [orchestrator] (game loop) ◄─────────┘
```

| Subsystem      | Folder          | Job                                                   | Owner |
|----------------|-----------------|-------------------------------------------------------|-------|
| Vision         | `vision/`       | Read the board: find the grid and the X/O shapes (no color filtering) | A     |
| Game           | `game/`         | Pick the next move (tic-tac-toe logic)                | TBD   |
| Aim            | `aim/`          | Turn a target cell into throw parameters (calibration) | TBD   |
| Control        | `control/`      | Motors, release mechanism, firmware                   | TBD   |
| Orchestrator   | `orchestrator/` | Runs the game loop and wires the subsystems together  | TBD   |
| Hardware       | `hardware/`     | CAD, wiring diagrams, bill of materials               | TBD   |

## Hardware (known so far)

- **Microcontroller:** Arduino Nano
- **Servo driver:** PCA9685 (16-channel, I2C), connected to the Nano over SDA/SCL
  - On a classic Nano (ATmega328P) I2C is fixed: **SDA = A4, SCL = A5**
  - PCA9685 default I2C address is `0x40`; hobby servos run at ~50 Hz
- **Servos:** 3 available on the driver; we may not use all 3. Channel assignments not decided yet.
- **Power:** external power is handled already. Don't change it.
- **Turret:** the servo and Nerf gun sit on a platform that pans 360° and tilts (range TBD). A servo presses the trigger.
- **Camera:** mounted on the platform just below the gun, so it moves with it (D-007). Connected to the laptop, like the Nano.

The contracts between subsystems live in [docs/INTERFACES.md](docs/INTERFACES.md). Change them only via a logged decision.

## Coordination files

| File | What it's for |
|------|---------------|
| [CLAUDE.md](CLAUDE.md) | Rules both Claude Code agents load automatically |
| [docs/AGENT_ONBOARDING.md](docs/AGENT_ONBOARDING.md) | First-session guide for the second agent (and any new agent) |
| [TASKS.md](TASKS.md) | Shared task board: claim before you start, close when merged |
| [DECISIONS.md](DECISIONS.md) | Log of design and interface decisions |
| [docs/INTERFACES.md](docs/INTERFACES.md) | Data contracts between subsystems |

## Git workflow (short version)

1. `git pull origin main`
2. Claim a task in `TASKS.md` (commit + push that claim to `main` right away, it's a one-line change).
3. Branch: `a/<short-name>` or `b/<short-name>`.
4. Small PRs into `main`. Rebase on `main` before opening.
5. Don't edit another subsystem's folder without asking its owner.

Full rules are in [CLAUDE.md](CLAUDE.md).

## Setup

TBD once the stack is chosen (language, dependencies, how to flash firmware, how to run the game loop).
