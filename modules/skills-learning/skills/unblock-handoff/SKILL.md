---
name: unblock-handoff
description: Get past a blocker. Try the cheap authorized routes first, tell a too-broad query from missing access, and prepare a package that another environment can run. Use when blocked on missing evidence or access, after a query timeout, or for "I am blocked" or "unblock this".
---

# Unblock and handoff

`BLOCKED` means a material decision cannot yet be grounded, not that investigation stops. Reduce the blocker through authorized routes before escalating to the human.

Core invariants: `BLOCKED != STOP`; `PROVIDER_SESSION_GAP != EVIDENCE_GAP`; `QUERY_TIMEOUT != CAPABILITY_BLOCKED`; `SAFETY_STOP / DENIED_PERMISSION = FINAL`.

**No tools in this chat?** Say so in one line, work from what the user pasted, and give the exact command for anything that must be run or looked up. Report a result only after you saw its output.

## Steps

1. **Name the blocker**: what is blocked, why, which evidence would settle it, which routes you tried and which are left. "Need more info" is not a blocker.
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
   - Put the payload files and one `handoff.json` in that folder. Use exactly these fields, with your own values:
     ```json
     {"version": 1, "handoff_id": "row-check-1", "failure_class": "EXECUTION_ENVIRONMENT_REQUIRED",
      "logical_environment_id": "staging-db", "payload_files": [{"filename": "query.sql"}],
      "runner_prompt": "Run query.sql in staging-db and return JSON with the field count. Change nothing.",
      "expected_return_contract": {"format": "json", "required_fields": ["count"]}}
     ```
   - The question, the hypotheses and the fallback go inside `runner_prompt`, which must work when copied on its own. `failure_class` is `EXECUTION_ENVIRONMENT_REQUIRED` or `HUMAN_EVIDENCE_REQUIRED`.
   - Declare `HANDOFF_READY` only after `wayslate handoff-check <handoff-dir>` exits 0.
   - Keep handoff metadata shared-safe: logical environment IDs only, no private paths or secrets (run `privacy-gate` if needed).
5. **Exit cleanly** with one terminal status (`RESOLVED`, `EXECUTION_ENVIRONMENT_REQUIRED`, `HUMAN_EVIDENCE_REQUIRED`, `HUMAN_DESIGN_DECISION_REQUIRED`, or `BLOCKED_EXTERNAL`) and update the task state if authorized. Report in the user's language.

## Known traps

- **Filename mismatch**: if `handoff.json` expects `query.sql` and the package holds `query.sql.txt`, `wayslate handoff-check` fails preflight — fix the mismatch rather than asking the runner to improvise or silently rename.
- **Missing runner prompt**: handing a folder of files without a copy-ready instruction forces the human to author the agent prompt.

## Do not

- Bypass a permission denial, safety stop, or human gate to unblock a task.
- Declare `HANDOFF_READY` without a passing `wayslate handoff-check`.
- Draft final specs or apply mutations around an unresolved material blocker, or delegate design decisions to an evidence collector.
