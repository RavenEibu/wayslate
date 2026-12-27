# JSON schemas and contracts

> All 23 JSON Schema (Draft 2020-12) contracts in `contracts/` plus the optional private-state seat schema.

- **For:** Developers who write or validate Wayslate files with their own tools.
- **You get:** What each data format is for, and how to validate it.

HTML page: `schemas.html`

A contract is a file that says what another file must look like: which fields it has and which values they accept. You need these only to write or check Wayslate files with your own tools. They live in the [`contracts/` folder](https://github.com/RavenEibu/wayslate/tree/main/contracts).

A schema does not check a file by itself. The last column names the command that does. *Own check* means that the command has rules of its own, which can accept more than the schema.

## Validating contracts locally

The first command checks the JSON syntax of a schema, not your data. The second runs bundled regression cases. To validate your own connector against Wayslate’s rules, run `wayslate doctor examples/personal-gdrive` from the checkout, then substitute the folder containing your storage-connector.json.

```text
python3 -m json.tool contracts/storage-connector.schema.json > /dev/null
wayslate replay --json
```

## 1. Core workspace, storage & deployment (8 schemas)

| Schema | Describes | Checked by |
| --- | --- | --- |
| `work-context.schema.json` | Canonical project/task `WorkContext` state, semantic epoch, freshness policy, capabilities, and active handoffs. | No command. Older layout only |
| `deployment-v2.schema.json` | Deployment topology (`INDIVIDUAL_WORK` or `GIT_REVIEWED_TEAM`), repositories, `project_language`, and per-user `language`. | `init --full`, `onboard`, `preflight` |
| `storage-connector.schema.json` | Pluggable BYO-Storage backend mounts, approval/write policy, capabilities, auth references, and `storage_boundary`. | `doctor` |
| `durable-delta.schema.json` | Checkpoint delta records (`MATERIAL` or `NOOP`) with CAS base version and authority/freshness metadata. | No command. Older layout only |
| `environment.schema.json` | Execution environment records (`LOCAL_DEVICE`, `CLOUD_WORKSPACE`, `REMOTE_RUNTIME`, `OTHER`) and declared capabilities. | No command |
| `hosts.schema.json` | Optional user-configured host/environment awareness (`hosts.toml` or JSON): local probes and peers. | `where` (own check) |
| `task-thread.schema.json` | Project-bound task thread ledger state (`start`, `pause`, `resume`, `fork`, `join`, `block`, `supersede`). | `thread` |
| `ephemeral-workspace.schema.json` | Explicit ownership ledger for temporary scratch files cleaned by `wayslate clean`. | `clean` |

## 2. Execution, handoffs, evaluation & replay (6 schemas)

| Schema | Describes | Checked by |
| --- | --- | --- |
| `execution-policy.schema.json` | User-scoped execution policy: preferred backends, cost/scarcity classes, explicit fallback rules, and fan-out bounds. | `plan` (own check) |
| `blocker-packet.schema.json` | Structured blocker packet separating query-shape narrowing, execution handoffs, human requests, and terminal safety stops. | `handoff-check` (own check) |
| `execution-handoff.schema.json` | Four-part execution handoff manifest (metadata, verbatim payload files, copy-ready runner prompt, expected return contract). | `handoff-check` (own check) |
| `replay-case.schema.json` | Sanitized canonical behavioral regression fixtures evaluating structural invariants and fail-closed gates. | `replay` (own check) |
| `benchmark-evaluation.schema.json` | Controller-side benchmark evaluation bundle checked against an independent holdout pin. | No command. The script `tools/eval_integrity.py` does |
| `user-receipt.schema.json` | Deterministic per-user team continuity receipt (monotonic `epoch`, content digest, optional learning pointers). | `team-status` (own check) |

## 3. Governance, learning, evolution & profiles (9 + 1 optional)

| Schema | Describes | Checked by |
| --- | --- | --- |
| `learning-candidate.schema.json` | A lesson that `wayslate review nominate` put forward for a decision, in `learning/decisions/<sha256>/candidate.json`. | `review` |
| `steward-decision.schema.json` | One recorded decision of a person about a lesson, with its sequence number, reason and an optional patch digest. It has seven values, such as `APPROVE_FOR_PROMOTION`, `KEEP_LOCAL` and `REJECT`. | `review` |
| `evolution.schema.json` | Framework evolution channel metadata, pinned surface blob SHAs, and compatibility class. | No command |
| `upstream-lock.schema.json` | Pinned upstream Wayslate version and surface digests inside a consumer repository. | `onboard`, when it writes the file |
| `adoption-registry.schema.json` | Allowlist registry of consumer repositories managed by `wayslate rollout`. | `rollout` |
| `work-profile.schema.json` | Project/domain work profile metadata. | `onboard`, when it writes the file |
| `ai-collaboration-profile.schema.json` | Human-AI collaboration preferences and autonomy boundaries. | `onboard`, when it writes the file |
| `methodology-profile.schema.json` | Declared engineering or domain methodology constraints. | `onboard`, when it writes the file |
| `expert-profile.schema.json` | Specialist persona/domain profile metadata. | `onboard`, when it writes the file |
| `modules/private-state/seat-context.schema.json` | *Optional adapter:* per-user private `SeatContext` snapshot (not required by the core kit). | No command |
