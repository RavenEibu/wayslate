# Changelog

## 0.18.0

- **Fast-learning CLI ergonomics:**
  - Added `wayslate learn SLUG -m/--message TEXT` (normalized trailing newline matching stdin/MCP deduplication, preserving secret scanning exit 3 and rejecting empty or conflicting stdin+flag input).
  - Added `wayslate review list --inbox` returning `{"candidates": [...], "pending": [...]}` with symlink guards and one-line summaries while keeping default `wayslate review list` JSON array output unchanged.
  - Exported `EVERYDAY_COMMANDS` and `build_parser()` in `tools/wayslate/__main__.py` and updated `HELP_EPILOG` to list `rules` and `gate`.
- **Fast-learning loop, action-time rules recall, and generic skill parity:**
  - Added a bounded 9-line Action-Time Rules Card to `core/AI_BOOTSTRAP.template.md` (mapped 1:1 to `core/CORE_RULES.md`, tested <= 7,600 B under the 8,000 B `ROOT_BOOTSTRAP_BUDGET`), plus one-tap solo learning (`save / tweak / skip`), session-end batching, optional Day-1 3-question quick profile, explicit automatic vs. always-ask tables, and capability-map search before blocking.
  - Fixed `improve/SKILL.md` so `rules/user.md` is a first-class diff target alongside `skills/` and `library.md` (append-only, concise, never editing `rules/core.md`).
  - Folded sanitized generic engineering, privacy, and communication safeguards into 15 active skills and `docs/learnings.md`, regenerating `SKILLS_INDEX.md` pinned to `v0.18.0`.
- **Pre-rendered human & AI documentation site (`tools/site/build.py`) and Level-0 onboarding:**
  - Added `docs/site-navigation-plan.md` and a stdlib-only deterministic site generator producing pre-rendered per-section HTML (`site/docs/<slug>.html`), clean Markdown alternates (`site/docs/<slug>.md`), a pre-rendered `site/docs.html` index with 3-form legacy hash redirects + "Section not found" alert, `site/llms.txt` (<= 8 KB), 27B-friendly `site/llms-full.txt` (<= 50 KB), and deterministic `site/sitemap.xml`, enforced in CI via `tools/site/build.py --check`.
  - Added Level-0 beginner guide (`site/docs/new-to-wayslate.html` + `.md`) explaining Day 1 vs. Month 1 growth, Context vs. Rules vs. Skills vs. Proposals, Automatic vs. Always-Ask, and 8 copyable everyday phrases; restructured `README.md`, `START_WITH_AI.md`, `docs/README.md`, and `docs/cli.md` by knowledge level.
  - Completed sentence-case jargon-free navigation, build-computed counts, direct `wayslate.pyz` release download link, enterprise email-client disclosure, split footer, and version-pinned raw setup URLs (`v0.18.0`).
- **Upgrade notes:** `core/AI_BOOTSTRAP.template.md`, `core/CORE_RULES.md`, `core/PROACTIVE_LOOP.md`, `SKILLS_INDEX.md`, and updated active skills change managed SHA-256 hashes for consumer repositories; update via `wayslate rollout` (your project `context.md`, decisions, and custom rules stay untouched).

## 0.17.1

- Detect decorated and linked attribution footers (emoji, quote or list markers, links, "Generated with/by", "Assisted by") in `wayslate gate message`.
- Widen the closed private-method catalog (tone, length, detail level, step order, clarifying questions, language) and let a project declare its own closed-list methods.
- Add `wayslate gate guard`, an optional tool-call guard that keeps approval state, Git hooks and workspace settings read-only for agents, and refuse `gate approve` inside an agent session.
- Resolve embedded kit paths during consumer updates so managed hashes and the lock stay in step.

## 0.17.0

- Establish Wayslate as the primary framework and keep predecessor history for provenance.
- Validate optional private methods against accepted project choices with `wayslate rules`.
- Add `wayslate gate` and trusted edit and Git hook examples for protected products.
- Exclude work deployments from general rollouts and prohibit outbound transfers.
- Expand searchable user guides and require explicit manual package publication.

## 0.16.1

- **Universal privacy hardening:**
  - Added non-blocking `LOCAL_USER_PATH` warning in `tools/context_lint.py` (run by `wayslate check`) to catch accidental workstation user paths (`/home/<user>/`, `/Users/<user>/`, `C:\Users\<user>\`) before sharing or publishing a repository, while ignoring standard synthetic placeholders.
  - Hardened companion context linking in `tools/wayslate/start.py` to emit portable POSIX relative paths (`../<repo>`) and omit `path` rather than writing an absolute workstation path across Windows drives; updated the first `wayslate start` prompt to invite a name or public alias.
  - Sanitized remaining personal repository names in historical extraction notes under `docs/` to neutral synthetic aliases.

## 0.16.0

- **Companion `<project>-context` layout for code repositories (`wayslate start`, `START_WITH_AI.md`):**
  - `wayslate start [REPO]` now detects code repositories (`pyproject.toml`, `package.json`, `Cargo.toml`, `go.mod`, `Makefile`, `src/`, `.github/workflows/`, etc.) and recommends/uses a separate sibling `<project>-context` workspace by default (`--layout auto|companion|inline`, `--context-repo PATH`), linking the code repository via `[[sources]]` in `CONTEXT.toml` while keeping the code repository clean.
  - Personal and non-code workspaces (empty folders, notes, Google Drive, Notion) stay in a single inline workspace by default.
  - Updated `START_WITH_AI.md`, `docs/cli.md`, and `site/` so cloud and zero-CLI AI chats follow the same `<project>-context` vs. inline convention.

## 0.15.0

- **Passive update detection (default for all users):**
  - Added non-blocking passive update detection (`wayslate rollout --check-update [REPO]` and `wayslate check --check-updates`): compares a consumer workspace's `framework/upstream.lock.json` (or `CONTEXT.toml` `[framework]`) against the latest Wayslate version (local kit or optional upstream check with short timeout; fails open / silent when offline so it never blocks work).
  - Updated `core/PROACTIVE_LOOP.md` and `modules/skills-learning/skills/rollout-upgrade/SKILL.md` so any AI (including web chats with no CLI) notices when a workspace is behind the latest Wayslate release and offers a one-line upgrade prompt in plain language.
- **Release rollout updater (`wayslate rollout`):**
  - Added `contracts/adoption-registry.schema.json`, stdlib-only `tools/rollout_upgrade.py`, CLI command `wayslate rollout`, portable skill `modules/skills-learning/skills/rollout-upgrade/SKILL.md`, and documentation in `docs/rollout.md`.
  - Enforces a strict allowlist (`status: "active"` and `excluded: false`) plus scope and regex exclusion barriers; never touches unregistered, archived, or excluded repositories.
  - Supports multi-version jumps by collecting intermediate `CHANGELOG.md` upgrade notes in ascending SemVer order, temporary-clone fallback for repositories without a local checkout (`PENDING_NO_CLONE` on clone failure), framework-only updates that preserve consumer content and flag local-edit conflicts, per-repo `merge_policy` (`pr_only` default vs explicit `auto_merge`), and registry updates with Markdown/JSON rollout reports.

## 0.14.1

- **Plain language by default & generalist skills:**
  - Added `explain-simply` as an active skill and promoted plain-language communication to the default baseline in `core/CORE_RULES.md` and `core/PROACTIVE_LOOP.md`: communicate in everyday language without unnecessary programming/tooling jargon while respecting the user's professional domain vocabulary, expanding into explicit technical detail on request.
  - Added `client-questionnaire` active skill for drafting prioritized, jargon-free questionnaires for external clients, partners, or stakeholders in the recipient's language.
  - Added `one-by-one-triage` active skill (and documented minimal-input triage in `core/PROACTIVE_LOOP.md`) for resolving deterministic work first and triaging remaining ambiguities one per turn with `A (Recommended) / B / C` options and a batch shortcut.
- **Deterministic routing (`CONTEXT.toml` `[aliases]`):**
  - Added optional `[aliases]` table support in `tools/route_context.py` so voice-dictation typos and colloquial terms expand cleanly to canonical terms before matching projects, topics, and specialists.

## 0.14.0

- **Upgrade notes**
  - Rebuild existing knowledge indexes with `wayslate index build` to apply the new secret screening policy. Only configure an embedding endpoint trusted to process visible source text.
  - Unattended `apply` requires `--yes`. When using `--candidate`, bind the reviewed patch using `review decide --patch PATCH`.
  - Provider copies with legacy markers or local edits are preserved. Review them manually before replacing them.
  - Storage writes require `approved_apply` for commits. Supply the previous revision for updates. Omit it only when creating a new target. WebDAV requires a strong ETag for updates and direct endpoints without redirects.

- **Security & packaging hardening (P0):**
  - `wayslate check` and MCP `wayslate_check` never execute scripts from target repositories; always run Wayslate's bundled `manifest_check.py --root`.
  - Serialized MCP subcommand execution (`_SUBCOMMAND_LOCK`) and moved `argparse` parsing inside redirected buffers to eliminate HTTP response cross-talk and stdio stream corruption.
  - Hardened MCP HTTP with `Host`, `Origin`, and `Content-Type: application/json` validation, and restricted `wayslate_slice` / `wayslate_ask_check(draft_path)` to allowed workspace/home/knowledge roots.
  - Hardened `wayslate.pyz` cache extraction to a user-owned `0o700` directory with atomic staging and SHA-256 verification.
  - `wayslate init-home` / `wayslate start` initializes Git in `WAYSLATE_HOME` so `wayslate apply` works on fresh setups; guarded against reserved `home` root collisions and non-Latin project slug collisions.
  - Cleaned wheel namespace (`site-packages` contains only `wayslate`) and included `SKILLS_INDEX.md`, `LICENSE`, and `modules/private-state/seat_state.py` in `MANIFEST.in` / `setup.py` / `build_zipapp.py`.
- **Retrieval & hygiene:**
  - Excluded dependency trees (`node_modules/`, `venv/`, `dist/`, `build/`, `target/`, `vendor/`, `__pycache__/`) by default in `modules/knowledge/store.py`.
  - Kept Markdown headings attached to their body paragraph, added CJK substring/bigram search, and added optional zero-dep `OpenAICompatibleEmbeddings` (Ollama / llama.cpp / vLLM `/v1/embeddings`) with RRF hybrid reranking.
  - Expanded secret scanning (`AIza`, `ya29.`, `sk_live_`, `hf_`, `Bearer`, DB URLs) in `learn` and knowledge indexing; made `ask --check` strictly read-only by default; respected retired skills in `init-home` and MCP; `team-status` exits `2` on `CONFLICT` and supports `--include-remote` + `--write-receipt`.
- **Multi-client 2026 & lifecycle:**
  - Added `wayslate mcp --install / --uninstall` for Claude Desktop, Claude Code, Cursor, Windsurf, Codex (TOML), VS Code/Copilot, OpenCode, and Zed, upgraded MCP protocol to `2025-03-26`, and exposed `wayslate_where`, `wayslate_fleet`, and `wayslate_team_status`.
  - Added `wayslate init --adapters all|copilot,cursor,windsurf`, Windows copy fallback (`.wayslate-managed`) + `wayslate sync --unsync`, `wayslate upgrade`, interactive diff preview + `--candidate` review gate on `wayslate apply`, `wayslate skills install`, and 3-OS CI (`ubuntu`, `macos`, `windows`).
- **Executable BYO-Storage, UX & Apache-2.0:**
  - Implemented executable `LocalFsConnector` and `WebDavConnector` drivers (`open_connector()`) for all 6 BYO-Storage primitives.
  - Organized CLI around 8 everyday commands + `wayslate gov <cmd>`, added `start --minimal`, `--tokens` budget + `short_ref` citations for local 27B models, refined `detect_gpu()` for compute GPUs, and published under **Apache License 2.0**.

## 0.13.0

- Route external-owner topics and surface matching specialist roles from `CONTEXT.toml`.
- Add `wayslate where` for optional host probes and `wayslate fleet` for read-only Git inventory and registry coverage.
- Add `wayslate team-status` for local branch drift and committed contributor receipts with monotonic epochs and two learning scopes.
- Validate declared storage boundaries and write private seat transitions to an append-only WAL, with continued support for existing event logs.
- Partition evidence into bounded, verified JSON chunks and check declared structured-index row counts.

## Unreleased (0.11.0 / Final Gen candidate)

- **Core rules & user-evolved rules:** Added `core/CORE_RULES.md` universal baseline seeded to `$WAYSLATE_HOME/rules/core.md` alongside user-grown `$WAYSLATE_HOME/rules/user.md` and `rules/AGENTS.md` via `wayslate init-home`.
- **Gen11 Adaptive Context Compiler (#46) & Context Epoch (#33):** Ported `tools/context_compiler.py` (with P1 Rule Cards, strict/assisted fidelity, and non-advancing `RULES_ONLY` recovery), `tools/context_epoch.py`, and optional `uint64` `epoch` in `contracts/work-context.schema.json`.
- **Core docs, contracts & cross-platform baseline (F-025, F-037):** Completed all 15+ core documents (`FRAMEWORK.md`, `EVOLUTION.md`, `EVIDENCE.md`, `SOURCE_COHERENCE.md`, `FRESHNESS.md`, `AUTHORITY.md`, `RESPONSE_CHECKPOINT.md`, `CONTEXT_COMPILER.md`, `PRIVACY_PROJECTION.md`, `BENCHMARK_INTEGRITY.md`, `TOOLING_BASELINE.md`), `docs/history/`, `.gitattributes`, `tools/evidence_contracts.py`, and `tools/peer_drift.py`.
- **Unified `wayslate` CLI (24 stdlib-only subcommands):** `init-home`, `init`, `onboard`, `preflight`, `route`, `check`, `doctor`, `discover`, `privacy-check`, `plan`, `handoff-check`, `thread`, `clean`, `replay`, `learn`, `review`, `apply`, `sync`, `skills`, `lang`, `goal`, `route-log`, `index`, `ask`.
- **Diagnostics & governance (F-017, F-027, #17, #18):** Added `context_lint.py`, read-only `context_doctor.py`, `bounded_discovery.py`, `privacy_project.py`, and `eval_integrity.py` with `benchmark-evaluation.schema.json`.
- **Onboarding, learning, threads, cleanup, handoff, execution plan & replay (F-015, F-016, F-021, F-022, F-028, F-029, F-033, F-036, #12, #13, #15, #23):** Added resumable `onboarding.py`, unified `upstream-lock.schema.json`, steward review decision receipts, task thread lifecycle, ephemeral workspace cleanup, 4-part blocker handoff preflight, SeatContext-free execution planner, output token profiles, optional private-state reconciliation & ACL gateway adapters, and 8-case behavioral replay harness.
- **Skills & knowledge (F-038):** 29 active generic skills + `cooperative-sync`, 99-skill MIT catalog, 102 distilled learnings (`docs/learnings.md`), and rebuildable SQLite FTS5 / BM25 knowledge retrieval (`modules/knowledge/`).
- **Team module & examples:** Ported and generalized cooperative team tooling (`modules/team/`), synthetic examples (`individual/`, `creative/`, `team/`, `architecture/`), and full traceability matrix (`docs/features-matrix.md`).
- 2026-12-17: Initial repository skeleton and 0.10.0 milestone (`kit/0.10.0`).
