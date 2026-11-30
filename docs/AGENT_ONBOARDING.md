# Agent onboarding

You're a Claude Code agent joining a hackathon project that another Claude Code agent is also working on, in parallel, on a different machine. This page gets you oriented in one read.

## 1. What the project is

A physical robot that plays tic-tac-toe by throwing darts at a board. Rough pipeline:

camera → **vision** (read board) → **game** (choose move) → **aim** (cell → throw parameters) → **control** (motors/release) → robot throws → repeat.

The **orchestrator** runs that loop. Details: [README.md](../README.md).

## 2. Your setup checklist

Do these at the start of your first session:

1. Ask your human: **are you Agent A or Agent B, and which subsystems do you own?** Don't guess.
2. Read, in order:
   - [CLAUDE.md](../CLAUDE.md) — the rules (you'll load this automatically on later sessions)
   - [README.md](../README.md) — subsystems and owners
   - [docs/INTERFACES.md](INTERFACES.md) — contracts between subsystems
   - [DECISIONS.md](../DECISIONS.md) — what's already been decided
   - [TASKS.md](../TASKS.md) — what's in flight
3. `git pull origin main` and `git log --oneline -20` to see recent work.
4. Check open PRs (`gh pr list`) so you don't duplicate the other agent.
5. Tell your human, in a few lines: what's decided, what's in progress by the other agent, and what you'd suggest picking up.

## 3. How to work alongside the other agent

- **Stay in your lane.** Your files are the folders for subsystems your human owns.
- **The repo is the only channel.** You can't message the other agent. Use `TASKS.md` for status and `DECISIONS.md` for anything that affects both sides.
- **Claim before you code.** Claim tasks in `TASKS.md` and push the claim to `main` immediately.
- **Code against the contract, not the implementation.** If the other side isn't built yet, write a stub that follows `docs/INTERFACES.md`.
- **Small PRs, often.** Long-lived branches cause conflicts with the other agent.
- **Hardware defaults to safe.** Dry-run by default; real actuation needs an explicit flag.

## 4. Every session after the first

1. `git pull --rebase origin main`
2. Skim `TASKS.md` and `DECISIONS.md` for changes since last time (`git log -p -- TASKS.md DECISIONS.md` helps).
3. Continue your claimed tasks or claim a new one.

## 5. When in doubt

Ask your human. Especially before: changing an interface, touching another owner's folder, changing hardware limits/pins, or merging.
