---
task: <id>
title: <title>
status: <task-lifecycle-or-stage>
snapshot: YYYY-MM-DD
canonical: true
artifact_index: artifacts/<id>.md   # optional
---

# Task <id> — durable resume capsule

Use this L2 capsule either as `tasks/<id>/current.md` (multi-task folder layout as in `examples/team/` and `examples/personal-gdrive/Tasks/`) or `projects/<project>/tasks/<id>.md`. Target <= 14 KB: move dated transcripts, long command output, detailed test matrices, and historical evidence to `artifacts/`, `candidates/`, or dedicated routed docs instead of growing this file indefinitely.

For lightweight solo tasks you may keep the four core sections (`GOAL`, `CURRENT`, `CONSTRAINTS`, `NEXT`); for engineering, operations, or handoff-heavy workstreams fill the structured sections below.

## GOAL

One-line objective for this task.

## 1. Current state (CURRENT)

- **Environment:**
- **Current stage:**
- **Already done:**
- **Explicitly not done:**
- **Current blocker / pending input:**

This section should let a new session understand task state before reading deep evidence.

## 2. Exact next action (NEXT)

One bounded next action or short ordered sequence. Keep it near the top so resumption does not require reading the whole file first.

## 3. Authority / scope (CONSTRAINTS)

List only the authority order relevant to this task. Keep requirement, design, source, and runtime evidence separate.

### Required
- ...

### Non-scope
- ...

### Undefined / pending intent
- ...

## 4. Source / Git identity

```text
canonical source:
branch/ref:
observed HEAD:
base/main observed:
snapshot date:
freshness: ONLINE_VERIFIED | OFFLINE_LAST_KNOWN | PENDING_VALIDATION
```

Do not infer deployment from Git identity.

## 5. Current implementation

Describe only implementation established by current evidence. Prefer concise component/path + behavior statements over chronology.

## 6. Validation / evidence summary

Record the latest material validated results and their evidence boundaries. Point to exact artifacts for detailed logs or tables instead of copying them here.

## 7. Deployment identity

```text
environment/component:
deploy window:
expected commit/ref:
deployed hash/runtime revision:
DEPLOYMENT_IDENTITY:
CAUSAL_EFFECT_EVIDENCE:
```

Use `PENDING_VALIDATION` when exact identity or causal effect is unavailable.

## 8. Documentation / delivery state

```text
REQ:
HLD:
LLD:
Issue tracker:
```

## 9. Decisions / superseded items not to reopen

Keep only task-specific decisions needed to prevent regression or rework. Project-wide rules belong in project policy or `decisions.md`.

## 10. Pending validation / blockers

- ...

Do not duplicate resolved chronology here.

## 11. Artifact inventory

If external or durable evidence matters:

```text
tasks/artifacts/<id>.md
```

The inventory records identity, provenance, availability, and purpose. Large binaries, logs, and sensitive material stay outside the context repository.

## Compression rule

When this file grows:

```text
keep current state + authority + identities + latest validation + blockers + next
move dated/detail evidence to artifacts/ or history/
remove duplicate explanation already canonical in project docs
never delete an active safety or requirement constraint merely to reduce size
```
