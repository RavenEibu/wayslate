# contracts

JSON Schema (Draft 2020-12) contracts that describe the files and records of Wayslate. A schema does not check a file by itself: [Who checks them](#who-checks-them) says what does.

## Schemas

| File | Describes |
|---|---|
| `adoption-registry.schema.json` | Allowlist registry of consumer repositories managed by Wayslate rollout upgrades (`status`, exclusions, merge policies, adopted metadata) |
| `ai-collaboration-profile.schema.json` | Project AI collaboration preferences, response calibration, and mandatory human-approval flag generated during onboarding |
| `benchmark-evaluation.schema.json` | Holdout benchmark evaluation bundles separating frozen case sets, evaluator-only expectations, frozen run outputs, reports, and scoring decisions |
| `blocker-packet.schema.json` | Structured blocker packets capturing failure class, target environment, verification evidence, and handoff eligibility |
| `deployment-v2.schema.json` | Deployment configuration (`INDIVIDUAL_WORK` or `GIT_REVIEWED_TEAM`), repositories, work-context bindings, optional `project_language`, optional per-user `language` (`BCP 47` or `auto`), and Git-reviewed team coordination rules |
| `durable-delta.schema.json` | Checkpoint delta records (`MATERIAL` operations or `NOOP`) with CAS base version and authority/freshness metadata |
| `environment.schema.json` | Execution environment records (`LOCAL_DEVICE`, `CLOUD_WORKSPACE`, `REMOTE_RUNTIME`, `OTHER`) and backend capability lists consumed by `tools/execution_plan.py` |
| `ephemeral-workspace.schema.json` | Ephemeral workspace artifact manifests, SHA-256 digests, and explicit retention or deletion dispositions |
| `evolution.schema.json` | Framework evolution channel metadata, pinned surface blob SHAs, compatibility class, and consumer freshness/claim invariants |
| `execution-handoff.schema.json` | Self-contained execution handoff manifests referencing logical environments, payload files, commands, and preflight expectations |
| `execution-policy.schema.json` | User/workspace/session execution policies governing preferred backends, cost classes, explicit fallback rules, and fan-out limits without mandatory `SeatContext` |
| `expert-profile.schema.json` | Advisory L3 specialist binding declarations enforcing that specialist bindings never grant L4 execution authority |
| `hosts.schema.json` | Optional user-defined host/environment awareness (`hosts.toml` or JSON): local probes and peers |
| `learning-candidate.schema.json` | Candidate lessons nominated for human steward review with origin, ownership scope, severity, and content SHA-256 |
| `methodology-profile.schema.json` | Project delivery methodology and verification strategy profile generated during onboarding |
| `quota.schema.json` | Optional non-secret adaptive multi-agent quota-routing configuration (`config/quota.toml`: logical instances, 5h/7d thresholds, pool priorities, and task-type model candidates) |
| `replay-case.schema.json` | Deterministic replay regression cases for verifying core Wayslate safety invariants |
| `steward-decision.schema.json` | Recorded human steward dispositions for learning candidates with sequence numbers, rationale, and optional patch SHA-256 |
| `storage-connector.schema.json` | Storage backend mounts, approval and write policy, capabilities, auth references, and the optional `storage_boundary` policy |
| `task-thread.schema.json` | Task thread lifecycle state, dependency pointers, and append-only transition events bound to a work context |
| `upstream-lock.schema.json` | Versioned, backward-compatible consumer lockfiles pinning adopted Wayslate release metadata, optional offline/online commit info, and managed kit surface hashes |
| `user-receipt.schema.json` | Unified per-user team continuity receipt (`wayslate-user-receipt/v1`: monotonic `epoch`, content digest, optional `tasks[]`, `blockers[]`, `next_action`, and two-scope learning pointers) |
| `work-context.schema.json` | Canonical project/task `WorkContext` state, identities, freshness policy, capability requirements, and active handoffs |
| `work-profile.schema.json` | Private onboarding work profile capturing project ID, user ID, language preference, mode, and optional private-state toggle |

The optional per-user private state contract (`seat-context.schema.json`) lives under `modules/private-state/` because private seat state is an optional adapter, not required by the core kit.

## Who checks them

| Status | Schemas |
|---|---|
| Checked on every use | `adoption-registry` (`rollout`), `deployment-v2` (`init --full`, `onboard`, `preflight`), `task-thread` (`thread`), `ephemeral-workspace` (`clean`), `learning-candidate` and `steward-decision` (`review`), `storage-connector` (`doctor`) |
| Checked only when written, by `onboard` | `upstream-lock`, `work-profile`, `methodology-profile`, `ai-collaboration-profile`, `expert-profile` |
| The command has its own check, which can accept more than the schema | `execution-policy` (`plan`), `blocker-packet` and `execution-handoff` (`handoff-check`), `replay-case` (`replay`), `hosts` (`where`), `quota` (`quota`), `user-receipt` (`team-status`) |
| No command checks it | `environment`, `evolution`, `benchmark-evaluation` |
| Older layout only | `work-context`, `durable-delta` |

## Validation

This checks the JSON syntax of a contract. It does not check your data:

```bash
python3 -m json.tool contracts/<name>.schema.json > /dev/null
```
