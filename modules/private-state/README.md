# private-state

Optional adapter for each user's private state. **Not required by the core kit.**

## Scope

- Stores only an individual user's private working state: personal agenda pointers (`active_topics`), local environment/capability references, and private promotion candidates.
- Shared project and task truth always belongs in the project's canonical `WorkContext` (`contracts/work-context.schema.json`), never duplicated as a competing authority here.
- Private state stays isolated per user and must never leak credentials, personal notes, or private datasets into shared project repositories.
- Unavailability of a user's private state store must not block independent reads of shared project context.

## Files

| File | Role |
|---|---|
| `seat-context.schema.json` | JSON Schema (Draft 2020-12) for a user's private `SeatContext` snapshot. Only in the repository, not in the packages |
| `reconcile.py` | Optional adapter (F-021): optimistic multi-writer reconciliation (`STALE_BASE` -> disjoint reconcile or explicit conflict) |
| `acl_gateway.py` | Optional adapter (F-022): provider-neutral `Identity/ACL/Gateway` interface and reference implementation |
| `seat_state.py` | Legacy: writes the log below. It needs the older layout (`framework/deployment.json` and version 1 schemas), which no command creates, and the `jsonschema` package |
| `local_state.py` | Legacy: lists the Git state of nearby repositories. Only in the repository, not in the packages |

> `seat_state.py` and `local_state.py` are removed in `0.27.0`. No command uses them, and they stay in every `0.26.x`.

> Note: `reconcile.py` and `acl_gateway.py` are **optional adapters** and are **NOT required** for default `INDIVIDUAL_WORK` or `GIT_REVIEWED_TEAM` mode. In Wayslate, only `wayslate replay` runs them.

## Append-only WAL receipts (`seat/wal/`)

`seat_state.py` writes this log, so it needs the older layout too. Every material private seat state transition leaves one immutable receipt under `seat/wal/`, inside the user's private state store and next to the current snapshot (`seat/`). Never place it in a shared project repository.

Write order:

```text
validate delta -> append receipt -> fsync -> atomically replace the snapshot
```

Each receipt is one JSON file named `<new_state_version, zero-padded to 20 digits>-<first 16 hex of SHA-256(event_id)>.json`:

| Field | Meaning |
|---|---|
| `record_version` | `1` |
| `event_id` | Identifier of the originating `DurableDelta` |
| `base_state_version` | `state_version` the delta was applied to |
| `new_state_version` | `base_state_version + 1` |
| `before_hash`, `after_hash` | `sha256:` digest of the canonical JSON snapshot before and after |
| `delta` | The applied `DurableDelta` |

Canonical JSON here means UTF-8, sorted keys, no insignificant whitespace, non-ASCII characters unescaped.

Rules:

- Receipts are never edited, renamed, or deleted by a writer. Corrections are new transitions.
- Create with exclusive-create semantics. An existing file with different content is a collision and fails closed.
- A `NOOP` writes no receipt and leaves the snapshot unchanged.
- Recovery replays receipts newer than the snapshot in version order, verifying both hashes; a version gap, duplicate version, or hash mismatch stops recovery.
- A receipt proves what was written and in what order. It does not prove that the content is true or authorized.

> Compatibility: a snapshot under `seat/` uses `seat/wal/` for a new log. A populated `events/` beside the snapshot remains the active log. Snapshots in the legacy layout default to `events/` unless a sibling `wal/` was explicitly created. If both directories contain records, the reducer stops before replay or append.

## Personal methods

Declare permissible presentation choices in the accepted project CONTEXT.toml:

```toml
[personal_methods]
summary_position = ["first", "last"]
report_style = ["bullets", "paragraphs"]
planning = ["outline", "checklist"]
shortcut = ["show-plan", "show-summary"]
report_tone = ["neutral", "friendly"]      # neutral | friendly | formal
report_length = ["brief", "standard"]      # brief | standard | detailed
detail_level = ["standard"]                # minimal | standard | thorough
step_order = ["plan-first"]                # plan-first | result-first
clarify_when = ["ambiguous"]               # ambiguous | blocked (questions only, never approvals)
language = ["en", "es", "pt-BR"]           # language codes such as en or pt-BR

[personal_methods.custom]
review-depth = ["quick", "full"]           # project-defined, closed list
```

Built-in methods come from a closed catalog. A project may also declare up to
16 custom methods of up to 8 choices each. Names and choices are lowercase
identifiers (letters, digits, hyphens) and are rejected when they contain
words that suggest authority, such as allow, write, gate, approve, security,
skip or override, or when they shadow a built-in method. Their meaning is
documented by the project; Wayslate only checks that a private choice is one the
project listed. A method never grants permissions or changes gates.

In the authenticated owner's private store only, create optional rules/personal.toml:

```toml
[[rules]]
class = "methodology"
key = "summary_position"
value = "first"
```

Run `wayslate rules check --project CONTEXT.toml --private ../seat/rules/personal.toml`.
Use `explain` for local effective choices. Both return nonzero on rejection.
The adapter must bind both paths to their authorized owners. The CLI validates
the supplied files and cannot authenticate their origin. Never share the output.
Shortcuts are display preferences only. Unknown keys, free text and duplicate
choices are rejected. Project requirements take precedence in every case.

Keep candidates in private rules/candidates/. With owner consent and only
where sharing policy permits, rewrite a useful method as a standalone project
proposal with synthetic evidence. A human reviews the exact revision before
acceptance. Never upload the private file. Reconsider wider reuse separately.
