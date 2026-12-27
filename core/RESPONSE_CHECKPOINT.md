# Mandatory Response-Boundary Continuity

`TASK_RESPONSE_CHECKPOINT_REQUIRED` applies to every project and task response in any deployment adopting this contract. A host adapter that has not proved interception of every task-response path is `NOT_ENFORCED`, not an exception from the contract or proof of compliance.

This contract extends `core/AUTHORITY.md` and is implemented by `tools/response_checkpoint.py`. It is provider- and model-neutral and performs zero commits for read-only or no-op responses.

## Lifecycle

1. **BEGIN** — the trusted controller resolves the task, current accepted `WorkContext`, and the authenticated operator's pending proposal at pinned provider SHAs (loading private state only when an authorized operation reads or mutates personal state). Recover the latest material instruction and next action from durable authority, never from prior chat memory.
2. **WORK** — the controller captures material user, tool, and decision events with evidence provenance. The model worker cannot suppress events, select another operator's private store, or grant itself permissions.
3. **FINALIZE BEFORE RESPONDING** — a deterministic finalizer compares the complete trusted event set against the relevant owner's snapshot, verifies authority freshness, and persists material changes to the single correct owner via scoped authorization and CAS/write checks. Read-only/no-op responses perform the continuity check with zero commits.
4. **READ BACK** — only a newly observed provider commit SHA (40 lowercase hex characters), pinned readback of exact written bytes, and authorized owner grant permit `TASK_CHECKPOINT_PERSISTED`. A turn without changes writes nothing and ends with `TASK_CONTINUITY_UNCHANGED`. Without that proof of a write, status is `TASK_CHECKPOINT_BLOCKED`; stale or unreachable authority yields `TASK_CONTEXT_FRESHNESS_UNVERIFIED`. A blocked result may emit safe diagnostics, never a claim of durable continuity.
5. **REENTRY** — a new provider or session resumes from accepted `WorkContext` plus the authenticated operator's pending proposal (and optional private agenda pointer). Project/task next actions live in `WorkContext`, never duplicated in a private chronology.

A work journal is not a checkpoint. `wayslate journal` and `[LOG]` lines note that a turn began or ended, outside every authority named here. They never satisfy FINALIZE or READ BACK.

## Material Categories and Ownership

Material categories include: current task instruction, work and evidence, decisions and authorizations, task state and dependencies, blockers and uncertainty, next task action/owner, relevant source or runtime versions, and (separately) personal agenda/role preferences.

Accepted `main` is shared truth; contributor branches hold proposals; optional private state holds personal agenda/capability selection; product repositories and runtimes retain separate grants. No automatic merge, product source write, or production authorization is granted by this contract.

## Enforcement Coverage

Enforcement is independently observable **per host/adapter**:

- `ENFORCED` — only after a trusted hook intercepts every task-answer path, invokes begin/finalize, handles blocked results before publication, and passes real write/readback qualification.
- `NOT_ENFORCED` — otherwise.

A Python library plus bootstrap prose is *not* a universal response hook. Model self-reports, boolean `required` flags, or unverified CI are not evidence of enforcement.

When authoritative state is not writable, preserve the proposed delta and report the blocked owner/action without erasing local dirty or unpublished work. Cross-owner writes have no atomicity: record verified partial results and reconcile from fresh authority before retrying.
