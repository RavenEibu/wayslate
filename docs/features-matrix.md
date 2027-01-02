# Feature coverage matrix

Traceability of every planned framework feature (`F-001` to `F-038`), program issue (`#12` to `#46`), and adoption/packaging surface to its concrete contracts, tools, CLI subcommands, skills, and automated tests in Wayslate.

Looking for how to use a feature? Start at the [documentation hub](README.md). This page maps features to code and tests for maintainers.

## Core rules and user-evolved rules

Wayslate separates universal baseline rules from rules that grow around each person:

- **Core rules (`core/CORE_RULES.md` -> `$WAYSLATE_HOME/rules/core.md`):** Universal invariants for any user, any domain, and any AI provider (language, route-before-loading, `EVIDENCE != AUTHORIZATION`, plan-before-change, human-governed learning, privacy/secret hygiene, independent verification, lowest-sufficient-model routing).
- **User rules (`$WAYSLATE_HOME/rules/user.md`):** Rules generated from verified lessons (`/learn` -> `/improve` / `wayslate review` -> `wayslate apply`) or saved directly with `wayslate rules add --global` after your yes. Never overwritten by updates.
- **Project rules (`RULES.md` and `AI_BOOTSTRAP.md` inside each workspace):** Domain- or repository-specific constraints; stricter project rules win.

## Planned features (`F-001` to `F-038`)

The status says what reaches the code today. [`ARCHITECTURE.md`](ARCHITECTURE.md#enforced-guidance-or-library) has it for each script and schema.

| Status | Meaning |
|---|---|
| Live | An everyday or setup command, a hook or the MCP server uses it |
| Governance | A command that is also under `wayslate gov` uses it |
| Replay only | Only `wayslate replay` runs it |
| Library | Runs as a script or an import. No command reaches it |
| Checkout | Works from a source checkout only. No package carries it |
| Dormant | Only its test calls it |
| Legacy | Needs the older layout, which no command creates |
| Removed | Its code left in `0.27.0`. The row names what stays |

| ID | Feature | Role in Wayslate | Status | Concrete surfaces | Verification |
|---|---|---|---|---|---|
| F-001 | Persistent SeatContext | Optional private-state adapter | Dormant. Its writer is removed | `modules/private-state/seat-context.schema.json` | `tests/framework/test_onboarding.py` |
| F-002 | Durable WorkContext | Core | Schema: Legacy. Checker: Replay only | `contracts/work-context.schema.json`, `tools/work_context_freshness.py` | `tests/framework/test_work_context_*.py` |
| F-003 | DurableDelta / WAL / recovery | Optional private-state adapter | Removed | `contracts/durable-delta.schema.json` | `tools/dev/release_audit.py` |
| F-004 | Workspace mapper | Core | Removed. Replaced by `start`, `init` and `onboard` | `tools/wayslate/start.py`, `tools/onboarding.py` | `tests/test_start.py`, `tests/framework/test_onboarding.py` |
| F-005 | Multi-environment seat | Optional adapter | Legacy | `contracts/environment.schema.json`, `modules/private-state/` | `tests/framework/test_onboarding.py` |
| F-006 | Capability provider authority | Core | Replay only | `core/AUTHORITY.md`, `tools/authority_workspace.py` | `tests/framework/test_authority_and_checkpoint.py` |
| F-007 | Execute-or-handoff progression | Core + CLI | Governance | `tools/handoff_preflight.py`, `wayslate handoff-check` | `tests/framework/test_handoff_preflight.py` |
| F-008 | Source/remote/checkout coherence | Core | Library | `core/SOURCE_COHERENCE.md`, `tools/source_coherence.py` | `tests/framework/test_source_coherence*.py` |
| F-009 | Evidence-layer claim gate | Core | Replay only | `core/EVIDENCE.md`, `tools/evidence_claim_gate.py`, `claim-calibrate` skill | `tests/framework/test_evidence_claim_gate.py` |
| F-010 | Framework evolution + adoption | Core | Library. The live upgrade path is `rollout` | `docs/history/EVOLUTION.md`, `contracts/evolution.schema.json`, `contracts/upstream-lock.schema.json`, `tools/framework_evolution.py` | `tests/framework/test_framework_evolution.py` |
| F-011 | Mandatory evolutionary capture | Module | Live | `modules/skills-learning/skills/learn/`, `tools/wayslate/learn.py` | `tests/test_cli.py` |
| F-012 | Shared/private authority boundary | Core + module | `ask`: Live. `privacy-check`: Governance | `modules/private-state/`, `modules/knowledge/query.py`, `tools/privacy_project.py` | `modules/knowledge/tests/test_knowledge.py`, `tests/framework/test_privacy_project.py` |
| F-013 | Private seat cursor | Optional adapter | Removed | `modules/private-state/seat-context.schema.json` | `tests/framework/test_onboarding.py` |
| F-014 | Single-to-multi migration | Optional adapter | Live | `contracts/deployment-v2.schema.json`, `tools/onboarding.py` | `tests/framework/test_onboarding.py` |
| F-015 | Rich First Run | Core + CLI | Live | `contracts/{work,methodology,ai-collaboration}-profile.schema.json`, `tools/onboarding.py`, `wayslate onboard` | `tests/framework/test_onboarding.py` |
| F-016 | Shadow learning + steward review | Module + CLI | Live | `contracts/{learning-candidate,steward-decision}.schema.json`, `wayslate review`, `promotion-review` skill | `tests/framework/test_steward_review.py` |
| F-017 | Semantic context doctor | Core + CLI | Live | `tools/context_doctor.py`, `tools/context_lint.py`, `tools/storage_connector.py`, `wayslate doctor`, `wayslate check` | `tests/framework/test_context_doctor.py`, `tests/framework/test_context_lint.py` |
| F-018 | Feature genealogy | Docs + manifest | Documentation | `MANIFEST.toml`, `docs/features-matrix.md` | `tools/manifest_check.py` |
| F-019 | Provider/domain-neutral extraction | Core | Live | `MANIFEST.toml`, `tools/manifest_check.py`, `examples/` | `tools/manifest_check.py` |
| F-020 | Environment-scoped capability readiness | Core + CLI | Governance | `contracts/environment.schema.json`, `tools/execution_plan.py`, `wayslate plan` | `tests/framework/test_execution_plan.py` |
| F-021 | Shared optimistic reconciliation | Optional adapter | Replay only | `modules/private-state/reconcile.py` | `modules/private-state/tests/test_optional_adapters.py` |
| F-022 | Identity/ACL/Gateway | Optional adapter | Gateway: Replay only. `forge.py`: Checkout | `modules/private-state/acl_gateway.py`, `modules/team/tools/forge.py` | `modules/private-state/tests/test_optional_adapters.py`, `tests/framework/test_revocation.py` |
| F-023 | Private seat registry | Optional adapter | Dormant. `onboard --private-state` writes the file and nothing reads it | `modules/private-state/seat-context.schema.json` | `tests/framework/test_onboarding.py` |
| F-024 | Progressive context routing | Core + CLI | Live | `core/DISCOVERY_ROUTING.md`, `tools/route_context.py`, `wayslate route` | `tests/framework/test_route_context.py` |
| F-025 | Bounded evidence contracts | Core | Library | `tools/evidence_contracts.py` | `tests/framework/test_interactive_evidence_contracts.py` |
| F-026 | Deterministic independent acceptance | Core | Library. Search uses one function of the citation gate | `tools/synthetic_answer_citation_gate.py`, `tools/eval_integrity.py` | `tests/framework/test_synthetic_answer_citation_gate.py` |
| F-027 | Approved-root bounded discovery | Core + CLI | Governance | `tools/bounded_discovery.py`, `wayslate discover` | `tests/framework/test_bounded_discovery.py` |
| F-028 | Task thread lifecycle | Core + CLI | Governance | `contracts/task-thread.schema.json`, `tools/task_threads.py`, `wayslate thread` | `tests/framework/test_task_threads.py` |
| F-029 | Replay & regression harness | Core + CLI | Governance | `contracts/replay-case.schema.json`, `tools/replay_harness.py`, `wayslate replay`, `tests/replay_fixtures/` | `tests/framework/test_replay_harness.py` |
| F-030 | Safe bounded write & receipts | Core + module | `response_checkpoint.py`: Library. Receipts: Checkout | `core/SAFE_WRITE.md`, `tools/response_checkpoint.py`, `modules/team/tools/team_receipt.py` | `modules/team/tests/test_team.py`, `tests/framework/test_authority_and_checkpoint.py` |
| F-031 | Provider adapter replaceability | Core + CLI | Live | Thin `AGENTS.md`/`CLAUDE.md`/`GEMINI.md` adapters, `wayslate init`, `wayslate sync` | `tests/test_cli.py` |
| F-032 | Branch lifecycle / anti-sprawl | Core + module | Guard: Checkout. `peer_drift.py`: Library | `modules/team/tools/cooperative_branch_guard.py`, `tools/peer_drift.py` | `modules/team/tests/test_team.py`, `tests/framework/test_peer_drift.py` |
| F-033 | Ephemeral workspace lifecycle | Core + CLI | Governance | `contracts/ephemeral-workspace.schema.json`, `tools/ephemeral_workspace.py`, `wayslate clean`, `workspace-hygiene` skill | `tests/framework/test_ephemeral_workspace.py` |
| F-034 | Exact-head human merge gate | Module | Checkout | `modules/team/tools/cooperative_mr.py`, `cooperative-sync` skill | `modules/team/tests/test_team.py` |
| F-035 | User-branch cooperative topology | Module | Checkout | `modules/team/tools/cooperative_branch_guard.py`, `install_cooperative_hooks.py`, `write_authorization_check.py`, `goal_check.py` | `modules/team/tests/test_team.py` |
| F-036 | Active blocker protocol | Core + CLI | Governance | `contracts/{blocker-packet,execution-handoff}.schema.json`, `tools/handoff_preflight.py`, `wayslate handoff-check`, `unblock-handoff` skill | `tests/framework/test_handoff_preflight.py` |
| F-037 | Cross-platform tooling baseline | Core | Live | `.gitattributes`, `core/TOOLING_BASELINE.md`, UTF-8/LF checks in `tools/context_doctor.py` | `tests/framework/test_context_doctor.py` |
| F-038 | Derived relationship graph / RAG | Module + CLI | Live | `modules/knowledge/`, `wayslate index`, `wayslate ask`, `docs/knowledge.md` | `modules/knowledge/tests/test_knowledge.py` |

## Program issues (`#12` to `#46`)

| Issue | Scope | Status | Concrete surfaces | Verification |
|---|---|---|---|---|
| `#12` | Execution plan without mandatory SeatContext | Governance | `contracts/execution-policy.schema.json`, `tools/execution_plan.py`, `wayslate plan` | `tests/framework/test_execution_plan.py` |
| `#13` | Topology-aware new-user preflight | Live | `tools/onboarding.py`, `wayslate preflight` | `tests/framework/test_onboarding.py` |
| `#15` | Deterministic blueprint/scaffold + expert profile | Live | `contracts/expert-profile.schema.json`, `tools/onboarding.py`, `wayslate init` | `tests/framework/test_onboarding.py`, `tests/test_cli.py` |
| `#16` | Persistent execution continuity | Removed | The format of a record: `contracts/durable-delta.schema.json` | `tools/dev/release_audit.py` |
| `#17` | Benchmark & evaluation integrity | Library | `core/BENCHMARK_INTEGRITY.md`, `contracts/benchmark-evaluation.schema.json`, `tools/eval_integrity.py` | `tests/framework/test_eval_integrity.py` |
| `#18` | Provenance-preserving privacy projection | Governance | `core/PRIVACY_PROJECTION.md`, `tools/privacy_project.py`, `wayslate privacy-check`, `privacy-gate` skill | `tests/framework/test_privacy_project.py` |
| `#22` | Sufficient & fresh context retrieval | Search and routing: Live. Freshness: Replay only. Compiler: Library | `modules/knowledge/`, `tools/route_context.py`, `tools/work_context_freshness.py`, `tools/context_compiler.py` | `modules/knowledge/tests/test_knowledge.py` |
| `#23` | Output token profiles & compaction verifier | Replay only. The skill: Live | `tools/output_profile.py`, `compact-capsule` skill | `tests/framework/test_output_profile.py` |
| `#33` | Context Epoch (`uint64`) | Library | `tools/context_epoch.py`, `contracts/work-context.schema.json` (`epoch`) | `tests/framework/test_context_epoch.py` |
| `#46` | Adaptive context compiler + P1 Rule Cards / fidelity / recovery (Python library, not a `wayslate` command) | Library | `core/CONTEXT_COMPILER.md`, `tools/context_compiler.py` | `tests/framework/test_context_compiler.py` |

## Adoption, BYO-Storage, diagnostics, and packaging (PR #4)

| Surface | Scope | Concrete surfaces | Verification |
|---|---|---|---|
| Zero-CLI start & 3-level ladder | Start from any AI chat without terminal or Git; scale to CLI and team gates using the same files | `START_WITH_AI.md`, `README.md`, `examples/personal-gdrive/` | `tests/test_proactive_loop_docs.py`, `wayslate doctor examples/personal-gdrive` |
| Proactive per-turn loop & auto-skills | Automatic `CONTEXT` updates on material turns, conversational lesson/skill proposals, multi-user team surfaces | `core/PROACTIVE_LOOP.md`, `START_WITH_AI.md`, `tools/route_context.py` | `tests/test_proactive_loop_docs.py`, `tests/framework/test_route_context.py` |
| Execution topology & privacy presets | `CHAT_ONLY` to `HYBRID` modes, `PRIVACY_FIRST` to `CLOUD_FIRST` presets, sizes for local models, `L0` to `L4` layers | `core/EXECUTION_TOPOLOGY.md`, `site/js/docs-data.js` | `node --check site/js/docs-data.js`, `tools/manifest_check.py` |
| BYO-Storage connectors | Pluggable backend contract (`wayslate-storage-connector/v1`), cross-provider MCP bindings, inline-secret blocking | `contracts/storage-connector.schema.json`, `core/STORAGE_CONNECTORS.md`, `tools/storage_connector.py`, `examples/storage-connector/` | `tests/test_storage_connector_contract.py`, `tests/framework/test_context_doctor.py`, `tests/test_storage_approvals.py` |
| Full-environment `wayslate doctor` | `$WAYSLATE_HOME` health (`--home`), storage connector validation, `.git/wayslate-team.toml` checks, vendored catalog filtering | `tools/context_doctor.py`, `tools/context_lint.py`, `tools/wayslate/doctor.py` | `tests/framework/test_context_doctor.py`, `wayslate doctor .` |
| Deterministic capsule slicing | Read-only `--outline`, `--section`, `--lines`, `--shallow`, and fail-closed `--max-bytes` literal extraction for 27B/bounded models | `tools/context_slice.py`, `tools/wayslate/slice_cmd.py`, `wayslate slice` | `tests/framework/test_context_slice.py` |
| One-command install & CI | Pure-stdlib wheel packaging (`pipx` / `uv tool` / `pip install -e .`) with bundled kit assets and GitHub Actions CI | `pyproject.toml`, `setup.py`, `.github/workflows/ci.yml` | Isolated venv wheel smoke test in CI, `tests/test_cli.py` |
| Non-Git & multi-task examples | Complete Google Drive starter workspace + multi-contributor `tasks/<id>/current.md` and `candidates/` layout | `examples/personal-gdrive/`, `examples/team/tasks/`, `examples/README.md` | `wayslate doctor examples/personal-gdrive`, `wayslate route --root examples/team --check` |
| Documentation site | Static GitHub Pages landing and searchable docs site (light and dark themes, readable without JavaScript). It deploys only when the release tag it links to exists | `site/`, `.github/workflows/pages.yml` | `node --check site/js/docs-data.js`, `node --check site/js/app.js`, `tests/test_examples_and_release_audit.py` |

## Added in `0.20.0`

| Surface | Scope | Concrete surfaces | Verification |
|---|---|---|---|
| One workspace layout | `start` adopts chat workspaces (`CONTEXT.md`) without a duplicate `context.md`; `WORKSPACE_AMBIGUOUS` on two spellings | `tools/wayslate/start.py`, `tools/wayslate/init_project.py` | `tests/test_unified_workspace.py`, `tests/test_e2e_journeys.py` |
| Companion discovery | `check`, `doctor`, `route`, `ask`, and `rules` find `<project>-context` from the code repository; optional untracked pointer | `companion_for` in `tools/wayslate/common.py`, `.wayslate-state/companions.toml`, `--link-code-pointer` | `tests/test_unified_workspace.py`, `tests/test_companion_context_layout.py` |
| Standing rules loop | `rules list`, `rules add` with human confirmation, team proposals, `learn -m`, transactional `apply` | `tools/wayslate/standing_rules.py`, `tools/wayslate/apply.py`, `tools/wayslate/learn.py` | `tests/test_closed_loop_rules.py` |
| Opt-in rule copies | `sync --rules` with one managed block, symlink refusal and shared-file owner counting | `tools/wayslate/rule_blocks.py`, `tools/wayslate/sync.py` | `tests/test_closed_loop_rules.py` |
| Rules that reach every AI | A global rules file for 22 clients, `sync --rules --to FILE` for any other, `rules export` as a text to paste, stamps, `rules copies` and `rules remove`. Checked inside 12 real programs with a scripted model. The other files come from their documentation | `tools/wayslate/hook_clients.py`, `tools/wayslate/rule_copies.py`, `tools/wayslate/rule_blocks.py`, `docs/every-ai.md` | `tests/test_rule_copies.py`, `tests/test_live_rules.py` (opt-in) |
| Read-only default and `audit` skill | `MODE = READ_ONLY` (`MODE = AUDIT` still accepted) and evidence-graded audits | `core/CORE_RULES.md`, `tools/context_lint.py`, `modules/skills-learning/skills/audit/` | `tests/test_unified_workspace.py`, `tests/test_generalist_skills_and_aliases.py` |
| Unicode owner identity | Names, aliases and logins in any script | `tools/wayslate/lang.py`, `config/humans.toml` | `tests/test_unified_workspace.py` |
| Neutral client detection | Installed clients are detected and none is preferred; `gemini-cli` and `antigravity` are separate | `tools/wayslate/common.py`, `config/providers.toml` | `tests/test_closed_loop_rules.py` |
| Release audit | Version parity, packaging leaks, zipapp smoke, examples, schemas and site | `tools/dev/release_audit.py` | `tests/test_examples_and_release_audit.py` |

## Added in `0.21.0`

| Surface | Scope | Concrete surfaces | Verification |
|---|---|---|---|
| Lite and Full profiles, and two prompts for a chat | One file format. Full Web prompt with a first turn within 32,000 bytes and a self-contained Lite Web prompt, `--profile lite` with a 1,000-byte `AI_BOOTSTRAP.md` and a 2048-byte `ask` budget, in-place upgrade with `--profile full` | `START_WITH_AI.md`, `tools/wayslate/floor.py`, `tools/wayslate/init_project.py`, `examples/personal-lite/` | `tests/test_021_profiles_and_help.py` |
| Help by task | `wayslate help [topic or command]` in plain language | `tools/wayslate/help_cmd.py` | `tests/test_021_profiles_and_help.py` |
| Search that updates itself | `ask` and `wayslate_ask` refresh the index first, opt out with `auto_update = false` or `--no-auto-update`, no disk writes with `--read-only` | `tools/wayslate/index.py`, `tools/wayslate/ask.py`, `modules/knowledge/store.py` | `tests/test_auto_update.py` |
| Autonomy with opt-out | Twelve automatic skills, each with an off switch. Core rules and human approval always apply | `tools/wayslate/floor.py`, `config/autonomy.toml`, `wayslate rules list` | `tests/test_0201_floor_and_autonomy.py` |
| Rule copies offered by `start` | Preview, then yes by default. `--no-sync-rules` and `--no-sync` opt out, symbolic links are skipped, and the newest rules are kept under the size limit | `tools/wayslate/start.py`, `tools/wayslate/rule_blocks.py` | `tests/test_021_edge_fixes.py`, `tests/test_0201_floor_and_autonomy.py` |
| Scripted review decisions | `review decide --yes` after a person agreed to that exact decision | `tools/wayslate/review.py` | `tests/test_0201_floor_and_autonomy.py` |
| Rollout statuses | Stops on downgrades, a stale base, unreachable origins and version formats it cannot edit | `tools/rollout_upgrade.py`, `docs/rollout.md` | `tests/test_021_rollout_and_cli_hardening.py`, `tests/test_rollout_upgrade.py` |
| Skill use, not mentions | `skills usage` counts invocations and lists mentions apart | `tools/wayslate/skills.py` | `tests/test_0201_floor_and_autonomy.py` |
| Release ceilings | Byte limits on the rules floor, the Lite bootstrap, the Full Web prompt and the Lite Web prompt, and whole skill descriptions | `tools/dev/release_audit.py` | `tests/test_examples_and_release_audit.py` |

## Added in `0.22.0`

| Surface | Scope | Concrete surfaces | Verification |
|---|---|---|---|
| Client hooks | Neutral hook definitions (`tool-guard`, `prompt-cards`, `reload-start`, `reload-compact`, `draft-review`), data-driven client adapters, `--dry-run`, `--portable wayslate.pyz`, and user hook-file protection | `tools/wayslate/hooks.py`, `tools/wayslate/hook_clients.py`, `tools/wayslate/agent_guard.py` | `tests/test_hooks.py`, `tests/test_hooks_wiring.py`, `tests/test_adapter_guard.py` |
| Prompt cards, reload & non-hook fallback | Topic-matched rule cards (`rules card`), start/compaction reload (`rules reload`), and MCP rule cards for clients without hooks | `tools/wayslate/rules.py`, `tools/wayslate/mcp_server.py` | `tests/test_rule_cards.py`, `tests/test_rules_reload.py`, `tests/test_cards_without_hooks.py` |
| Personal controls, draft & output checks | Hardening-only user controls (`controls.toml`), audience draft review without disclosing terms (`rules review-draft`), and outgoing diff/message scanning (`rules scan-output`) | `tools/wayslate/controls.py`, `tools/wayslate/drafts.py`, `tools/wayslate/outputscan.py` | `tests/test_user_controls.py`, `tests/test_draft_review.py`, `tests/test_output_scan.py` |
| Protected checkouts, commit format & verified slices | `gate guard --protect-repo` by resolved path and remote, which checks receipts for commits and pushes without spending them, write classes, typed commit/branch format policy, and `slice` source verification | `tools/wayslate/receipts.py`, `tools/wayslate/agent_guard.py`, `tools/wayslate/write_gate.py`, `tools/context_slice.py` | `tests/test_protect_repo.py`, `tests/test_commit_format.py`, `modules/team/tests/test_team.py`, `tests/test_slice_repo.py` |
| Command index, symlink sync & diagnostics | Need-to-command index in `route`, `sync --rules` through symlinks with confirmation, `PROFILE_FIT`, `copied/installed/connected` in `doctor`, and `wayslate selfcheck` | `tools/wayslate/command_index.py`, `tools/wayslate/sync.py`, `tools/profile_fit.py`, `tools/context_doctor.py`, `tools/wayslate/selfcheck.py` | `tests/test_command_index.py`, `tests/test_closed_loop_rules.py`, `tests/test_sync_links_portable.py`, `tests/test_profile_fit.py`, `tests/test_selfcheck.py` |
| Two-axis matrix & release policy | Lite/Full × installed/portable test matrix and docs, `docs/releasing.md`, offline `rollout --audit-release`, and published-release rollout gate | `tests/_matrix.py`, `docs/releasing.md`, `tools/wayslate/release_policy.py`, `tools/rollout_upgrade.py` | `tests/test_profile_matrix.py`, `tests/test_release_policy.py`, `tests/test_published_rollout.py` |

## Added in `0.23.0`

| Surface | Scope | Concrete surfaces | Verification |
|---|---|---|---|
| Lite wording for small models | First reads in order, `Never invent missing values.`, `Seen once:` only for repeatable procedures, still at most 1,000 bytes with any opt-outs. Text from earlier releases is replaced, and personal lines stay | `tools/wayslate/floor.py`, `examples/personal-lite/` | `tests/test_021_profiles_and_help.py` |
| Built-in output checks | `rules scan-output` finds payment cards (whole or masked), private keys and well-known tokens with no terms configured, and never shows the value | `tools/wayslate/outputscan.py` | `tests/test_output_scan.py` |
| Structure of `CONTEXT.md` | `check` and `doctor` warn about a second frontmatter block or a repeated `##` heading | `tools/context_lint.py`, `tools/context_doctor.py` | `tests/test_context_structure.py` |
| Starter rule cards | Four cards for frequent mistakes of small models | `templates/cards.toml` | `tests/test_starter_cards.py` |
| pi adapter | Extension that runs the guard, the cards and the reload, checked inside pi 1.7.0 and 1.11.0. The guard also protects `.pi/`, and `PI_CODING_AGENT` marks an agent session | `clients/pi/`, `tools/wayslate/hook_clients.py` | `tests/test_pi_extension.py`, `tests/test_agent_guard.py` |

## Changed in `0.23.1`

| Surface | Scope | Concrete surfaces | Verification |
|---|---|---|---|
| Rules card and core rule 7 | Closing step, no tool calls written as text, `TASK_CHECKPOINT_BLOCKED` in the card, and withheld values that are never repeated | `core/AI_BOOTSTRAP.template.md`, `core/CORE_RULES.md` | `tests/test_proactive_loop_docs.py` |
| Answer check without a pack | `ask --check` and `wayslate_ask_check` explain the missing pack without a path | `tools/wayslate/ask.py` | `tests/test_021_release_retrieval.py`, `tests/test_mcp_hardening.py` |
| Hints that work | `PROFILE_TOO_LARGE` suggests a new Lite folder, and `HOOKS_NOT_CONNECTED` names the client | `tools/profile_fit.py`, `tools/context_doctor.py` | `tests/test_profile_fit.py`, `tests/test_hooks.py` |
| One context file | The starter card names both spellings and edits the one that exists | `templates/cards.toml` | `tests/test_starter_cards.py` |
| Chat starter text | A test pins the text that `start --profile lite` recognizes, whatever release its links name | `START_WITH_AI.md`, `tools/wayslate/init_project.py` | `tests/test_021_release_workspace.py` |

## Added in `0.24.0`

| Surface | Scope | Concrete surfaces | Verification |
|---|---|---|---|
| Audited active skills | Every command, option, field and example a skill shows is checked against the CLI, descriptions stay within 320 bytes, and skills say what to do in a chat with no tools | `modules/skills-learning/skills/`, `modules/team/skills/` | `tests/test_skill_commands.py` |
| Catalog outside the first read | `SKILLS_INDEX.md` links to a generated catalog page, also offered as an MCP resource and version-checked | `tools/build_skills_index.py`, `modules/skills-learning/catalog/README.md`, `tools/wayslate/mcp_server.py`, `tools/wayslate/release_policy.py` | `tests/test_0201_floor_and_autonomy.py`, `tests/test_examples_and_release_audit.py`, `tests/test_mcp_server.py` |
| Optional skills `peer-threads` and `scrub-rehydrate` | Coordination of AI chats that work at the same time, and a reversible round trip of a private document. Inactive until activated | `modules/skills-learning/catalog/wayslate/` | `tests/test_peer_threads.py`, `tests/test_scrub_rehydrate.py` |
| Literal passwords and identifiers | `secret-value` in `scan-output` and `review-draft`, and opt-in `--identifiers` | `tools/wayslate/outputscan.py`, `tools/wayslate/drafts.py` | `tests/test_output_scan.py`, `tests/test_draft_review.py` |
| Checks that fail closed | Exit 2 when nothing was scanned or a named file or audience does not exist | `tools/wayslate/outputscan.py`, `tools/wayslate/drafts.py` | `tests/test_output_scan.py`, `tests/test_draft_review.py`, `tests/test_scrub_rehydrate.py` |
| Refused calls are reported | The refusal asks the model to say that the call did not run, and pi shows the person a notice | `tools/wayslate/agent_guard.py`, `clients/pi/wayslate.js` | `tests/test_agent_guard.py`, `tests/test_pi_extension.py` |
| Answer check that explains itself | `problem` with line, reason and tag, the question of the pack except with `--shared`, `UNKNOWN.`, and the short tag in text packs | `modules/knowledge/query.py`, `tools/wayslate/ask.py` | `tests/test_021_release_retrieval.py` |
| Complete entry size | `PROFILE_FIT` counts `CONTEXT.toml` and, in Full, the rules of the home | `tools/profile_fit.py` | `tests/test_profile_fit.py` |
| Guides by setup | Six ways to use AI and a team path, model results and first-read sizes, private documents, several chats at once | `site/src/nav.json`, `site/src/pages/choose-your-setup.html`, `local-models.html`, `private-documents.html`, `parallel-chats.html` | `tests/test_site_guides.py` |
| Accessible site | Landmarks, names, table captions, keyboard scrolling, contrast of both themes, and pages that work without JavaScript | `tools/site/build.py`, `site/css/style.css`, `site/js/app.js` | `tests/test_site_accessibility.py` |
| Bookmarks that last | A frozen list of page ids, section anchors, Markdown anchors and old links | `tests/fixtures/site_bookmarks.json` | `tests/test_site_accessibility.py` |

## Added in `0.25.0`

| Surface | Scope | Concrete surfaces | Verification |
|---|---|---|---|
| Names for how you run it | *Without commands* in a chat, or *with commands*, portable or installed. *Portable* names only `wayslate.pyz`, and old links still work | `START_WITH_AI.md`, `README.md`, `docs/cli.md`, `tools/wayslate/help_cmd.py`, `site/src/pages/` | `tests/test_site_markdown.py`, `tests/test_021_profiles_and_help.py` |
| Cloud machines and fresh clones | What a new machine lacks, in which order to bring it, and what an agent session cannot do | `docs/cli.md`, `site/src/pages/choose-your-setup.html` | `tests/test_e2e_journeys.py` |
| One limit for the Lite Web prompt | At most 2,500 bytes, the same in the guides and in the audit | `tools/dev/release_audit.py`, `START_WITH_AI.md` | `tests/test_examples_and_release_audit.py` |
| Exact files in the guard | A refusal names the files that an edit receipt has to list, for each patch of Codex, wrappers, redirections, `find`, `patch`, `xargs` and downloads too. Files that a command changes without naming them fit no receipt | `tools/wayslate/agent_guard.py` | `tests/test_protect_repo.py` |
| Merges, approvals and publishing | Merges name the reviewed commit. Exact receipts for releases, workflow and pipeline runs, repository settings and secrets, API calls and package registries. Approvals, manual jobs, `--admin` and `--auto` stay with a person, also through a connector | `tools/wayslate/agent_guard.py`, `tools/wayslate/write_gate.py` | `tests/test_protect_repo.py` |
| How the guard reads a command | One reader splits a command line as bash, zsh, `sh`, PowerShell or `cmd` does: quotes, comments, documents, comparisons, and the commands inside a word. The guard follows each `cd` through groups, branches, pipes and `&&`. A test compares it with the shells of the computer | `tools/wayslate/shell_reader.py`, `tools/wayslate/agent_guard.py` | `tests/test_shell_reader.py`, `tests/test_protect_repo.py` |
| Operations of each repository | A file that protects a repository without `require_receipt` means all four operations there, and no other file narrows it. `rules controls` lists them | `tools/wayslate/controls.py`, `tools/wayslate/agent_guard.py` | `tests/test_user_controls.py`, `tests/test_protect_repo.py` |
| Errors in controls | The message names the file and the key and never a value. Reads pass, and a reply is held once with the reason | `tools/wayslate/controls.py`, `tools/wayslate/agent_guard.py`, `tools/wayslate/drafts.py` | `tests/test_user_controls.py`, `tests/test_draft_review.py`, `tests/test_agent_guard.py` |
| Draft review in every turn | A reply is held once per turn, also for a client that sends a session ID and no turn ID | `tools/wayslate/drafts.py` | `tests/test_draft_review.py` |
| Rule changes in a pull request | `pr-check` lists the changed lines of rule files, with the list taken from the base commit, and compares what was merged with what was approved. Example files for GitHub and GitLab | `tools/wayslate/pr_check.py`, `templates/pr-check/`, `[pr_check]` in `CONTEXT.toml` | `tests/test_pr_check.py` |
| Hooks of Gemini CLI | Rules and cards go out as the JSON that the program gives to the model, and the draft review reads its reply. Checked inside 0.74.1 with a scripted model. CI uses the events of its documentation | `tools/wayslate/hook_clients.py`, `tools/wayslate/hooks.py`, `tools/wayslate/cards.py`, `tools/wayslate/reload.py` | `tests/test_hooks_wiring.py`, `tests/test_hooks.py` |
| Hooks that fail closed | A hook loads only its own command, and so does the MCP server. The guard refuses when it cannot answer in time, and when it cannot start: in a deleted folder, after any error, or with an older Python, which `hooks install` also checks. `hooks status` only reads | `tools/wayslate/__main__.py`, `tools/wayslate/hooks.py`, `tools/build_zipapp.py` | `tests/test_hooks.py` |
| Sessions and settings | Documented settings that a person exports do not count as an agent session, and a refusal names the variable | `tools/wayslate/hook_clients.py`, `tools/wayslate/agent_guard.py`, `modules/team/tools/team_common.py` | `tests/test_agent_guard.py`, `modules/team/tests/test_team.py` |
| Hooks inside the real clients | Inside Claude Code, Codex and Gemini CLI, the rules, the cards, the review and the MCP tools reach a scripted model, the guard stops a protected write by the editing tool of each, the journal notes each turn, and the rules return after a compaction where the client allows it. Opt-in, because it needs the programs | `tools/wayslate/hook_clients.py` | `tests/test_live_clients.py` |
| Draft review and journal in pi | The extension reviews every reply since the last request together, holds them at most once, through `agent_before_settle`, and notes both ends of a turn. Checked inside pi 1.7.0 and 1.11.0 with a scripted model. CI uses a stand-in | `clients/pi/wayslate.js` | `tests/test_pi_extension.py` |
| Settings of the forge | `pr-check --audit` reads the workflow, the reviewer, the required checks and who may skip them, with `gh` or `glab`. Only reads, and tested with recorded answers | `tools/wayslate/forge_settings.py` | `tests/test_pr_check.py` |
| Role of an account | The team tools report the role and warn when an AI session uses a maintainer account. *What stops whom* compares the limits | `modules/team/tools/forge.py`, `modules/team/tools/cooperative_branch_guard.py`, `core/AUTHORITY.md` | `modules/team/tests/test_team.py` |
| Bootstrap without asking | The reload hooks name `AI_BOOTSTRAP.md` and bring a short state file, `GEMINI.md` imports the bootstrap, Codex gets its rules back after compaction, and `hooks status` finds an outdated install | `tools/wayslate/reload.py`, `tools/wayslate/hook_clients.py`, `tools/wayslate/hooks.py`, `tools/wayslate/init_project.py`, `tools/context_doctor.py` | `tests/test_automatic_rules.py`, `tests/test_rules_reload.py`, `tests/test_hooks.py` |
| Rules that changed | The session start names the rule files that differ from the last session, once. No bytes when nothing changed | `tools/wayslate/reload.py` | `tests/test_rules_reload.py` |
| Companion rules in the code repository | Cards, reloads, the guard and the draft review use the companion's rules and `[controls]`, and `gate message` and `pr-check` its `[commit_format]` and `[pr_check]`. A `CONTEXT.toml` with only such tables in the code does not disconnect it, and a companion that is gone switches nothing off | `tools/wayslate/standing_rules.py`, `tools/wayslate/controls.py` | `tests/test_automatic_rules.py` |
| Answer check with a saved pack | `ask --check ANSWER --pack PACK`, also with `--read-only`. The index still decides what is valid | `tools/wayslate/ask.py` | `tests/test_021_release_retrieval.py` |
| Damaged search index | `index rebuild` replaces a file that SQLite cannot read. A healthy one is built again in place and keeps its vectors | `modules/knowledge/store.py`, `tools/wayslate/index.py` | `tests/test_021_release_retrieval.py` |
| Clearer output | Both streams keep their order in a pipe, Ctrl-C ends a question in one line, and `wayslate` alone shows the guide | `tools/wayslate/__main__.py` | `tests/test_021_rollout_and_cli_hardening.py` |
| Nothing set up yet | `ask` and `index` name the next step without a home and create none, `check` answers `NO_CONTEXT`, and `start` warns before it creates an empty companion | `tools/wayslate/common.py`, `tools/wayslate/check.py`, `tools/wayslate/start.py` | `tests/test_e2e_journeys.py`, `tests/test_021_release_workspace.py` |
| Work journal | Optional notes of each turn on this computer, with recovery of a turn that was cut off, and the `[LOG]` line for a chat | `tools/wayslate/journal.py`, `tools/wayslate/hooks.py`, `START_WITH_AI.md` | `tests/test_journal.py` |
| Literal passwords with a dot | `secret-value` also finds an unquoted value with a dot when the parts on both sides hold a digit. Attributes such as `settings1.value` pass | `tools/wayslate/outputscan.py` | `tests/test_output_scan.py` |
| Upgrade notes in a rollout | `rollout` shows the notes of every release again, also with a colon in their title | `tools/rollout_upgrade.py` | `tests/test_rollout_upgrade.py` |
| Binary files in the outgoing scan | `scan-output` reads the text in files that Git treats as binary or that `.gitattributes` marks `-diff`, also in UTF-16. The name of a deleted file does not count | `tools/wayslate/outputscan.py` | `tests/test_025_surgical_fixes.py` |
| Record of the installed hooks | A damaged record leaves only reads open and says so, a repeated install writes it again, and the usual client file is protected without it. The install names a home that is not the default one | `tools/wayslate/hooks.py`, `tools/wayslate/agent_guard.py` | `tests/test_025_surgical_fixes.py` |
| Commit formats that end in time | A template uses each field once and has at most three `word` or `text` fields in a row. Branch names stop at 400 characters, and `git branch` options that create nothing are not checked | `tools/wayslate/commit_format.py`, `tools/wayslate/agent_guard.py` | `tests/test_025_surgical_fixes.py` |
| Tokens in a workspace | `check` warns with `SECRET_LIKE_TOKEN` | `tools/context_lint.py` | `tests/test_025_surgical_fixes.py` |
| Dates in a question | `route` no longer reads the year of a dated note as a task, and names a routing file only when the registry does | `tools/route_context.py` | `tests/test_025_surgical_fixes.py` |
| Local model servers | Requests to this computer never use the proxy of the system | `tools/wayslate_http.py` | `tests/test_025_surgical_fixes.py` |
| A push with nothing to send | It passes in the hooks of the product guard, and in those of the team module after the identity check | `tools/wayslate/write_gate.py`, `modules/team/tools/pre_push_check.py`, `modules/team/tools/cooperative_branch_guard.py` | `tests/test_025_surgical_fixes.py`, `modules/team/tests/test_team.py` |
| Architecture page | Parts, entry points, state, trust boundaries, status of each script and schema, and what ships. A test compares its tables with the repository | `docs/ARCHITECTURE.md` | `tests/test_proactive_loop_docs.py` |

## Added in `0.26.0`

| Surface | Scope | Concrete surfaces | Verification |
|---|---|---|---|
| Links between notes | `[[wikilinks]]`, headings and frontmatter `aliases` inside one root, and up to two notes that link to a hit, as `BACKLINK`. Two candidates are no link | `modules/knowledge/relations.py`, `modules/knowledge/query.py` | `tests/test_026_retrieval.py` |
| Notes left out by tag | `exclude_tags` in a root, for the frontmatter, with tags below a tag. A `--shared-only` server does not read such a file either | `modules/knowledge/store.py`, `tools/wayslate/mcp_server.py` | `tests/test_026_retrieval.py` |
| Word forms | A second full-text table with English stems. Whole words count twice as much, and a shared answer never depends on private text | `modules/knowledge/store.py`, `modules/knowledge/query.py` | `tests/test_026_retrieval.py` |
| Recent files | `ask --since`, with dates and durations, by the time of the file. Standing rules stay | `tools/wayslate/ask.py` | `tests/test_026_retrieval.py` |
| Handoffs and companion sources | `handoffs/` of the home is searchable and private, and a companion context searches the registered roots that its `[[sources]]` name | `modules/knowledge/store.py`, `tools/wayslate/ask.py` | `tests/test_026_retrieval.py` |
| Embeddings in the configuration | `[embeddings]` in `config/knowledge.toml`, without the key itself, and `HOME_EMBEDDINGS_INVALID` in `doctor --home` | `modules/knowledge/embeddings.py`, `tools/context_doctor.py` | `tests/test_026_retrieval.py` |
| Every vector is ranked | No limit on stored vectors, a limit on new ones for each question, and `index embed` to prepare them without holding the index | `modules/knowledge/embeddings.py`, `tools/wayslate/index.py` | `tests/test_026_retrieval.py` |
| One list of secrets | The index, the outgoing scan, the journal, lessons and `check` read one file, with the new kind `credential-uri` | `tools/secret_patterns.py`, `modules/knowledge/secrets.py`, `tools/wayslate/outputscan.py`, `tools/context_lint.py` | `tests/test_026_foundation.py` |
| One table of clients | `hooks`, `mcp`, `sync`, `goal` and `init` share names and folders. `claude-code`, `GEMINI_CLI_HOME` and `XDG_CONFIG_HOME` count in all of them | `tools/wayslate/hook_clients.py` | `tests/test_026_foundation.py` |
| A home for each hook | `hooks run HOOK --home PATH`. Since `0.27.0`, `hooks install` writes it for a home that you moved | `tools/wayslate/hooks.py` | `tests/test_026_foundation.py` |
| One list of what ships | The wheel and `wayslate.pyz` are built from it, and the audit compares the finished files | `tools/packaging.py`, `setup.py`, `tools/build_zipapp.py`, `tools/dev/release_audit.py` | `tests/test_026_foundation.py` |
| Byte order marks and frontmatter | One reader for text files, also for the registry of `fleet` | `tools/text_files.py`, `tools/fleet_dashboard.py` | `tests/test_026_foundation.py` |
| Malformed input | `lang`, `handoff-check`, `replay`, `init --adapters` and the update check explain what is wrong. `doctor` compares IDs inside each table | `tools/wayslate/lang.py`, `tools/handoff_preflight.py`, `tools/replay_harness.py`, `tools/wayslate/init_project.py`, `tools/rollout_upgrade.py`, `tools/context_doctor.py` | `tests/test_026_foundation.py` |
| Guides for a vault and for remote use | An Obsidian vault next to a companion folder, MCP over Tailscale, ZeroTier or a LAN, and a comparison with agent-memory servers | `README.md`, `site/src/pages/storage-local.html`, `mcp-integration.html`, `choose-your-setup.html` | `tests/test_site_guides.py` |

## Added in `0.27.0`

| Surface | Scope | Concrete surfaces | Verification |
|---|---|---|---|
| Every client in one step | `connect` previews every file for skills, rules, the MCP server, the hooks and, with `--journal`, the journal, asks once, and keeps what you chose before. `--status`, `--disconnect`, and `--url` for a server elsewhere | `tools/wayslate/connect.py` | `tests/test_connect.py` |
| Hooks for all clients, and a home that moved | `hooks install` and `uninstall` take `--client all`. An install writes `--home` when the home is not `~/.wayslate`, and `doctor --home` reports `HOOKS_OTHER_HOME` | `tools/wayslate/hooks.py`, `tools/context_doctor.py` | `tests/test_hooks.py` |
| An Obsidian vault without flags | `start` knows the `.obsidian` folder, writes nothing into the vault, names it as `role = "obsidian_vault"` and registers it as a root | `tools/wayslate/start.py` | `tests/test_start.py` |
| Several MCP clients at once | Five files instead of one, output streams for each call, and no lock around the tools. A POSIX lock of SQLite survives other descriptors of the process | `tools/wayslate/mcp_server.py`, `mcp_policy.py`, `mcp_tools.py`, `mcp_http.py`, `modules/knowledge/store.py` | `tests/test_027_mcp_remote.py` |
| Packs by ID, and one project | `Pack-ID` in every answer, `ask --check --pack-id` and `pack_id`. `--project`, and `project`, `workspace` and `since` over MCP | `tools/wayslate/ask.py`, `tools/wayslate/mcp_tools.py` | `tests/test_027_mcp_remote.py` |
| Five tools for a small window | `mcp --profile lite` | `tools/wayslate/mcp_policy.py` | `tests/test_027_mcp_remote.py` |
| Names below a domain | `mcp --allow-host "*.ts.net"`. The operator reads why a name got a 403, and the client does not | `tools/wayslate/mcp_http.py` | `tests/test_027_mcp_remote.py` |
| MCP entries for all clients and for a server elsewhere | `mcp --install all`, and `--install CLIENT --url URL --token-env VAR`, which writes the name of the variable in the form of each client | `tools/wayslate/mcp_install.py`, `tools/wayslate/hook_clients.py`, `tools/wayslate/client_config.py` | `tests/test_027_mcp_remote.py` |
| From lessons to a proposal | `reflect` gathers lessons, recent work and rules in a byte budget and only reads. `reflect --make-patch` saves edited copies as a proposal that is linked to its lessons, and only from a terminal | `tools/wayslate/reflect.py`, `modules/skills-learning/skills/improve/` | `tests/test_reflect.py` |
| Notes of past work in an answer | `ask --include-journal` shows them below the evidence, and no check accepts one. `keep_days` in `config/journal.toml` | `tools/wayslate/journal.py`, `tools/wayslate/ask.py` | `tests/test_journal.py` |
| Two more MCP tools | `wayslate_journal`, which only shows with `--read-only`, and `wayslate_reflect`. Neither is in the lite profile or on a shared server | `tools/wayslate/mcp_tools.py` | `tests/test_027_mcp_remote.py` |
| Old parts removed | Seven parts that `0.26.0` announced. [What left](ARCHITECTURE.md#what-left-in-0270), and what to use instead | `tools/packaging.py`, `examples/storage-connector/`, `docs/history/EVOLUTION.md` | `tests/test_026_foundation.py`, `tests/test_storage_approvals.py` |

## Added in `0.28.0`

| Surface | Scope | Concrete surfaces | Verification |
|---|---|---|---|
| Native Antigravity hooks | `--client antigravity` (`agy`) wires `~/.gemini/config/hooks.json` under `"wayslate"` while keeping sibling named hooks; supports `tool-guard` (`--format json-decision`), `prompt-cards` and `reload-start` (`--format inject-steps`), `draft-review`, and the work journal | `tools/wayslate/hook_clients.py`, `hooks.py`, `agent_guard.py`, `cards.py`, `reload.py`, `drafts.py`, `journal.py`, `connect.py` | `tests/test_hooks.py`, `tests/test_hooks_wiring.py`, `tests/test_connect.py` |
| Fail-closed home and TOML hardening | `--shared-only` refuses dangling home/ancestor/config symlinks and explicit missing `WAYSLATE_HOME`; MCP tools return `isError` instead of `-32602`; `read_toml`, `doctor --home`, `check`, and `ask` catch deeply nested TOML cleanly; shared `git_alternate_object_dir` quoting in `pr-check` | `tools/wayslate/mcp_policy.py`, `mcp_tools.py`, `common.py`, `pr_check.py`, `tools/context_doctor.py` | `tests/test_027_mcp_remote.py`, `tests/test_pr_check.py`, `tests/framework/test_context_doctor.py` |
| English release policy and archive cleanup | `Type: MAJOR/MINOR/PATCH` release policy declarations, removal of archived `clients/genx/` and old generation labels, and `docs/context-slicing.html` | `tools/wayslate/release_policy.py`, `MANIFEST.toml`, `docs/releasing.md`, `site/src/pages/context-slicing.html` | `tests/test_release_policy.py`, `tools/manifest_check.py`, `tools/dev/release_audit.py` |

## Added in `0.29.0`

| Surface | Scope | Concrete surfaces | Verification |
|---|---|---|---|
| A setup with four cases | `start` opens with a menu for one project, several projects, one folder or an existing context, suggests one without knowing the language, previews every file and warns about a Git remote. `--case`, `--project-repo` and `--goal` say the same without a menu | `tools/wayslate/setup_cases.py`, `tools/wayslate/start.py`, `tools/wayslate/init_project.py` | `tests/test_start_cases.py`, `tests/test_start.py` |
| Setup by an assistant | `start --questions`, `--answers`, `--dry-run` and `--json`, with `MISSING_ANSWERS` and exit code 2 when a folder is not named | `tools/wayslate/setup_cases.py`, `tools/wayslate/start.py` | `tests/test_start_cases.py` |
| Unfinished merges and an empty registry | `check` and `doctor` fail on `MERGE_CONFLICT_MARKER`, and `check` on a `CONTEXT.toml` that lost its content | `tools/context_lint.py`, `tools/context_doctor.py`, `tools/wayslate/check.py` | `tests/test_check_unfinished.py` |
| File names that are not UTF-8 | Such a file stays out of the index and is named, and the rest is indexed. `unnamed_files` in the result of `index update` | `modules/knowledge/store.py`, `tools/wayslate/index.py` | `tests/test_index_file_names.py` |
| An answer without a saved pack | `ask` answers on a full disk or in a home that cannot be written, and says that no pack was saved | `tools/wayslate/ask.py` | `tests/test_ask_unsaved_pack.py` |
| Why a lesson was not committed | `learn` repeats what Git or the hook said, and explains what a slug needs | `tools/wayslate/learn.py`, `tools/wayslate/common.py` | `tests/test_learn_messages.py` |
| Journal notes from several sessions | One lock for every write, so that notes at the same moment do not replace each other. A write waits two seconds at most | `tools/wayslate/journal.py`, `tools/wayslate/common.py` | `tests/test_journal.py` |
| Tests in parallel | One process per test module and one shared `wayslate.pyz`, in both workflows. No package carries it | `tools/dev/run_tests.py`, `tests/_env.py` | `tests/test_ci_runner.py` |

## Commands without a feature ID

| Command | Scope | Concrete surfaces | Verification |
|---|---|---|---|
| `goal` | A goal tied to a command that proves it, and a stop hook for four clients | `tools/wayslate/goal.py` | `tests/test_cli.py` |
| `upgrade` | Refreshes the kit files of a Wayslate home and keeps your rules | `tools/wayslate/upgrade.py` | `tests/test_batch3_multiclient_lifecycle.py`, `tests/test_e2e_journeys.py` |
| `init-home` | Creates a Wayslate home with rules, skills and the catalog | `tools/wayslate/init_home.py` | `tests/test_cli.py` |
| `where` | Which computer this is, and which others answer | `tools/wayslate/where.py`, `tools/host_awareness.py`, `contracts/hosts.schema.json` | `tests/test_host_awareness.py` |
| `fleet` | Read-only Git inventory of registered repositories | `tools/wayslate/fleet.py`, `tools/fleet_dashboard.py` | `tests/test_fleet_dashboard.py` |
| `team-status` | Compares `user/*` branches and reads or writes activity receipts | `tools/wayslate/team_status.py`, `modules/team/git_coordination.py`, `contracts/user-receipt.schema.json` | `tests/test_team_coordination.py` |
| `route-log` | Logs which model and account did a task, with optional quota context and settlement | `tools/wayslate/route_log.py` | `tests/test_cli.py`, `tests/test_quota.py` |
| `quota` | Adaptive multi-agent quota-aware routing across 5-hour session and 7-day weekly windows (`wayslate quota`, `wayslate_quota` MCP tool) | `tools/wayslate/quota.py`, `tools/wayslate/mcp_tools.py`, `contracts/quota.schema.json` | `tests/test_quota.py`, `tests/test_quota_regressions.py`, `tests/test_021_release_rollout_and_mcp.py` |
| `gov` | One entry point for the ten governance commands | `tools/wayslate/__main__.py` | `tests/test_batch4_connectors_ux_license.py` |
| `mcp` | The MCP server, and its entry in a client | `tools/wayslate/mcp_server.py`, `tools/wayslate/mcp_tools.py`, `tools/wayslate/client_config.py` | `tests/test_mcp_server.py`, `tests/test_mcp_hardening.py`, `tests/test_027_mcp_remote.py` |
