# Safe context write contract

This contract governs repository mutations **after** explicit authorization. It does not grant permission to mutate; `MODE = IMPLEMENT` plus applicable project/task authorization is still required.

## Core invariant

```text
ADD_INFORMATION != BLIND_APPEND
ADD_INFORMATION != REWRITE_FROM_MEMORY
```

Every durable write must preserve unrelated valid content and resolve the canonical owner of the subject before editing.

## Required write cycle

```text
READ CURRENT
  -> CLASSIFY INFORMATION
  -> RESOLVE CANONICAL OWNER
  -> FIND EXACT SUBJECT / KEY
  -> MERGE OR INSERT
  -> VALIDATE FORMAT + INVARIANTS
  -> COMPARE UNRELATED CONTENT
  -> WRITE MINIMUM BOUNDED CHANGE
```

If the current file cannot be read, the canonical owner is ambiguous, or existing state conflicts materially with the proposed update, stop and surface the conflict instead of reconstructing from memory.

## Pre-create hygiene and content classification

Before adding a durable file, identify its canonical fact owner, authorized consumers, lifetime, and provenance. Prefer updating an existing owner over creating a provider-specific shadow record, a chat-as-task file, or a parallel status snapshot. A task requires an independently reviewable output and acceptance conditions; a lesson alone does not make a task.

Classify content before writing:

```text
CANONICAL | ACTIVE_WORK | EVIDENCE | HISTORICAL | SUPERSEDED | DUPLICATE | LOCAL_ONLY | DELETE_CANDIDATE
```

Do not persist raw private datasets, secrets, or local runtime profiles in shared/generic owners. Heuristic CI checks cannot certify privacy or semantics, and a project-local language convention never justifies rewriting historical evidence.

Git-user coordination belongs in an optional module/adapter (see `modules/team/`), not as a new source of task truth, identity/ACL, or automatic merge authority.

## Exact-match outcomes

For any unique keyed record:

```text
0 matches  -> INSERT (when authorized)
1 match    -> MERGE / UPDATE the exact record (when authorized)
>1 matches -> ERROR; never guess which duplicate is canonical
```

Semantically identical incoming data is a `NO-OP`. When a new fact supersedes an older one, preserve history only where provenance is required; never leave two contradictory "current" values in the same authority.

## Format rules

### Markdown

Markdown owns narrative reasoning, policy, decisions, architecture, current handoffs, and dated evidence.

1. Read the full current file or complete bounded section.
2. Locate the exact heading, decision, or task field.
3. Patch only that section; preserve unrelated headings, anchors, links, and evidence wording.
4. Re-read the result and verify required semantic markers.

Do not regenerate an entire Markdown authority from chat memory when a localized patch suffices. Dated evidence/artifact files are immutable by default: fix them only when transcription itself is proven wrong; add a newer superseding artifact for later observations.

### TOML

`CONTEXT.toml` owns mechanical routing/registry metadata only.

1. Parse the current file and address an exact table/key path.
2. Reject duplicate logical project/source identifiers.
3. Preserve unrelated tables and keys.
4. Serialize valid TOML and re-parse to confirm.

Do not store fast-drifting runtime state, deployment state, current Git HEADs, credentials, or rich decision rationale in `CONTEXT.toml`.

### JSON

JSON owns machine contracts, manifests, and structured machine evidence.

1. Parse before mutation and edit the exact object path/key.
2. Preserve types and unknown fields unless schema removal is deliberate.
3. Validate against the applicable JSON schema and invariants.
4. Serialize, re-parse, and diff against unrelated nodes.

Derived JSON manifests must declare their canonical authority/source and never become a second manually edited source of truth.

### TSV

TSV owns homogeneous tabular indexes, not narrative evidence. Each tracked TSV declares its primary key in `CONTEXT.toml`.

- Header is mandatory; every row must match the header column count.
- Primary-key columns must exist, be non-empty, and be unique.
- Updates match the full primary key exactly (no fuzzy matching).
- Tabs and literal newlines inside cells are forbidden.
- Normalize multi-valued fields to multiple rows rather than unstructured comma-separated cells.

Use JSON/JSONL when records are nested or heterogeneous.

### JSONL

JSONL owns independently retrievable heterogeneous records. Every physical line must be one complete valid JSON value (no pretty-printed multi-line objects). Record IDs, when present, must be stable and unique; duplicate IDs are an error.

## Derived indexes

A derived index is an optimization layer, not independent authority:

```text
canonical authority -> deterministic extraction -> structured index
```

Declare the authority path and primary key in `CONTEXT.toml`. Do not maintain the same fact manually across JSON, TSV, and Markdown as competing authorities. If equivalence with the source cannot be verified, keep the source intact and mark the derived view incomplete.

## Protected authorities and audit lock

The audit lock is a convention, and no Wayslate tool reads or writes it. Before editing a file covered by one (such as `audit/rules.lock.json`):

1. Inspect the applicable anchors/rules.
2. Apply the minimum deliberate change.
3. Compute the SHA-256 of the exact final bytes and update only that file's lock entry.
4. Preserve all unrelated lock entries and run audit/lint checks when available.

Never bulk-refresh an entire lock file because one authority changed.

## Validation minimum

A write is complete only after applicable checks pass:

```text
syntax/parse
+ local semantic markers
+ referenced path existence
+ unique structured keys
+ no accidental unrelated deletion
+ protected-lock consistency (when applicable)
```

If local test or CLI execution is unavailable, state that limitation explicitly; never report an unexecuted suite as PASS.

## Operator authorship allowlist for chat approvals

When a write gate accepts an operator approval from chat or transcript state (rather than a direct human-run confirmation command), never rely on a denylist of agent/tool prefixes: nested child processes can inherit the parent client entrypoint, tool-injected notices can mimic operator text, agents typing in a terminal can look like the operator, and negations or questions can match naive quote checks.

- Accept authorship only from an explicit **positive allowlist** backed by the client's own message store (same thread, attributed to the human user, originating from a trusted human surface such as web or mobile).
- Require the approval message to start with the explicit approval marker and name the exact operation/purpose; reject questions and negations.
- Fail closed and fall back to a human-run confirmation command whenever authorship cannot be verified positively.
- Before relaxing any approval control, run an adversarial review testing child-process inheritance, tool-injected prefixes, terminal-typed prompts, and negations/questions.
- Provenance: `20261223T192454Z-a5638cbd-allowlist-operator-authorship`, `20261223T194142Z-34ab6de5-chat-authorization-needs-store-allowlist`.
