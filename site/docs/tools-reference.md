# Tools and safety guards

> Complete catalog of Python engines in tools/ and cooperative Git guards in modules/team/tools/.

HTML page: `tools-reference.html`

## Why deterministic tools instead of prompts?

Use [the CLI](cli-reference.md) for everyday tasks. The tables link each implementation to its source and show a command or Python interface. Run relative script paths from a Wayslate checkout. Library modules have no standalone command. Running a module as a script can exit silently without checking anything.

## Trace a decision from request to evidence

Imagine a teammate asks whether retries can create duplicate invoices. From a checkout, locate the task first and inspect its structure before reading more.

```text
wayslate route --root examples/team --query invoice-idempotency
wayslate slice examples/team/tasks/invoice-idempotency/current.md --outline
wayslate doctor examples/team
```

Expect project `billing-api` and task `tasks/invoice-idempotency/current.md`. Resolve that path inside the example folder. Use a heading from the outline with `--section` to inspect the exact text. The doctor checks the workspace. To establish whether the service actually rejects duplicates, you still need runtime evidence.

## 1. Routing, Discovery & Context Compilation (`tools/`)

| Tool and source | Purpose and entry point |
| --- | --- |
| [`route_context.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/route_context.py) | Deterministic project and task routing against `CONTEXT.toml`. `wayslate route --root . --check` |
| [`bounded_discovery.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/bounded_discovery.py) | Read-only enrollment hints from one explicitly approved directory. `wayslate discover --root . --max-depth 2 --max-files 100` |
| [`context_compiler.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/context_compiler.py) | Python library for client builders, not a `wayslate` command. Deterministic context compiler: pure, non-authorizing planning over host-bound snapshots. Use ContextPlan to inspect the selected inputs and why an optional module was deferred. |
| [`context_slice.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/context_slice.py) | Deterministic, literal Markdown capsule slicer with verified line bounds and SHA-256 digests. `wayslate slice context.md --outline` |
| [`phase_context_plan.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/phase_context_plan.py) | Phase-scoped section pointer planner for bounded-context runs. Use select_phase to request just the section pointers for the current stage. |
| [`output_profile.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/output_profile.py) | Output token profiles and delta-first compaction verifier (forbids silent truncation). `python3 tools/output_profile.py --help` |
| [`partition_evidence.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/partition_evidence.py) | Partitions JSON arrays or JSONL streams into byte-bounded chunks. `python3 tools/partition_evidence.py --help` |

## 2. Authority, Evidence, Freshness & Privacy Gates (`tools/`)

| Tool and source | Purpose and entry point |
| --- | --- |
| [`authority_workspace.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/authority_workspace.py) | Authority-first routing and operator-selected executors. Use plan and select_executor to distinguish the source of truth from the machine doing the work. |
| [`evidence_claim_gate.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/evidence_claim_gate.py) | Fail-closed gate preventing promotion of administrative reports into runtime claims. `python3 tools/evidence_claim_gate.py --help` |
| [`evidence_contracts.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/evidence_contracts.py) | Validates bounded evidence contracts using built-in read-only local probes. `python3 tools/evidence_contracts.py --help` |
| [`work_context_freshness.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/work_context_freshness.py) | Provider-neutral `WorkContext` freshness gate (`STABLE`, `REVISION_BOUND`, `RUNTIME_SNAPSHOT`, `VOLATILE`). `python3 tools/work_context_freshness.py --help` |
| [`source_coherence.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/source_coherence.py) | Inspects Git source/remote topology and gates material source actions. `python3 tools/source_coherence.py --help` |
| [`response_checkpoint.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/response_checkpoint.py) | Deterministic response checkpoint independent of provider or topology. Use ResponseFinalizer to check required writes before publishing a response. |
| [`context_epoch.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/context_epoch.py) | Pure `uint64` context epoch codec and monotonic transition verifier. `python3 tools/context_epoch.py --help` |
| [`profile_fit.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/profile_fit.py) | Says whether a workspace's first read fits the model window you declared in `[model] context_tokens`; advice only, never inferred. `wayslate doctor .` |
| [`privacy_project.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/privacy_project.py) | Projects structured JSON without rewriting immutable commit/hash provenance. `wayslate privacy-check --help` |
| [`synthetic_answer_citation_gate.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/synthetic_answer_citation_gate.py) | Literal citation coverage and staleness checker for retrieved answers. Use check_packet on synthetic fixtures. For live drafts use wayslate ask --check. |
| [`eval_integrity.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/eval_integrity.py) | Checks evaluation bundles against independent holdout pins. `python3 tools/eval_integrity.py --help` |

## 3. Diagnostics, Hygiene, Packaging & Lifecycle (`tools/`)

| Tool and source | Purpose and entry point |
| --- | --- |
| [`manifest_check.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/manifest_check.py) | Validates `MANIFEST.toml` and scans the tree for secrets or private markers. Run before every commit. `python3 tools/manifest_check.py` |
| [`context_doctor.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/context_doctor.py) | Read-only semantic diagnostics for projects, storage connectors, team state, and `$WAYSLATE_HOME`. `wayslate doctor .` |
| [`context_lint.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/context_lint.py) | Read-only mechanical checks for context repositories. `wayslate check .` |
| [`structured_index_check.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/structured_index_check.py) | Verifies declared structured-index row counts in `CONTEXT.toml`. `python3 tools/structured_index_check.py --help` |
| [`storage_connector.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/storage_connector.py) | Manifest validator plus Python reference drivers for local folders and WebDAV. An operator approves each write from a terminal outside any agent session. `python3 tools/storage_connector.py approve storage-connector.json update-01.md context.md` |
| [`replay_harness.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/replay_harness.py) | Runs the 8 canonical behavioral regression invariants. `wayslate replay --json` |
| [`task_threads.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/task_threads.py) | Atomic project/`WorkContext` task thread ledger. `wayslate thread list --project atlas --work-context rehearsal` |
| [`handoff_preflight.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/handoff_preflight.py) | Four-part Active Blocker Protocol and handoff manifest verifier. `wayslate handoff-check handoff.json` |
| [`execution_plan.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/execution_plan.py) | Lowest-sufficient execution plan and policy composer without mandatory `SeatContext`. `wayslate plan --policy policy.json --env env.json --task task.json` |
| [`onboarding.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/onboarding.py) | Resumable first-run onboarding and deterministic `L0-L4` blueprint generator. `wayslate onboard --help` |
| [`ephemeral_workspace.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/ephemeral_workspace.py) | Explicit cleanup of individually owned scratch files (never blind directory trees). `wayslate clean --plan` |
| [`host_awareness.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/host_awareness.py) | Reports configured local host observations and peer reachability. `wayslate where --json` |
| [`fleet_dashboard.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/fleet_dashboard.py) | Read-only local Git inventory from a `projects.toml` registry. `wayslate fleet --check` |
| [`peer_drift.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/peer_drift.py) | Pure, read-only classification of peer Git drift evidence. `python3 tools/peer_drift.py --help` |
| [`framework_evolution.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/framework_evolution.py) | Observes and classifies semantic framework evolution channels. `python3 tools/framework_evolution.py --help` |
| [`rollout_upgrade.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/rollout_upgrade.py) | Release rollout engine for registered consumer repositories. `wayslate rollout --check-update .` |
| [`upstream_lock.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/upstream_lock.py) | Versioned, backward-compatible consumer upstream lockfile reader and writer. Use load_lock and write_lock to read canonical or legacy lockfiles and detect duplicates. |
| [`build_skills_index.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/build_skills_index.py) | Generates `SKILLS_INDEX.md` with direct raw GitHub URLs. Maintainers run python3 tools/build_skills_index.py to rewrite SKILLS_INDEX.md. Inspect the diff before committing. |
| [`build_zipapp.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/build_zipapp.py) | Builds the self-contained single-file `wayslate.pyz` zipapp. `python3 tools/build_zipapp.py --output dist/wayslate.pyz` |
| [`wayslate_http.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/wayslate_http.py) | Sends private request bodies and credentials strictly to the configured endpoint. Use open_direct for endpoint requests where redirects must be refused. |

## 4. Cooperative Team Guards (`modules/team/tools/`)

| Tool and source | Purpose and entry point |
| --- | --- |
| [`cooperative_branch_guard.py`](https://github.com/RavenEibu/wayslate/blob/main/modules/team/tools/cooperative_branch_guard.py) | Checks single-checkout, provider identity, and contributor `user/<login>` branch ownership. `python3 modules/team/tools/cooperative_branch_guard.py --help` |
| [`cooperative_mr.py`](https://github.com/RavenEibu/wayslate/blob/main/modules/team/tools/cooperative_mr.py) | Previews and creates draft PRs/MRs and verifies exact-commit human review evidence. `python3 modules/team/tools/cooperative_mr.py --help` |
| [`forge.py`](https://github.com/RavenEibu/wayslate/blob/main/modules/team/tools/forge.py) | Authenticated GitHub and GitLab REST operations for team workflows. Use Forge through the cooperative review tools for authenticated remote operations. |
| [`goal_check.py`](https://github.com/RavenEibu/wayslate/blob/main/modules/team/tools/goal_check.py) | Tracks bounded goals through declarative local file checks. `python3 modules/team/tools/goal_check.py --help` |
| [`install_cooperative_hooks.py`](https://github.com/RavenEibu/wayslate/blob/main/modules/team/tools/install_cooperative_hooks.py) | Installs clone-local Git hooks backed by a committed tool snapshot. `python3 modules/team/tools/install_cooperative_hooks.py --help` |
| [`pre_push_check.py`](https://github.com/RavenEibu/wayslate/blob/main/modules/team/tools/pre_push_check.py) | Guards Git pushes and reports task and receipt advisories for the pushed commit. `python3 modules/team/tools/pre_push_check.py --help` |
| [`receipt_schema.py`](https://github.com/RavenEibu/wayslate/blob/main/modules/team/tools/receipt_schema.py) | Unified `wayslate-user-receipt/v1` codec, validator, and legacy activity reader bundled into hook snapshots. Use parse_receipt_record and make_unified_receipt from cooperative hook scripts. |
| [`single_checkout.py`](https://github.com/RavenEibu/wayslate/blob/main/modules/team/tools/single_checkout.py) | Verifies the repository has exactly one registered primary checkout. `python3 modules/team/tools/single_checkout.py --help` |
| [`team_common.py`](https://github.com/RavenEibu/wayslate/blob/main/modules/team/tools/team_common.py) | Shared configuration, Git inspection, and local state helpers. Use load_config to read the clone’s team settings before evaluating a guard. |
| [`team_receipt.py`](https://github.com/RavenEibu/wayslate/blob/main/modules/team/tools/team_receipt.py) | Publishes optional, self-reported continuity receipts for the authenticated contributor. `python3 modules/team/tools/team_receipt.py --help` |
| [`write_authorization_check.py`](https://github.com/RavenEibu/wayslate/blob/main/modules/team/tools/write_authorization_check.py) | Evaluates a bounded repository write intent against a human approval record. `python3 modules/team/tools/write_authorization_check.py --help` |
