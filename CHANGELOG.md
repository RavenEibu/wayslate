# Changelog

## 0.20.0

There is no `0.19.0` release. This one covers everything since `0.18.0`.

- **From a lesson to a live rule:**
  - Added `wayslate rules list` and `wayslate rules add TEXT --global|--workspace PATH`. Team workspaces get a proposal instead of a direct edit.
  - `wayslate apply` is one transaction. It checks each linked lesson against its digest, commits the patch, its archive and its lessons together, and restores all of them if the commit fails.
  - `wayslate learn -m` never reads standard input, so it returns even when an agent leaves a pipe open.
  - `wayslate review nominate --help` now lists the values the command accepts.
- **One workspace layout:**
  - `wayslate start` adopts existing folders and drives (`CONTEXT.md`, `RULES.md`, `Proposals/`) without adding a second state file. Two spellings of the same file are reported as `WORKSPACE_AMBIGUOUS`.
  - `check`, `doctor`, `route`, `ask`, and `rules` find the companion `<project>-context` workspace from the code repository, its subdirectories, and its linked worktrees.
  - The read-only starting mode is now written `MODE = READ_ONLY`. `MODE = AUDIT` is still accepted.
- **Retrieval you can rely on:**
  - Times, ratios, image tags and links (`17:00`, `python:3.12`, `mailto:`) no longer hide the text around them.
  - Standing rules are indexed and lead matching answers. Proposals, candidates, raw lessons and patches stay out of the index.
  - New solo projects are private to your login. `--mode team` projects are shared.
- **Every client treated the same:**
  - Installed clients are detected instead of assumed. `gemini-cli` and `antigravity` are now separate.
  - Added opt-in `wayslate sync --rules`, which copies your approved rules into each client's global file. It counts the clients that share a file, skips symbolic links and refuses blocks edited by hand.
  - `wayslate mcp` gained `--read-only`, `--shared-only`, Gemini CLI and Antigravity installs, `wayslate_rules_list`, `wayslate_review_list` and redacted previews. An install from `wayslate.pyz` starts that same file.
- **Safer storage writes:** `commit_approved` needs a single-use operator receipt for the exact proposal, target and revision. WebDAV listing is bounded, `offline_cache = false` is enforced, and the cache removes only files it created.
- **Rollout and teams:**
  - Lockfiles use `framework/upstream.lock.json`. Older names and fields are still read and kept.
  - Rollout stops on missing kit files or conflicts, restores your branch, isolates errors per repository and exits non-zero on failure.
  - Team receipts share one format, `wayslate-user-receipt/v1`.
- **Skills:** Added the `audit` skill, fixed broken skill metadata, removed provider bias, and labeled the first-party catalog as Apache-2.0.
- **Privacy, tests and packaging:**
  - Removed private provenance from the published docs, and `tools/manifest_check.py` now rejects it.
  - Tests run in a temporary profile and never touch your real home or client folders. Ten end-to-end journeys cover start, learning, retrieval, upgrade, storage, MCP and portable folders.
  - The version has a single source, the wheel, sdist and `wayslate.pyz` carry the same runtime files, and all five examples pass `wayslate check`.
  - Added `tools/dev/release_audit.py`. CI runs it in strict mode and now covers Python 3.13. Releases attach `wayslate.pyz` to the GitHub Release, separate from the PyPI files.
- **Documentation and website:**
  - Rewrote the beginner path in `README.md`, `START_WITH_AI.md` and the site: what Day 1 is really like, three pieces to remember, what to say, and what always waits for your yes.
  - Documented adopting a chat workspace, companion folders, standing rules and `sync --rules` in both the repository and the site, and corrected outdated setup, search and stop-hook descriptions.
- **Upgrade notes:**
  - Run `wayslate upgrade`. It always refreshes `rules/core.md` and keeps `rules/user.md`, your own skills and kit files you edited.
  - The search index rebuilds itself on the first question. An MCP server started with `--read-only` asks you to run `wayslate index update` instead.
  - Existing search roots keep their visibility, and `0.18.0` registered solo projects as shared. Set `visibility = "private"` and `owner` in `config/knowledge.toml` to change one.
  - `[providers.gemini]` still works and stands for both `gemini-cli` and `antigravity`. Skill links move from `~/.gemini/antigravity-cli/skills` to `~/.gemini/config/skills`.
  - Scripts that call `commit_approved` need an approval first: `python3 tools/storage_connector.py approve MANIFEST PROPOSAL TARGET`.
  - Update consumer repositories with `wayslate rollout`. Your `context.md`, decisions and custom rules stay untouched.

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
