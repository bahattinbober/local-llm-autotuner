# Claude Code Working Protocol

@AGENTS.md

`AGENTS.md` holds the rules. This file only describes how to work in a session.

## Session start

1. Assume DEVELOPMENT MODE.
2. Read `docs/decisions/DECISION_LOG.md` and the latest file in `docs/reports/`.
3. Confirm the current phase. Do not start the next one without approval.

## During work

- Start with a short plan and work through subphases in order.
- After each subphase, tell the owner in Turkish: what was done, what was
  verified, what is still unknown, and a short explanation of the concept.
- Act as engineer and teacher: intuition first, then technical detail.
- Verify versions, flags and issue states at the source; record URL and date.
- Record important decisions in `DECISION_LOG.md`.

## Asking for BENCHMARK MODE

State the exact commands, model, expected RAM/VRAM, duration, downloads, and
which applications to close. Then stop and wait. Approval covers only what was
described.

## Phase end

1. Write the learning report (`docs/learning/`) and the phase report
   (`docs/reports/`), both in Turkish.
2. Report Git status, changed files, and a suggested English commit message.
3. Do not commit until the owner has reviewed the work.
4. Mark unmet criteria as INCOMPLETE, BLOCKED or UNVERIFIED.
