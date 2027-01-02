# Wayslate Documentation

Wayslate keeps your notes, rules and skills in files you own, so any AI can pick up where the last one left off. In technical terms, it is a local-first, federated context and learning environment: clients and teammates share context and approved rules, and private notes stay in your own space. Learning means text you approve. No model is trained.

Choose the path that matches how you use it. Every level builds on the same files and rules, so nothing you do at one level is lost at the next.

**The idea in four lines:** `CONTEXT` is where we left off. `RULES` is how I always want you to work. `SKILLS` is how to repeat a task step by step. `PROPOSALS` holds drafts waiting for your yes or no. Day 1 gives structure and safety. The corrections you approve make it yours over time.

## 1. Getting Started

### Choose a profile

Two choices on one file format: a size, and a way to run it, without commands or with commands.

| Size | Without commands (in a chat) | With commands: portable (`wayslate.pyz`) | With commands: installed (`wayslate`) |
|---|---|---|---|
| **Lite**<br>Small personal projects and small local models (tested from 4B up, not recommended at 1B). Four files, six automatic skills, 2,048 bytes of evidence per question | The [Lite Web prompt](../START_WITH_AI.md#lite-web-prompt), one text of at most 2,500 bytes | `python3 wayslate.pyz start DIR --profile lite` | `wayslate start DIR --profile lite`. See [Lite profile](cli.md#lite-profile) and [`examples/personal-lite/`](../examples/personal-lite/CONTEXT.md) |
| **Full**<br>Several projects, teams, MCP, storage connectors and rollouts. Twelve automatic skills | The [Full Web prompt](../START_WITH_AI.md#full-web-prompt-recommended), which opens three files, at most 32,000 bytes | `python3 wayslate.pyz start DIR` | `wayslate start DIR`. See [Start in one command](cli.md#start-in-one-command-wayslate-start) |

`wayslate start DIR` adopts a folder that began in a chat, and `--profile full` upgrades a Lite one. To start from how you use AI (one chat, a cloud agent, a local model, a private document, several chats, a team), read [Choose your setup](../site/docs/choose-your-setup.md).

### By experience level

| Experience level & goal | Read first |
|---|---|
| **Level 0 (New to AI):** what to expect on Day 1 and later, rules vs. skills, what always waits for your yes, and everyday phrases | [New to AI? Start here (`site/docs/new-to-wayslate.md`)](../site/docs/new-to-wayslate.md) |
| **Level 1 (Everyday chat, no terminal):** start in Google Drive, Notion, Dropbox, or a local folder | [`START_WITH_AI.md`](../START_WITH_AI.md) and [`examples/personal-gdrive/`](../examples/personal-gdrive/README.md) |
| **Level 2 (CLI and MCP):** install the CLI (`pipx` / `uv` / `pip`), use the single-file `wayslate.pyz`, or connect an MCP client. A chat workspace moves over as it is | [`docs/cli.md`](cli.md) and [Upgrade a chat workspace](cli.md#upgrade-a-chat-workspace) |
| **Level 3 (teams and operators):** per-user branches, review gates, many repositories | [`modules/team/README.md`](../modules/team/README.md) and [`docs/rollout.md`](rollout.md) |
| Browse synthetic reference workspaces (personal, team, creative, CAD) | [`examples/README.md`](../examples/README.md) |

### Find a task

| I want to... | Go to |
|---|---|
| Save a rule and have it reach every client | [Capture and apply changes](cli.md#capture-and-apply-changes) and [How your rules reach every AI](every-ai.md) |
| Use Wayslate with a coding agent in the cloud | [On a cloud machine or a fresh clone](cli.md#on-a-cloud-machine-or-a-fresh-clone) |
| Keep AI notes out of my code repository | [Companion workspaces](cli.md#companion-workspaces-for-code-repositories) |
| Share one context between several projects | [What you can set up](cli.md#what-you-can-set-up) |
| Let my AI assistant set up a project | [Let an assistant set it up](cli.md#let-an-assistant-set-it-up) |
| Check a release, document or budget without changing it | [`audit` skill](../modules/skills-learning/skills/audit/SKILL.md) |
| Connect every AI client on my computer in one step | [`wayslate connect`](cli.md#connect-your-ai-clients-wayslate-connect) |
| Turn several lessons into one proposal | [`wayslate reflect`](cli.md#from-lessons-to-a-proposal-wayslate-reflect) |
| Get help in plain words from the terminal | [`wayslate help`](cli.md#get-help-in-plain-words-wayslate-help) |
| Remind my AI client of the rules, or guard its tools | [Connect your AI client](../site/docs/client-hooks.md) |
| Have every session read my rules without asking | [Reloading rules](cli.md#reloading-rules-after-compaction) |
| Pick up work that a crash or a quota cut off | [Work journal](cli.md#work-journal), or the [`[LOG]` line](../START_WITH_AI.md#log-line) in a chat |
| Approve rule changes before they merge | [Rule changes in a pull request](cli.md#rule-changes-in-a-pull-request) |
| Know what stops my AI, and what stops a teammate | [What stops whom](../core/AUTHORITY.md#what-stops-whom-with-one-account-per-person) |
| Turn an automatic skill off | [Choose what runs on its own](cli.md#choose-what-runs-on-its-own) |
| Know whether my local model is enough | [Local and small models](../site/docs/local-models.md) |
| Ask a cloud AI about a private document | [Private documents and a cloud AI](../site/docs/private-documents.md) |
| Run several AI chats on one project | [Several AI chats at once](../site/docs/parallel-chats.md) |
| Understand a rollout status | [What each status means](rollout.md#what-each-status-means) |
| Search my files offline and cite the source | [`docs/knowledge.md`](knowledge.md) |
| Search my Obsidian vault and keep its graph clean | [Search an Obsidian vault](../site/docs/storage-local.md#search-an-obsidian-vault) |
| Reach my files from another device or a remote agent | [Remote MCP over Tailscale, ZeroTier or a LAN](../site/docs/mcp-integration.md#reach-your-files-from-other-devices) |
| Compare this with an automatic memory server | [How Wayslate compares](../README.md#how-wayslate-compares-to-agent-memory-servers-and-obsidian-mcp) |
| See which old parts left, and what replaces them | [What left in `0.27.0`](ARCHITECTURE.md#what-left-in-0270) |
| Set my name or language | [`docs/i18n.md`](i18n.md) |

## 2. Core Model & Architecture

| Topic | Document |
|---|---|
| How the parts fit: entry points, state, trust boundaries and what ships | [`docs/ARCHITECTURE.md`](ARCHITECTURE.md) |
| Universal standing baseline rules (`rules/core.md`) | [`core/CORE_RULES.md`](../core/CORE_RULES.md) |
| Per-turn continuity loop, auto-learning, auto-skills, and multi-user surfaces | [`core/PROACTIVE_LOOP.md`](../core/PROACTIVE_LOOP.md) |
| Pluggable storage backends (`wayslate-storage-connector/v1`) and MCP bindings | [`core/STORAGE_CONNECTORS.md`](../core/STORAGE_CONNECTORS.md) |
| Execution modes (`CHAT_ONLY` to `HYBRID`), privacy presets, and sizes for local models | [`core/EXECUTION_TOPOLOGY.md`](../core/EXECUTION_TOPOLOGY.md) |
| Progressive context routing (`CONTEXT.toml`) | [`core/DISCOVERY_ROUTING.md`](../core/DISCOVERY_ROUTING.md) |
| Adaptive context compiler & rule cards (Python library for tool builders) | [`core/CONTEXT_COMPILER.md`](../core/CONTEXT_COMPILER.md) |
| Evidence, freshness, source coherence, privacy projection, safe writes | [`core/README.md`](../core/README.md) |

## 3. Retrieval, Languages & Teams

| Topic | Document |
|---|---|
| Local search that updates itself, with cited context packs, links between notes and optional embeddings (`wayslate ask`, `wayslate index`) | [`docs/knowledge.md`](knowledge.md) |
| English canonical rules, per-user language detection and names in any script (`wayslate lang`, `WAYSLATE_HUMAN`) | [`docs/i18n.md`](i18n.md) |
| Cooperative per-user Git branches, hooks, receipts, and human merge gates | [`modules/team/README.md`](../modules/team/README.md) |
| Release rollout updater for registered consumer repositories (`wayslate rollout`) | [`docs/rollout.md`](rollout.md) |
| JSON schemas | [`contracts/README.md`](../contracts/README.md) |

## 4. Reference & Traceability

- **[CLI Reference (`docs/cli.md`)](cli.md):** All 42 commands including `wayslate connect`, `wayslate reflect`, `wayslate hooks`, `wayslate mcp`, `wayslate rules`, `wayslate gate`, `wayslate pr-check`, `wayslate journal`, `wayslate quota`, `wayslate doctor --home`, `wayslate selfcheck`, and `wayslate slice`.
- **[Site Navigation Plan (`docs/site-navigation-plan.md`)](site-navigation-plan.md):** Human accessibility and AI crawlability architecture for `site/`.
- **[Feature Coverage Matrix (`docs/features-matrix.md`)](features-matrix.md):** Traceability from `F-001` to `F-038`, program issues `#12` to `#46`, adoption surfaces, and the `0.20.0`, `0.21.0`, `0.22.0`, `0.23.0`, `0.24.0`, `0.25.0`, `0.26.0`, `0.27.0`, `0.28.0`, and `0.29.0` additions and the `0.23.1` fixes to code and tests.
- **[Releases (`docs/releasing.md`)](releasing.md):** How a version number is chosen, and the checklist to publish one.
- **[Learnings (`docs/learnings.md`)](learnings.md):** Generic engineering and orchestration lessons, each with its reason.
- **[History (`docs/history/README.md`)](history/README.md):** Pre-extraction milestones, applied plans, and the [open points after 0.25.0](history/open-points-0.25.0.md).
- **[Brand Identity (`docs/brand/IDENTITY.md`)](brand/IDENTITY.md):** Monochrome marks, Latin motto, and visual guidelines.
- **[Static Docs Wiki (`site/`)](../site/docs.html):** Complete, searchable user manual served via `.github/workflows/pages.yml`.

## 5. Documentation Scope (Repository vs. Website Wiki)

Use the repository for rules, interfaces, schemas and reproducible fixtures. Use the [website manual](../site/docs.html) for guided tasks, expected results and recovery steps. Start with the chat handoff or “Verify your first answer” to exercise a complete workflow.

| If you change | Check the source | Update the manual |
|---|---|---|
| Commands or retrieval | [CLI](cli.md), [knowledge](knowledge.md), command help and tests | Quickstart, worked examples, troubleshooting and CLI reference |
| Skills | [Skill index](../SKILLS_INDEX.md), [optional catalog](../modules/skills-learning/catalog/README.md) and the relevant SKILL.md | Active prompt and success check, or catalog use case and source link |
| MCP and tools | [Tool definitions](../tools/wayslate/mcp_tools.py), CLI adapters and Python modules | Arguments, side effects, expected result and entry point |
| Workspace and storage | [Core](../core/README.md), [contracts](../contracts/README.md) and [examples](../examples/README.md) | Connector availability, example manifest and validation steps |

Edit the pages in `site/src/pages/` and the groups, leads and page facts in `site/src/nav.json`, then run `python3 tools/site/build.py`. It writes [the site corpus](../site/js/docs-data.js) and every other generated file. Preserve existing page IDs and heading slugs for bookmarks: `tests/fixtures/site_bookmarks.json` lists them, and a test fails when one disappears. Give each searchable reference row a unique `data-entry` within its page. Skill sections use the same key on their heading as `data-slug`. Every table needs a `<caption>`, and every page says who it is for and what the reader gets.

Run `python3 -m unittest tests.test_site_guides` with Node and Bash available. The tests compare inventories and MCP arguments, validate example manifests and run the tutorial against a temporary home. `python3 -m unittest tests.test_site_accessibility` checks landmarks, headings, names, tables and the contrast of both themes. Before a release, run `python3 tools/dev/release_audit.py --strict-dist --require-jsonschema` from a checkout to check version parity, packaging, examples, schemas, the generated site and the size limits of the first text a model reads.

The site links to raw files under the release tag. `.github/workflows/pages.yml` therefore publishes only when the tag `v<version>` from `pyproject.toml` exists on origin. Until then a push to `main` skips the deployment with a warning, and pushing the tag publishes the site from `main`. Open the site locally to verify Ctrl+K, keyboard navigation and direct section links.

## Team safeguards

Wayslate owns generic development. See the [rollout policy](rollout.md) for
one-way work imports, [private methods](../modules/private-state/README.md)
for project precedence and [product protection](../modules/product-guard/README.md)
for trusted adapter setup. The [CLI guide](cli.md) covers local checks.
