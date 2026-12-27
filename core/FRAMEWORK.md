# Wayslate Framework Overview

> This is the older conceptual overview. The code as built is in `docs/ARCHITECTURE.md`. No `wayslate` command writes the JSON `WorkContext` or the durable deltas named here.

Wayslate is a provider-neutral, domain-agnostic context and continuity framework. It coordinates work across chats, models, tools, and environments without turning every interaction into permanent memory or binding project truth to any single AI provider.

## Core Direction

```text
MORE USE
  -> MORE MATERIAL OBSERVATIONS
  -> MORE VALIDATED LEARNING
  -> BETTER USER / ENVIRONMENT FIT
  -> MORE USEFUL ASSISTANCE
```

Learning is selective and authority-bound, never uncontrolled accumulation:

```text
AUTOLEARNING != ACCUMULATE DATA
AUTOLEARNING = DETECT MATERIAL CHANGE
  -> CLASSIFY
  -> CHECK AUTHORITY / FRESHNESS
  -> MUTATE THE CORRECT OWNER
  -> LEAVE WORK RESUMABLE
```

AI models and clients are adapters/participants; none is the durable memory, identity, capability, or authority substrate merely by being the active session.

## Core Invariants

```text
CHAT_WINDOW_EXHAUSTION MUST NOT CAUSE WORK_CONTEXT_LOSS
MODEL MEMORY != PROJECT MEMORY
CHAT HISTORY != CURRENT WORK STATE
HUMAN_RECONSTRUCTION_OF_PRIOR_CHAT_REQUIRED = 0
CONTINUITY_CANNOT_DEPEND_ON_SESSION_TERMINATION_EVENT

MATERIAL_RESPONSE_VISIBLE => DURABLE_CHECKPOINT_COMMITTED
CURRENT_REALITY = MUTABLE
HISTORY = APPEND_ONLY
LATEST_MESSAGE_WINS = NO

AUTO_CREATE_PROMOTION_CANDIDATE = ALLOWED
AUTO_PROMOTE_GENERAL_KNOWLEDGE = NO
```

`MATERIAL_RESPONSE_VISIBLE => DURABLE_CHECKPOINT_COMMITTED` is an ordering contract: a controller commits a material state transition before presenting that transition as completed durable work. A host that cannot perform the required commit must report it explicitly rather than implying durable continuity.

## Cooperative Model and Optional Private State

Cooperative shared work (`modules/team/`) is the default model:

- **WorkContext (`contracts/work-context.schema.json`):** canonical, provider-neutral project/task truth (status, decisions, blockers, identities, freshness policy, next action).
- **Deployment Descriptor (`contracts/deployment-v2.schema.json`):** manifest-first declaration of topology, repositories, language preferences, and resources.
- **Optional Private State (`modules/private-state/`):** optional adapter for owner-private agenda, role preferences, and personal capability references. Shared work never requires reading another contributor's private state.

Both single-user and cooperative multi-user deployments normalize to the same controller loop:

```text
DISCOVER -> MAP -> RESUME -> WORK -> RECONCILE
```

## Manifest-First Discovery

The framework discovers state through explicit manifests (`deployment-v2.schema.json` and `CONTEXT.toml`) rather than scanning arbitrary directories. Discovery reads only declared surfaces.

## Revision Identity and Self-Reference

A versioned state file cannot truthfully persist the current commit of the same repository that contains it: committing the update creates a new revision and invalidates the value just written.

```text
VERSIONED_STATE_MUST_NOT_CLAIM_OWN_CURRENT_REVISION
SELF_CURRENT_REVISION = DERIVED_AT_RUNTIME
PINNED_BASELINE_REVISION = DURABLE_WHEN_SEMANTICALLY_STABLE
EXTERNAL_REPOSITORY_REVISION = DURABLE_WHEN_OBSERVED_AND_MATERIAL
```

## Durable Deltas and Crash Safety

Material state transitions follow an append-first write-ahead discipline (`contracts/durable-delta.schema.json`):

```text
classify materiality
  -> validate base state version / epoch
  -> append immutable event first
  -> fsync event
  -> materialize new current state atomically
  -> only then report durable success
```

A `NOOP` transition produces no durable event or commit. Conflicts are surfaced for reconciliation rather than resolved by last-writer-wins.

## Ownership and Promotion

```text
WORK_CONTEXT
  -> exact current project/task truth

PRIVATE_STATE (optional adapter)
  -> owner-scoped agenda, preferences, and local capability references

DOMAIN_CANDIDATE
  -> reusable domain learning awaiting validation/promotion

FRAMEWORK_CANDIDATE
  -> reusable generic learning awaiting framework governance
```

Automatic persistence at one scope never authorizes promotion to another:

```text
LOCAL OBSERVATION != SHARED DOMAIN TRUTH
TASK SUCCESS != GLOBAL INVARIANT
NEWER INFERENCE != STRONGER OLDER EVIDENCE
```

## Capability Provider Authority and Runtime Qualification

Technical access to an external repository or service does not grant mutation authority. Resolve the target write policy before designing or writing adapter code:

```text
TECHNICALLY_WRITABLE != AUTHORIZED_PROVIDER_SURFACE
CAPABILITY_NEED != PROVIDER_WRITE_AUTHORITY
GREEN_VALIDATION != HUMAN_AUTHORIZATION
READ_ONLY_SOURCE_AUTHORITY MUST REMAIN READ_ONLY
```

Sensitive connection material remains ephemeral at runtime and must never enter shared state. Furthermore, implementing an adapter is not runtime qualification:

```text
ADAPTER_IMPLEMENTED != ENVIRONMENT_RUNTIME_QUALIFIED
UNDERLYING_ROUTE_WORKED != NEW_ADAPTER_PATH_PROVEN
ENVIRONMENT_A_QUALIFIED != ENVIRONMENT_B_QUALIFIED
```

## Related Core Contracts

- `core/AUTHORITY.md` — authority-first workspace and operation routing
- `core/RESPONSE_CHECKPOINT.md` — mandatory response-boundary continuity
- `core/FRESHNESS.md` — WorkContext freshness and authoritative-dependency gate
- `core/EVIDENCE.md` — evidence-layer claim ceiling
- `core/SOURCE_COHERENCE.md` — Git checkout/remote/mirror preflight
- `core/EVOLUTION.md` — semantic framework evolution channel (observed vs. adopted)
- `core/CONTEXT_COMPILER.md` — adaptive context compiler and rule cards
- `core/TOOLING_BASELINE.md` — cross-platform UTF-8, LF, pathlib, and OS qualification baseline
