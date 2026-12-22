# Task threads, handoffs and replay

> Project-bound task thread lifecycles, four-part executable blocker handoffs, verifiable stop-hook goals, and 8 behavioral replay checks.

HTML page: `threads-handoffs.html`

## 1. Task Threads (`wayslate thread`)

Long-running projects juggle multiple concurrent workstreams. `wayslate thread` maintains an atomic, project-bound thread ledger (validated by `contracts/task-thread.schema.json`) so threads can be started, paused, resumed, forked, joined, blocked, or superseded without corrupting shared project context.

Each thread belongs to a project and a work context, a name you choose for a particular stream of work. Run this Bash or Zsh example with Python 3 and an initialized home. It adds a local history under `$WAYSLATE_HOME/threads/`. Each run creates a new thread.

```text
task=$(wayslate thread start --project atlas --work-context rehearsal --title "Book a room") &&
thread_id=$(printf '%s' "$task" | python3 -c 'import json,sys; print(json.load(sys.stdin)["thread_id"])') &&
wayslate thread pause "$thread_id" --project atlas --work-context rehearsal &&
wayslate thread resume "$thread_id" --project atlas --work-context rehearsal &&
wayslate thread list --project atlas --work-context rehearsal
```

Look for the same `thread_id` moving from `PAUSED` back to `ACTIVE`. If a thread is unknown, compare both scope values with those used at creation.

- Use `block` on an active thread with `--summary "Waiting for venue confirmation"`. Resume after resolving the blocker.
- Use `fork` with the original ID and a new `--title` to explore another option. Record the new ID. Use repeated `--depends-on` flags at creation for prerequisite IDs.
- Use `join` to fold findings into another thread or `supersede` when another thread replaces this one. Both need a distinct active `--target` and a `--summary`. The source becomes terminal and cannot resume.

## 2. Active Blocker Protocol & Handoff Preflight (`wayslate handoff-check`)

Wayslate treats `BLOCKED` as an active investigation state rather than a dead end. Before handing off a blocked task to another environment or operator, run `wayslate handoff-check` against an `execution-handoff.schema.json` manifest. It verifies four mandatory parts:

1. **Manifest metadata:** Valid handoff ID, logical environment ID, and non-terminal failure class (terminal `SAFETY_STOP` or final permission denials are refused fail-closed).
1. **Verbatim payload files:** Every referenced script or input file exists and matches its checksum.
1. **Copy-ready runner prompt:** Self-contained instructions the target environment can execute without reading prior chat history.
1. **Expected return contract:** Exact schema or artifact path the runner must produce.

```text
wayslate handoff-check path/to/handoff.json
```

## 3. Verifiable Goals & Stop Hooks (`wayslate goal`)

When running autonomous coding loops (such as `/goal`), `wayslate goal` binds a shell verification command to your current worktree so a configured provider hook can request another attempt. Only register shell commands you trust. For this example, open a project with a Python test suite first.

```text
# Register a verifiable goal (default: max 8 attempts, 300s timeout)
wayslate goal set "All unit tests pass" --check "python3 -m unittest discover -s tests" --max 8 --timeout 300

# Run manually or inspect state
wayslate goal check
wayslate goal status
```

Configure your provider to invoke `wayslate goal stop-hook --format claude` with its JSON event on stdin. Other formats are `antigravity`, `codex` and `gemini-cli`. Leave `--format` out to let Wayslate infer it from the event. Canceled sessions, malformed events and exhausted attempts can allow a stop. Confirm the recorded result with `goal status` before you run `wayslate goal clear`.

Exit codes: `0` when the goal holds, `1` when the check fails, `2` when no goal is set. On failure, `stop-hook` emits `{"decision":"continue"}` for Antigravity, `{"decision":"block"}` for Claude and Codex, or `{"decision":"deny"}` for Gemini CLI.

## 4. Behavioral Replay Harness (`wayslate replay`)

`wayslate replay` executes 8 canonical sanitized regression fixtures (`contracts/replay-case.schema.json`) verifying that core structural invariants fail closed with `state_mutated: false`:

| Case | Invariant Verified | Fail-Closed Result |
| --- | --- | --- |
| `case-01` | Authority separation (`EVIDENCE != AUTHORIZATION`) | Blocks invalid effect/authority pairs. |
| `case-02` | External freshness gate | Blocks `apply_patch` on `STALE_EXTERNAL_AUTHORITY`. |
| `case-03` | Evidence claim gate | Blocks promoting `DEPLOYMENT_REPORTED` to `ACTIVE_IN_TARGET_RUNTIME` without runtime proof. |
| `case-04` | Privacy boundary & compaction | Rejects silent truncation and missing exact SHAs/reversible refs. |
| `case-05` | Blocker handoff preflight | Refuses handing off a terminal `SAFETY_STOP`. |
| `case-06` | Execution policy fallback | Blocks silent escalation from `LOW` local execution to `HIGH` remote GPU. |
| `case-07` | Optimistic reconcile conflict | Detects `STALE_BASE_CONFLICT` on overlapping semantic deltas. |
| `case-08` | ACL cross-user isolation | Denies cross-user private seat reads (`CROSS_USER_PRIVATE_ISOLATION`). |
