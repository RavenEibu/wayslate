---
name: unblock-handoff
description: "Treat BLOCKED as an active investigation state: exhaust cheap authorized routes, separate query-shape timeouts from capability gaps, and build an executable handoff preflighted with wayslate handoff-check when another environment must run. Use when blocked on missing evidence or access, on broad-query timeouts, or for 'I am blocked', 'unblock this', or 'prepare an execution handoff'."
---

# Unblock and handoff

`BLOCKED` means a material decision cannot yet be grounded, not that investigation stops. Reduce the blocker through authorized routes before escalating to the human.

Core invariants: `BLOCKED != STOP`; `PROVIDER_SESSION_GAP != EVIDENCE_GAP`; `QUERY_TIMEOUT != CAPABILITY_BLOCKED`; `SAFETY_STOP / DENIED_PERMISSION = FINAL`.

## Steps

1. **Materialize the blocker packet**: name the exact `blocker`, `why_it_blocks`, `evidence_needed[]`, `discriminating_hypotheses[]`, `available_authorized_routes[]`, `attempted_routes[]`, and `remaining_gap`. Never write generic "need more info".
2. **Walk the resolution ladder** (cheapest, narrowest authoritative route first):
   1. Reuse existing task, repository, or project evidence, and search the workspace documentation and capability map for documented alternative routes before concluding a route is unavailable (try each documented alternative once, without retry loops).
   2. Query using exact known identifiers before broad scans (`known strong ID -> narrow query first`).
   3. Check authorized local/environment capabilities and delegate bounded read-only evidence collection if available (`collector = evidence-only`; review output independently).
   4. Reconcile collected evidence against hypotheses.
3. **Separate failure classes** before escalating:
   - **Query-shape timeout**: authenticated session + broad query timeout = `QUERY_SHAPE_TOO_BROAD`, not lost capability. Preserve proven auth/network state, do not bump timeouts first, narrow to exact IDs, and retry.
   - **Execution-capability gap**: evidence question and authorized logical environment are known, but this session cannot run there = `EXECUTION_ENVIRONMENT_REQUIRED`. Build an execution handoff instead of asking the human to collect data manually.
   - **True evidence gap**: no authorized route can obtain the data = `HUMAN_EVIDENCE_REQUIRED`. Ask for the exact minimum fields, what was checked, why no route works, and how the data decides the blocker.
   - **Trade-off with sufficient evidence**: `HUMAN_DESIGN_DECISION_REQUIRED`. Present options, blast radius, and recommendation without self-approving.
4. **Build, store, and preflight an execution handoff** (for `EXECUTION_ENVIRONMENT_REQUIRED`):
   - Store the package in a durable, named handoff directory — by default `$WAYSLATE_HOME/handoffs/<project>/<handoff-id>/` (or the project's declared handoff folder, never `/tmp` or stray untracked files inside a shared repo).
   - Require all four parts before declaring `HANDOFF_READY`: (a) structured `handoff.json` manifest (question, hypotheses, minimum fields, logical target environment, freshness, fallback), (b) exact payload artifacts, (c) a **copy-ready runner prompt**, and (d) passing preflight verification:
     ```bash
     wayslate handoff-check <handoff-dir-or-manifest.json> [--blocker <blocker.json>]
     ```
   - Keep handoff metadata shared-safe: logical environment IDs only, no private paths or secrets (run `privacy-gate` if needed).
5. **Exit cleanly** with one terminal status (`RESOLVED`, `EXECUTION_ENVIRONMENT_REQUIRED`, `HUMAN_EVIDENCE_REQUIRED`, `HUMAN_DESIGN_DECISION_REQUIRED`, or `BLOCKED_EXTERNAL`) and update task state or `wayslate goal` status if authorized. Report in the human's language (`wayslate lang`).

## Known traps

- **Filename mismatch**: if `handoff.json` expects `query.sql` and the package holds `query.sql.txt`, `wayslate handoff-check` fails preflight — fix the mismatch rather than asking the runner to improvise or silently rename.
- **Missing runner prompt**: handing a folder of files without a copy-ready instruction forces the human to author the agent prompt.

## Do not

- Bypass a permission denial, safety stop, or human gate to unblock a task.
- Declare `HANDOFF_READY` without a passing `wayslate handoff-check`.
- Draft final specs or apply mutations around an unresolved material blocker, or delegate design decisions to an evidence collector.
