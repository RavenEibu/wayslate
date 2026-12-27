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

> Note: `reconcile.py` and `acl_gateway.py` are **optional adapters** and are **NOT required** for default `INDIVIDUAL_WORK` or `GIT_REVIEWED_TEAM` mode. In Wayslate, only `wayslate replay` runs them.

## A log from an older version (`seat/wal/`)

Until `0.26.0`, `seat_state.py` kept a log of private state transitions under `seat/wal/`, or `events/` in the older layout. It left the kit in `0.27.0`, because no command used it. Wayslate never touches such a log. If you still have one, the script from the tag `v0.26.0` reads it. Each record is one JSON file with a `DurableDelta` ([`contracts/durable-delta.schema.json`](../../contracts/durable-delta.schema.json)) and the digests of the state before and after.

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
