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

## D-001: Two-agent workflow
- **Status:** accepted
- **Date:** 2026-11-30
- **Proposed by:** A
- **Affects:** all
- **Decision:** Subsystem ownership per agent; GitHub with per-agent branches (`a/`, `b/`, `c/`) and PRs into `main`; `TASKS.md` for claims, `DECISIONS.md` for cross-cutting choices, `docs/INTERFACES.md` for contracts.
- **Why:** Two Claude Code agents can't see each other's sessions, so the repo has to carry all coordination.
