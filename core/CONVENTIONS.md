# Context conventions

## Repository boundary

Keep shared project context separate from optional per-user private state:

```text
context repository (shared or project-scoped)
  -> projects, current state, decisions, guides
  -> technical handoffs and task capsules
  -> validated operational history
  -> project rationale/narrative on demand

private user state (optional adapter — see modules/private-state/)
  -> personal notes and private agenda
  -> non-project reminders and local environment preferences
  -> private cross-project working state
```

Never mix private user state or credentials into a shared project repository.

## Standard project files

```text
AI_BOOTSTRAP.md  # entry point: what to read first, safety mode, automatic triggers
RULES.md         # standing rules of this workspace, confirmed by a person
CONTEXT.toml     # routing registry: which file answers for each project and topic
README.md        # stable agent profile and working rules (short, mostly static)
context.md       # current compressed project state and real next actions (main handoff)
decisions.md     # accepted choices, constraints, and closed design decisions
sources.md       # canonical/live sources and verification routes
architecture.md  # system/component relationships and topology
commands.md      # exact reusable commands (prefer safe/read-only by default)
audit.md         # optional project-specific audit profile (must not weaken root gates)
docs/            # detailed procedures, migrations, audits, current operational docs
narrative/       # optional rationale/learning story; on demand, never overrides current state
history/         # chronology/provenance for regressions or past decision reasoning
tasks/           # per-task capsules (never preload all tasks)
```

Not every project needs every file or directory.

For resumable tasks, use `templates/task-context.md`. Keep external file/artifact identity separate using `templates/task-artifacts.md` so a missing file on another workstation is reported as unavailable rather than forgotten. Artifact indexes record identity and provenance, never artifact bytes; large binaries, logs, and sensitive files stay outside the context repository.

## Context registry: projects and external-owner topics

`CONTEXT.toml` routes a request to the owner of the answer. It is a map, not the truth.

- `[[projects]]` registers work whose state this repository owns.
- `[[topics]]` (optional) registers subjects whose state is owned **elsewhere**, so a hub repository can route to the external owner without copying its state.

```toml
[[topics]]
id = "release-process"                       # stable; unique across projects and topics
label = "Release process"
aliases = ["releases", "shipping"]
card = "topics/release-process.md"           # short local routing card
truth = ["git:example-org/release-handbook"] # external owner(s); non-secret pointers
entry = "AI_BOOTSTRAP.md"                    # first file to read, relative to the external owner root
```

| Field | Meaning |
| --- | --- |
| `id` | Stable topic identifier |
| `label` | Human-readable name |
| `aliases` | Routing hints only; they create no authority |
| `card` | Repository-relative path to a short card: scope, when to go to the owner, how to reach it |
| `truth` | Array of non-secret pointers to the external source(s) of truth |
| `entry` | Entry file inside the external owner, relative to its root |

Rules:

- A card holds routing information only, never current state, decisions, or task progress.
- Resolution follows the same precedence as projects; equally strong matches are `AMBIGUOUS`.
- After resolving a topic, read the card, then `entry` at the external owner. A pointer grants no access.
- If the external owner is unreachable, report it as unavailable. Do not answer from the card as if it were current truth.

## Context economy

Normal project startup loads only:

```text
AI_BOOTSTRAP.md + RULES.md + context.md
```

Every additional file must justify its token cost.

## Durable-memory rule

Store:
- current state and actual pending work;
- architecture, decisions, and constraints;
- exact identifiers, paths, and versions;
- validated known-good and known-bad behavior;
- relevant validation results.

Do not store:
- chat transcripts or every diagnostic command;
- duplicate summaries;
- stale plans presented as current;
- secrets or raw private datasets.

## Resume and learning

Current facts have one canonical owner; supersede outdated facts rather than appending forever. Agents capture reusable lessons as **candidates** with evidence pointers; humans review and approve what becomes canonical. Keep raw artifacts outside startup, indexed with hashes and pointers.

## Branch and PR budget

Branches and pull requests are delivery units, not memory units. Before creating one, confirm that a distinct delivery needs it.

```text
NEW_CHAT         != NEW_BRANCH
CHECKPOINT       != NEW_PR
EVIDENCE_CAPTURE != NEW_BRANCH
FETCH            != PULL
```

- A new chat or session resumes the existing working branch for the same delivery.
- A checkpoint updates the current branch and its open pull request, if any.
- Evidence is recorded in the owning task on the current branch.
- Fetching updates remote-tracking refs for inspection; it does not authorize merging, rebasing, or otherwise changing the local branch or worktree.

Create an additional branch or pull request only for a separately approved delivery with a named owner and retirement condition.

## Evidence rule

Prefer explicit evidence states over implied certainty. If live code or runtime contradicts recorded context, reconcile the context — never hide the conflict.

## Status domains

Never collapse projects, decisions, work items, and evidence into one flat status vocabulary. Compare statuses semantically rather than by string equality alone.

### Project lifecycle

Canonical values: `ACTIVE`, `STABLE_MAINTENANCE`, `WAITING`, `BLOCKED`, `ARCHIVED`.

- `ACTIVE`: current work or active ownership exists.
- `STABLE_MAINTENANCE`: stable/usable; only maintenance or optional evolution remains.
- `WAITING`: progress depends on an external event, input, hardware, or approval.
- `BLOCKED`: progress is prevented by an unresolved concrete blocker.
- `ARCHIVED`: no longer an active project context.

Lowercase/kebab-case YAML equivalents (`active`, `stable-maintenance`, `waiting`, `waiting-hardware`, `blocked`, `archived`) are semantically equivalent and not contradictions by themselves.

### Decision lifecycle

Canonical values: `ACTIVE`, `ACCEPTED`, `PENDING`, `DEFERRED`, `SATISFIED`, `SUPERSEDED`, `DEPRECATED`, `DISCARDED`.

- `ACTIVE`: standing rule or constraint in force.
- `ACCEPTED`: design/behavior choice made and still valid.
- `PENDING`: unresolved decision/action still required.
- `DEFERRED`: intentionally postponed or optional; not required backlog.
- `SATISFIED`: required follow-up completed; retained for provenance.
- `SUPERSEDED`: replaced by a newer explicit decision.
- `DEPRECATED`: retained for compatibility/history; must not drive new work.
- `DISCARDED`: rejected; do not reopen without a new requirement.

Use `DEFERRED` (not `PENDING`) when something is consciously postponed while `context.md` states there is no required pending work. Priority suffixes such as `ACTIVE / P0` are metadata, not competing lifecycles. Normalize compound strings that mix two lifecycle domains (for example `DESIGN ACCEPTED / IMPLEMENTATION PENDING`).

### Work-item / task lifecycle

Canonical values: `DONE`, `ACTIVE`, `PENDING`, `WAITING`, `BLOCKED`, `DISCARDED`.

These describe executable work, not design authority. Stage-rich aliases that map unambiguously to one canonical state (for example `design-v1-drafted-pending-review` -> `PENDING`) are permitted; ambiguous multi-lifecycle strings should be normalized. Completed (`DONE`) items must not stay under a "current pending work" section.

### Evidence state

Canonical values: `CONFIRMED`, `INFERENCE`, `PENDING_VALIDATION`, `UNKNOWN`.

- `CONFIRMED`: supported by relevant source, runtime, or test evidence.
- `INFERENCE`: reasoned conclusion not yet directly proven.
- `PENDING_VALIDATION`: concrete validation still required.
- `UNKNOWN`: insufficient evidence for a reliable inference.

Established project aliases (`VERIFIED`, `EXPECTED`, `PROPOSED`, `NEEDS_LIVE_VALIDATION`) map by meaning.

## Authority and contradiction rule

Different files answer different questions:

```text
README.md              -> stable agent behavior and safety
context.md             -> current compressed state and real next actions
decisions.md           -> durable choices/constraints and lifecycle
docs/ / tasks/         -> specialized operational or task detail
history/               -> chronology and provenance
```

Contradictions are semantic, not stylistic. Flag:
- `context.md` reporting no pending work while a required decision remains `PENDING`;
- an `ACTIVE` decision conflicting with a guide it designates as canonical;
- `NEXT` listing work already recorded as completed;
- `history/` treated as current authority after newer validated state superseded it.

Do not flag harmless casing (`ACTIVE` vs `active`), equivalent qualified tokens (`WAITING_HW` vs `waiting-hardware`), or historical statements clearly inside `history/`.

## Derived-invariant rule

Consistency covers relationships between values, not just text: effort sums vs totals, release versions vs tags, source snapshot SHAs vs repository state, "no pending work" vs lifecycle labels, and aliases vs canonical naming rules. A syntactically valid value is stale or contradictory whenever it violates a documented invariant.

## Security

Never store passwords, API tokens, SSH private keys, plaintext vault secrets, cloud credentials, private identities, or sensitive database/export dumps in context files.
