# Evidence & Freshness Gates

> Deterministic checks that block stale writes, ungrounded claims, and silent cost escalation.

HTML page: `gates.html`

## Invariants enforced in code

```text
MODEL_MEMORY != PROJECT_MEMORY
CHAT_HISTORY != CURRENT_WORK_STATE
CLAIM_STRENGTH <= EVIDENCE_STRENGTH
CANDIDATE != ACCEPTED
PUBLISHED != ADOPTED != REPLAY_VERIFIED
```

## Freshness gate & freshness classes

Before applying a change or declaring current state, Wayslate compares the expected revision token (`git_commit_sha`, `drive_revision_id`, `http_etag`, `s3_version_id`, or `content_sha256`) against live storage. Any mismatch returns `STALE_EXTERNAL_AUTHORITY` and blocks the write. Durable facts are tagged into four freshness classes:

| Class | Examples | Verification Rule |
| --- | --- | --- |
| `STABLE` | Standing rules, architecture contracts, JSON schemas | Valid until explicitly superseded. |
| `REVISION_BOUND` | Code behavior, docs, index chunks | Bound to exact commit SHA or `@worktree-<sha256>`. |
| `RUNTIME_SNAPSHOT` | Process state, deployment version, service health | Valid only for the observed timestamp and host. |
| `VOLATILE` | Mutable queues, live balances, external APIs | Fails closed without a current identity-bound observation. |

## Evidence claim gate & factual domain separation

Wayslate enforces strict separation across six factual domains: `REQUIREMENT != SOURCE != GIT_BRANCH != DEPLOYMENT != ACTIVE_RUNTIME != OBSERVED_EFFECT`. It blocks promoting a weaker claim (such as an administrative deployment report) to a stronger claim (such as active runtime verification) until direct readback evidence exists. Missing evidence layers are listed explicitly. See [Threads, Handoffs & Replay](threads-handoffs.md) for all 8 replay invariants.

## Behavioral replay harness

`wayslate replay` executes 8 canonical adversarial cases: authority separation, stale external freshness, evidence claim gate, privacy boundary compaction, terminal safety stop handoff, silent expensive fallback block, optimistic reconcile conflict, and cross-user ACL isolation.

```text
wayslate replay --json
```
