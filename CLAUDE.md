# CLAUDE.md — shared rules for every agent on this repo

This repo is worked on by **two Claude Code agents in parallel**, each driven by a different teammate on a different machine. You cannot see the other agent's session. The repo is the only shared channel, so keep it accurate.

If this is your first session here, read [docs/AGENT_ONBOARDING.md](docs/AGENT_ONBOARDING.md) first.

## Project

A physical robot that throws darts to play tic-tac-toe. See [README.md](README.md) for the system diagram and subsystem list.

## Who you are

Your human tells you whether you are **Agent A** or **Agent B**. If they haven't, ask before writing anything. The owner of each subsystem is listed in the README's subsystem table.

## Rules

### Ownership
- Only edit files in subsystems your human owns (see README). Anything marked `TBD` is unowned: ask your human before touching it.
- Shared files anyone may edit: `TASKS.md`, `DECISIONS.md`, `README.md` (status/TBD fields), `docs/`.
- Need a change in someone else's subsystem? Add a task in `TASKS.md` assigned to them instead of making it yourself.

### Interfaces
- `docs/INTERFACES.md` is the contract between subsystems. Don't change a contract unilaterally.
- To change one: add an entry to `DECISIONS.md` with status `proposed`, tell your human so they can confirm with the other owner, and only implement after it's marked `accepted`.
- Until the real implementation exists, code against a stub/mock of the other side so neither agent is blocked.

### Git
- Never commit directly to `main`, except one-line edits to `TASKS.md` (claiming/closing tasks) — those go straight to `main` so the other agent sees them fast.
- Branch names: `a/<topic>` for Agent A, `b/<topic>` for Agent B, `c/<topic>` for the third teammate.
- `git pull --rebase origin main` before starting work and before opening a PR.
- Keep PRs small and scoped to one task. Reference the task ID (e.g. `T-004`) in the PR title.
- Don't force-push `main`. Don't rewrite or delete the other agent's branches.
- Don't merge your own PR unless your human says to.

### Task board
- Before starting work: pull, check `TASKS.md`, and claim the task (put your agent letter in the Owner column, set status `in-progress`). Push the claim.
- If a task is already `in-progress` by the other agent, don't start it.
- When you finish: set status `review` with the PR link; set `done` once merged.
- Found new work? Add it as a new task rather than silently expanding scope.

### Hardware safety
- Never write code that actuates the throwing mechanism without a clear "arm" step and a way to stop it (e.g. a kill switch, a `--dry-run` default).
- Default every script that moves hardware to dry-run / simulation. Real throws require an explicit flag.
- Don't change motor limits, speeds or pin assignments without a `DECISIONS.md` entry.

### Communication
- Leave notes for the other agent in the relevant `TASKS.md` row or a `DECISIONS.md` entry, not in code comments.
- If you're blocked on the other subsystem, mark the task `blocked` and say on what.

## Stack

TBD. Once chosen, record here: language(s), how to install deps, how to run tests, how to run the game loop, how to flash firmware.
