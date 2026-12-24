# JSON schemas and contracts

> All 23 JSON Schema (Draft 2020-12) contracts in `contracts/` plus the optional private-state seat schema.

- **For:** Developers who write or validate Wayslate files with their own tools.
- **You get:** What each data format is for, and how to validate it.

HTML page: `schemas.html`

A contract is a file that says what another file must look like: which fields it has and which values they accept. You need these only to write or check Wayslate files with your own tools. They live in the [`contracts/` folder](https://github.com/RavenEibu/wayslate/tree/main/contracts).

## Validating contracts locally

The first command checks JSON syntax only. The second runs bundled regression cases. To validate your own connector against Wayslate’s rules, run `wayslate doctor examples/personal-gdrive` from the checkout, then substitute the folder containing your storage-connector.json.

```text
python3 -m json.tool contracts/storage-connector.schema.json > /dev/null
wayslate replay --json
```

## 1. Core workspace, storage & deployment (8 schemas)

| Schema | Validates |
| --- | --- |
| `work-context.schema.json` | Canonical project/task `WorkContext` state, semantic epoch, freshness policy, capabilities, and active handoffs. |
| `deployment-v2.schema.json` | Deployment topology (`INDIVIDUAL_WORK` or `GIT_REVIEWED_TEAM`), repositories, `project_language`, and per-user `language`. |
| `storage-connector.schema.json` | Pluggable BYO-Storage backend mounts, approval/write policy, capabilities, auth references, and `storage_boundary`. |
| `durable-delta.schema.json` | Checkpoint delta records (`MATERIAL` or `NOOP`) with CAS base version and authority/freshness metadata. |
| `environment.schema.json` | Execution environment records (`LOCAL_DEVICE`, `CLOUD_WORKSPACE`, `REMOTE_RUNTIME`, `OTHER`) and declared capabilities. |
| `hosts.schema.json` | Optional user-configured host/environment awareness (`hosts.toml` or JSON): local probes and peers. |
| `task-thread.schema.json` | Project-bound task thread ledger state (`start`, `pause`, `resume`, `fork`, `join`, `block`, `supersede`). |
| `ephemeral-workspace.schema.json` | Explicit ownership ledger for temporary scratch files cleaned by `wayslate clean`. |

## 2. Execution, handoffs, evaluation & replay (6 schemas)

| Schema | Validates |
| --- | --- |
| `execution-policy.schema.json` | User-scoped execution policy: preferred backends, cost/scarcity classes, explicit fallback rules, and fan-out bounds. |
| `blocker-packet.schema.json` | Structured blocker packet separating query-shape narrowing, execution handoffs, human requests, and terminal safety stops. |
| `execution-handoff.schema.json` | Four-part execution handoff manifest (metadata, verbatim payload files, copy-ready runner prompt, expected return contract). |
| `replay-case.schema.json` | Sanitized canonical behavioral regression fixtures evaluating structural invariants and fail-closed gates. |
| `benchmark-evaluation.schema.json` | Controller-side benchmark evaluation bundle checked against an independent holdout pin. |
| `user-receipt.schema.json` | Deterministic per-user team continuity receipt (monotonic `epoch`, content digest, optional learning pointers). |

## 3. Governance, learning, evolution & profiles (9 + 1 optional)

| Schema | Validates |
| --- | --- |
| `learning-candidate.schema.json` | Governed learning proposals staged in `learning/inbox/` or `candidates/` before review. |
| `steward-decision.schema.json` | Recorded human steward accept/reject decisions with sequence numbers, rationale, and an optional patch digest. |
| `evolution.schema.json` | Framework evolution channel metadata, pinned surface blob SHAs, and compatibility class. |
| `upstream-lock.schema.json` | Pinned upstream Wayslate version and surface digests inside a consumer repository. |
| `adoption-registry.schema.json` | Allowlist registry of consumer repositories managed by `wayslate rollout`. |
| `work-profile.schema.json` | Project/domain work profile metadata. |
| `ai-collaboration-profile.schema.json` | Human-AI collaboration preferences and autonomy boundaries. |
| `methodology-profile.schema.json` | Declared engineering or domain methodology constraints. |
| `expert-profile.schema.json` | Specialist persona/domain profile metadata. |
| `modules/private-state/seat-context.schema.json` | *Optional adapter:* per-user private `SeatContext` snapshot (not required by the core kit). |
