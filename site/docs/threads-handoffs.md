# Task threads, handoffs and replay

> Pause and resume tasks, hand blocked work to someone else, keep an agent working until a check passes, and test Wayslate's own safety rules.

- **For:** People with several tasks open, or with agents that run for a long time.
- **You get:** Commands to track a task, check a handoff and verify a goal.
- **You need:** The command line and an initialized home.

HTML page: `threads-handoffs.html`

## 1. Task threads (`wayslate thread`)

A project often has several tasks open at once. A **thread** is the record of one of them. You can start, pause, resume, split, join, block or replace it, and the shared context of the project stays as it was. Each record follows `contracts/task-thread.schema.json`.

Each thread belongs to a project and a work context, a name you choose for a particular stream of work. Run this Bash or Zsh example with Python 3 and an initialized home. It adds a local history under `$WAYSLATE_HOME/threads/`. Each run creates a new thread.

```text
task=$(wayslate thread start --project atlas --work-context rehearsal --title "Book a room") &&
thread_id=$(printf '%s' "$task" | python3 -c 'import json,sys; print(json.load(sys.stdin)["thread_id"])') &&
wayslate thread pause "$thread_id" --project atlas --work-context rehearsal &&
wayslate thread resume "$thread_id" --project atlas --work-context rehearsal &&
wayslate thread list --project atlas --work-context rehearsal
```

Look for the same `thread_id` moving from `PAUSED` back to `ACTIVE`. If a thread is unknown, compare the project and the work context with those you used to create it.

- Use `block` on an active thread with `--summary "Waiting for venue confirmation"`. Resume after resolving the blocker.
- Use `fork` with the original ID and a new `--title` to explore another option. Record the new ID. Use repeated `--depends-on` flags at creation for prerequisite IDs.
- Use `join` to fold findings into another thread or `supersede` when another thread replaces this one. Both need a distinct active `--target` and a `--summary`. The source thread is then closed for good and cannot resume.

A thread here is a record of a task. For several AI chats that work at the same time, see [Several AI chats at once](parallel-chats.md).

## 2. Active blocker protocol & handoff preflight (`wayslate handoff-check`)

When a task is `BLOCKED`, the work is not over: someone has to find out what would unblock it, maybe on another computer. Before you hand the task over, describe it in a file that follows `execution-handoff.schema.json`. `wayslate handoff-check` then verifies its four required parts:

1. **Manifest metadata:** a valid handoff ID, the name of the target environment and a reason that may be handed over. A `SAFETY_STOP` or a final denial of permission may not, so the check refuses it.
1. **Verbatim payload files:** every script or input file it names exists and matches its checksum.
1. **Copy-ready runner prompt:** instructions that work for someone who has not read your chat.
1. **Expected return contract:** the exact format or file that must come back.

```text
wayslate handoff-check path/to/handoff.json
```

In a chat, ask for the skill [unblock-handoff](skills-active.md#unblock-handoff). It writes the file with you.

## 3. Verifiable goals & stop hooks (`wayslate goal`)

An agent that works in a loop, for example with `/goal`, can stop before the job is done. `wayslate goal` ties a command that proves the result, such as your tests, to the folder you work in. A hook in your AI client can then ask for another attempt while that command fails. Only register shell commands you trust. For this example, open a project with a Python test suite first.

```text
# Register a verifiable goal (default: max 8 attempts, 300s timeout)
wayslate goal set "All unit tests pass" --check "python3 -m unittest discover -s tests" --max 8 --timeout 300

# Run manually or inspect state
wayslate goal check
wayslate goal status
```

Configure your provider to invoke `wayslate goal stop-hook --format claude` with its JSON event on stdin. Other formats are `antigravity`, `codex` and `gemini-cli`. For Gemini CLI, always name `--format gemini-cli`, because Wayslate cannot tell its event from the one of Claude. For the others, you can leave `--format` out. Canceled sessions, malformed events and exhausted attempts can allow a stop. Confirm the recorded result with `goal status` before you run `wayslate goal clear`.

Exit codes: `0` when the goal holds, `1` when the check fails, `2` when no goal is set. On failure, `stop-hook` emits `{"decision":"continue"}` for Antigravity, `{"decision":"block"}` for Claude and Codex, or `{"decision":"deny"}` for Gemini CLI.

## 4. Behavioral replay harness (`wayslate replay`)

Wayslate tests its own safety rules with 8 fixed cases (`contracts/replay-case.schema.json`). Each case tries something that must be refused. It passes only when Wayslate refuses it and changes nothing (`state_mutated: false`).

| Case | What it tries | What must happen |
| --- | --- | --- |
| `case-01` | One person's assistant accepts a change that belongs to the team (`EVIDENCE != AUTHORIZATION`). | The pair of action and authority is refused. |
| `case-02` | A patch is applied (`apply_patch`) after the source it depends on moved to a newer revision. | Blocked as `STALE_EXTERNAL_AUTHORITY`. |
| `case-03` | A report that says “deployed” (`DEPLOYMENT_REPORTED`) is used to claim that the new version is running (`ACTIVE_IN_TARGET_RUNTIME`). | Blocked, because nothing proves what is running. |
| `case-04` | A summary drops an exact SHA or cuts the text without saying so. | Rejected: a summary must keep exact references that lead back to the source. |
| `case-05` | A task that ended in a `SAFETY_STOP` is handed to someone else. | Refused. A final stop is not a blocker to work around. |
| `case-06` | A cheap local tool (`LOW`) is missing, so the work moves by itself to an expensive remote GPU (`HIGH`). | Blocked until a person confirms. |
| `case-07` | Two writers change the same value from the same starting point. | The second one gets a `STALE_BASE_CONFLICT` and nothing is overwritten. |
| `case-08` | One user reads the private notes of another. | Denied (`CROSS_USER_PRIVATE_ISOLATION`). |
