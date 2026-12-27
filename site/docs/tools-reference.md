# Tools and safety guards

> The Python scripts in `tools/` and the Git guards for teams (`modules/team/tools/`), with their source, how to run them and which ones no command uses.

- **For:** Developers who want to read, run or reuse the code behind a command.
- **You get:** A link to each source file and its entry point.

HTML page: `tools-reference.html`

## Why deterministic tools instead of prompts?

A prompt asks a model to remember a rule. A tool applies it the same way every time, and you can test its answer. That is why finding the right file, checking a citation and stopping a risky action are code.

Use [the CLI](cli-reference.md) for everyday tasks. The tables link each implementation to its source and show a command or Python interface. Run relative script paths from a Wayslate checkout. A row that starts with **Library only** is reached by no command. It runs as a script or an import, and a module without a script part can exit silently without checking anything. A row that starts with **Used by `wayslate replay`** runs only there.

## Trace a decision from request to evidence

Imagine a teammate asks whether retries can create duplicate invoices. From a checkout, locate the task first and inspect its structure before reading more.

```text
wayslate route --root examples/team --query invoice-idempotency
wayslate slice examples/team/tasks/invoice-idempotency/current.md --outline
wayslate doctor examples/team
```

Expect project `billing-api` and task `tasks/invoice-idempotency/current.md`. Resolve that path inside the example folder. Use a heading from the outline with `--section` to inspect the exact text. The doctor checks the workspace. To establish whether the service actually rejects duplicates, you still need runtime evidence.

## 1. Routing, discovery & context compilation (`tools/`)

| Tool and source | Purpose and entry point |
| --- | --- |
| [`route_context.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/route_context.py) | Deterministic project and task routing against `CONTEXT.toml`.<br>`wayslate route --root . --check` |
| [`bounded_discovery.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/bounded_discovery.py) | Read-only enrollment hints from one explicitly approved directory.<br>`wayslate discover --root . --max-depth 2 --max-files 100` |
| [`context_compiler.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/context_compiler.py) | **Library only.** For client builders. Deterministic context compiler: pure, non-authorizing planning over host-bound snapshots.<br>Use ContextPlan to inspect the selected inputs and why an optional module was deferred. |
| [`context_slice.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/context_slice.py) | Deterministic, literal Markdown capsule slicer with verified line bounds and SHA-256 digests.<br>`wayslate slice context.md --outline` |
| [`output_profile.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/output_profile.py) | **Used by `wayslate replay`.** Output token profiles and delta-first compaction verifier (forbids silent truncation).<br>`python3 tools/output_profile.py --help` |
| [`partition_evidence.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/partition_evidence.py) | **Library only.** Partitions JSON arrays or JSONL streams into byte-bounded chunks.<br>`python3 tools/partition_evidence.py --help` |

## 2. Authority, evidence, freshness & privacy gates (`tools/`)

| Tool and source | Purpose and entry point |
| --- | --- |
| [`authority_workspace.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/authority_workspace.py) | **Used by `wayslate replay`.** Authority-first routing and operator-selected executors.<br>Use plan and select_executor to distinguish the source of truth from the machine doing the work. |
| [`evidence_claim_gate.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/evidence_claim_gate.py) | **Used by `wayslate replay`.** Fail-closed gate preventing promotion of administrative reports into runtime claims.<br>`python3 tools/evidence_claim_gate.py --help` |
| [`evidence_contracts.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/evidence_contracts.py) | **Library only.** Validates bounded evidence contracts using built-in read-only local probes.<br>`python3 tools/evidence_contracts.py --help` |
| [`work_context_freshness.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/work_context_freshness.py) | **Used by `wayslate replay`.** Provider-neutral `WorkContext` freshness gate (`STABLE`, `REVISION_BOUND`, `RUNTIME_SNAPSHOT`, `VOLATILE`).<br>`python3 tools/work_context_freshness.py --help` |
| [`source_coherence.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/source_coherence.py) | **Library only.** Inspects Git source/remote topology and gates material source actions.<br>`python3 tools/source_coherence.py --help` |
| [`response_checkpoint.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/response_checkpoint.py) | **Library only.** Deterministic response checkpoint independent of provider or topology. The GenX client uses it.<br>Use ResponseFinalizer to check required writes before publishing a response. |
| [`context_epoch.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/context_epoch.py) | **Library only.** Pure `uint64` context epoch codec and monotonic transition verifier.<br>`python3 tools/context_epoch.py --help` |
| [`profile_fit.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/profile_fit.py) | Says whether a workspace's first read fits the model window you declared in `[model] context_tokens`; advice only, never inferred.<br>`wayslate doctor .` |
| [`privacy_project.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/privacy_project.py) | Projects structured JSON without rewriting immutable commit/hash provenance.<br>`wayslate privacy-check --help` |
| [`synthetic_answer_citation_gate.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/synthetic_answer_citation_gate.py) | Literal citation coverage and staleness checker for retrieved answers.<br>Use check_packet on synthetic fixtures. For live drafts use wayslate ask --check. |
| [`secret_patterns.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/secret_patterns.py) | **Library only.** What a token, a payment card or an address with a password looks like, in one list for the search index, the outgoing scan, lessons, the journal and `wayslate check`.<br>`wayslate rules scan-output --staged` |
| [`eval_integrity.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/eval_integrity.py) | **Library only.** Checks evaluation bundles against independent holdout pins.<br>`python3 tools/eval_integrity.py --help` |

## 3. Diagnostics, hygiene, packaging & lifecycle (`tools/`)

| Tool and source | Purpose and entry point |
| --- | --- |
| [`manifest_check.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/manifest_check.py) | Validates `MANIFEST.toml` and scans the tree for secrets or private markers. Run before every commit.<br>`python3 tools/manifest_check.py` |
| [`context_doctor.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/context_doctor.py) | Read-only semantic diagnostics for projects, storage connectors, team state, and `$WAYSLATE_HOME`.<br>`wayslate doctor .` |
| [`context_lint.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/context_lint.py) | Read-only mechanical checks for context repositories.<br>`wayslate check .` |
| [`structured_index_check.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/structured_index_check.py) | Verifies declared structured-index row counts in `CONTEXT.toml`.<br>`python3 tools/structured_index_check.py --help` |
| [`text_files.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/text_files.py) | **Library only.** Reads UTF-8 files with or without a byte order mark, and the YAML frontmatter of notes.<br>Use read_utf8_bom_safe and parse_frontmatter. |
| [`storage_connector.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/storage_connector.py) | Checks the manifest of a [storage connector](storage-overview.md): its fields, inline secrets and the storage boundary. The drivers for local folders and WebDAV are [an example in the repository](https://github.com/RavenEibu/wayslate/tree/main/examples/storage-connector).<br>`wayslate doctor .` |
| [`replay_harness.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/replay_harness.py) | Runs the 8 canonical behavioral regression invariants.<br>`wayslate replay --json` |
| [`task_threads.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/task_threads.py) | Atomic project/`WorkContext` task thread ledger.<br>`wayslate thread list --project atlas --work-context rehearsal` |
| [`handoff_preflight.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/handoff_preflight.py) | Four-part Active Blocker Protocol and handoff manifest verifier.<br>`wayslate handoff-check handoff.json` |
| [`execution_plan.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/execution_plan.py) | Lowest-sufficient execution plan and policy composer without mandatory `SeatContext`.<br>`wayslate plan --policy policy.json --env env.json --task task.json` |
| [`onboarding.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/onboarding.py) | Onboarding in stages that you can stop and resume. Writes `deployment.json`, the workspace files and three profiles.<br>`wayslate onboard --help` |
| [`ephemeral_workspace.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/ephemeral_workspace.py) | Explicit cleanup of individually owned scratch files (never blind directory trees). Reads them from `.wayslate-state/ephemeral.json` in your home, which nothing writes for you.<br>`wayslate clean --plan` |
| [`host_awareness.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/host_awareness.py) | Reports configured local host observations and peer reachability.<br>`wayslate where --json` |
| [`fleet_dashboard.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/fleet_dashboard.py) | Read-only local Git inventory from a `projects.toml` registry.<br>`wayslate fleet --check` |
| [`peer_drift.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/peer_drift.py) | **Library only.** Pure, read-only classification of peer Git drift evidence.<br>`python3 tools/peer_drift.py --help` |
| [`framework_evolution.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/framework_evolution.py) | **Library only.** Observes and classifies semantic framework evolution channels.<br>`python3 tools/framework_evolution.py --help` |
| [`rollout_upgrade.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/rollout_upgrade.py) | Release rollout engine for registered consumer repositories.<br>`wayslate rollout --check-update .` |
| [`upstream_lock.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/upstream_lock.py) | Versioned, backward-compatible consumer upstream lockfile reader and writer.<br>Use load_lock and write_lock to read canonical or legacy lockfiles and detect duplicates. |
| [`build_skills_index.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/build_skills_index.py) | Generates `SKILLS_INDEX.md` with direct raw GitHub URLs.<br>Maintainers run python3 tools/build_skills_index.py to rewrite SKILLS_INDEX.md. Inspect the diff before committing. |
| [`build_zipapp.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/build_zipapp.py) | Builds the self-contained single-file `wayslate.pyz` zipapp.<br>`python3 tools/build_zipapp.py --output dist/wayslate.pyz` |
| [`packaging.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/packaging.py) | **Library only.** The list of what ships. The wheel and `wayslate.pyz` are built from it.<br>`python3 tools/dev/release_audit.py` compares the finished files with it. |
| [`wayslate_http.py`](https://github.com/RavenEibu/wayslate/blob/main/tools/wayslate_http.py) | Sends private request bodies and credentials strictly to the configured endpoint.<br>Use open_direct for endpoint requests where redirects must be refused. |

## 4. Cooperative team guards (`modules/team/tools/`)

| Tool and source | Purpose and entry point |
| --- | --- |
| [`cooperative_branch_guard.py`](https://github.com/RavenEibu/wayslate/blob/main/modules/team/tools/cooperative_branch_guard.py) | Checks single-checkout, provider identity, and contributor `user/<login>` branch ownership.<br>`python3 modules/team/tools/cooperative_branch_guard.py --help` |
| [`cooperative_mr.py`](https://github.com/RavenEibu/wayslate/blob/main/modules/team/tools/cooperative_mr.py) | Previews and creates draft PRs/MRs and verifies exact-commit human review evidence.<br>`python3 modules/team/tools/cooperative_mr.py --help` |
| [`forge.py`](https://github.com/RavenEibu/wayslate/blob/main/modules/team/tools/forge.py) | Authenticated GitHub and GitLab REST operations for team workflows.<br>Use Forge through the cooperative review tools for authenticated remote operations. |
| [`goal_check.py`](https://github.com/RavenEibu/wayslate/blob/main/modules/team/tools/goal_check.py) | Tracks bounded goals through declarative local file checks.<br>`python3 modules/team/tools/goal_check.py --help` |
| [`install_cooperative_hooks.py`](https://github.com/RavenEibu/wayslate/blob/main/modules/team/tools/install_cooperative_hooks.py) | Installs clone-local Git hooks backed by a committed tool snapshot.<br>`python3 modules/team/tools/install_cooperative_hooks.py --help` |
| [`pre_push_check.py`](https://github.com/RavenEibu/wayslate/blob/main/modules/team/tools/pre_push_check.py) | Guards Git pushes and reports task and receipt advisories for the pushed commit.<br>`python3 modules/team/tools/pre_push_check.py --help` |
| [`receipt_schema.py`](https://github.com/RavenEibu/wayslate/blob/main/modules/team/tools/receipt_schema.py) | Unified `wayslate-user-receipt/v1` codec, validator, and legacy activity reader bundled into hook snapshots.<br>Use parse_receipt_record and make_unified_receipt from cooperative hook scripts. |
| [`single_checkout.py`](https://github.com/RavenEibu/wayslate/blob/main/modules/team/tools/single_checkout.py) | Verifies the repository has exactly one registered primary checkout.<br>`python3 modules/team/tools/single_checkout.py --help` |
| [`team_common.py`](https://github.com/RavenEibu/wayslate/blob/main/modules/team/tools/team_common.py) | Shared configuration, Git inspection, and local state helpers.<br>Use load_config to read the clone’s team settings before evaluating a guard. |
| [`team_receipt.py`](https://github.com/RavenEibu/wayslate/blob/main/modules/team/tools/team_receipt.py) | Publishes optional, self-reported continuity receipts for the authenticated contributor.<br>`python3 modules/team/tools/team_receipt.py --help` |
| [`write_authorization_check.py`](https://github.com/RavenEibu/wayslate/blob/main/modules/team/tools/write_authorization_check.py) | Evaluates a bounded repository write intent against a human approval record.<br>`python3 modules/team/tools/write_authorization_check.py --help` |

## 5. Removed in `0.27.0`

No `wayslate` command used these parts. The tag `v0.26.0` still has them.

- `phase_context_plan.py`: use `wayslate route` and `wayslate slice`.
- `tools/init/` (`framework_setup.py` and `workspace_mapper.py`): use `wayslate start`, `wayslate init` and `wayslate fleet`.
- `tools/dev/context_budget_probe.py`: use `wayslate doctor` with a declared `[model]` window.
- `seat_state.py`, `local_state.py` and `modules/capabilities/`: nothing replaces them. For the state of nearby repositories, use `wayslate fleet`.
