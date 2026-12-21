# Wayslate Documentation

Choose the path that matches how you use Wayslate. Every level builds on the same files and rules.

## 1. Getting Started (By Experience Level)

| Experience level & goal | Read first |
|---|---|
| **Level 0 (New to AI):** plain-language overview of Day 1 vs. Month 1, Rules vs. Skills, automatic vs. always-ask, and everyday prompts | [New to AI? Start here (`site/docs/new-to-wayslate.md`)](../site/docs/new-to-wayslate.md) |
| **Level 1 (Everyday chat, no terminal):** start in Google Drive, Notion, Dropbox, or a local folder | [`START_WITH_AI.md`](../START_WITH_AI.md) and [`examples/personal-gdrive/`](../examples/personal-gdrive/README.md) |
| **Level 2 (CLI, MCP & teams):** install the CLI (`pipx` / `uv` / `pip`), connect MCP, or enable team guards | [`docs/cli.md`](cli.md) and [`modules/team/README.md`](../modules/team/README.md) |
| Browse synthetic reference workspaces (personal, team, creative, CAD) | [`examples/README.md`](../examples/README.md) |

## 2. Core Model & Architecture

| Topic | Document |
|---|---|
| Universal standing baseline rules (`rules/core.md`) | [`core/CORE_RULES.md`](../core/CORE_RULES.md) |
| Per-turn continuity loop, auto-learning, auto-skills, and multi-user surfaces | [`core/PROACTIVE_LOOP.md`](../core/PROACTIVE_LOOP.md) |
| Pluggable storage backends (`wayslate-storage-connector/v1`) and MCP bindings | [`core/STORAGE_CONNECTORS.md`](../core/STORAGE_CONNECTORS.md) |
| Execution modes (`CHAT_ONLY` to `HYBRID`), privacy presets, and 27B local floor | [`core/EXECUTION_TOPOLOGY.md`](../core/EXECUTION_TOPOLOGY.md) |
| Progressive context routing (`CONTEXT.toml`) | [`core/DISCOVERY_ROUTING.md`](../core/DISCOVERY_ROUTING.md) |
| Gen11 adaptive context compiler & rule cards | [`core/CONTEXT_COMPILER.md`](../core/CONTEXT_COMPILER.md) |
| Evidence, freshness, source coherence, privacy projection, safe writes | [`core/README.md`](../core/README.md) |

## 3. Retrieval, Languages & Teams

| Topic | Document |
|---|---|
| Local SQLite FTS5 / BM25 index and cited context packs (`wayslate index`, `wayslate ask`) | [`docs/knowledge.md`](knowledge.md) |
| English canonical rules + per-user automatic language detection (`wayslate lang`) | [`docs/i18n.md`](i18n.md) |
| Cooperative per-user Git branches, hooks, receipts, and human merge gates | [`modules/team/README.md`](../modules/team/README.md) |
| Release rollout updater for registered consumer repositories (`wayslate rollout`) | [`docs/rollout.md`](rollout.md) |

## 4. Reference & Traceability

- **[CLI Reference (`docs/cli.md`)](cli.md):** All 35 commands including `wayslate mcp`, `wayslate rules`, `wayslate gate`, `wayslate doctor --home`, and `wayslate slice`.
- **[Site Navigation Plan (`docs/site-navigation-plan.md`)](site-navigation-plan.md):** Human accessibility and AI crawlability architecture for `site/`.
- **[Feature Coverage Matrix (`docs/features-matrix.md`)](features-matrix.md):** Full traceability from `F-001` to `F-038`, program issues `#12` to `#46`, and PR #4 adoption surfaces to code and tests.
- **[Brand Identity (`docs/brand/IDENTITY.md`)](brand/IDENTITY.md):** Monochrome marks, Latin motto, and visual guidelines.
- **[Static Docs Wiki (`site/`)](../site/docs.html):** Complete, searchable user manual served via `.github/workflows/pages.yml`.

## 5. Documentation Scope (Repository vs. Website Wiki)

Use the repository for rules, interfaces, schemas and reproducible fixtures. Use the [website manual](../site/docs.html) for guided tasks, expected results and recovery steps. Start with the chat handoff or “Verify your first answer” to exercise a complete workflow.

| If you change | Check the source | Update the manual |
|---|---|---|
| Commands or retrieval | [CLI](cli.md), [knowledge](knowledge.md), command help and tests | Quickstart, worked examples, troubleshooting and CLI reference |
| Skills | [Skill index](../SKILLS_INDEX.md) and the relevant SKILL.md | Active prompt and success check, or catalog use case and source link |
| MCP and tools | [Tool definitions](../tools/wayslate/mcp_server.py), CLI adapters and Python modules | Arguments, side effects, expected result and entry point |
| Workspace and storage | [Core](../core/README.md), [contracts](../contracts/README.md) and [examples](../examples/README.md) | Connector availability, example manifest and validation steps |

Keep [the site corpus](../site/js/docs-data.js) in sync with the source. Preserve existing page IDs and heading slugs for bookmarks. Give each searchable reference row a unique `data-entry` within its page. Skill sections use the same key on their heading as `data-slug`.

Run `python3 -m unittest tests.test_site_guides` with Node and Bash available. The tests compare inventories and MCP arguments, validate example manifests and run the tutorial against a temporary home. Open the site locally to verify Ctrl+K, keyboard navigation and direct section links.

## 0.17.0 team safeguards

Wayslate owns generic development. See the [rollout policy](rollout.md) for
one-way work imports, [private methods](../modules/private-state/README.md)
for project precedence and [product protection](../modules/product-guard/README.md)
for trusted adapter setup. The [CLI guide](cli.md) covers local checks.
