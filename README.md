<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/RavenEibu/wayslate/main/docs/brand/wayslate-wordmark-white-transparent.png">
    <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/RavenEibu/wayslate/main/docs/brand/wayslate-wordmark-black-transparent.png">
    <img alt="WAYSLATE: Tua scientia · Tuae leges · Quavis mente" src="https://raw.githubusercontent.com/RavenEibu/wayslate/main/docs/brand/wayslate-wordmark-light.png" width="520">
  </picture>
</p>

# Wayslate

**Your knowledge, rules, and learning system for any AI, any storage, and anyone.**
*Tua scientia · Tuae leges · Quavis mente.*

Wayslate keeps what an AI needs to work with you (context, standing rules, decisions, and reusable skills) in **storage you own**: Git, a local folder, Google Drive, Dropbox, Notion, Nextcloud, or S3. Switch models, providers, or machines anytime; your context stays with you.

<p align="center">
  <img alt="26-second Wayslate handoff from Claude Code to Codex CLI with zero shared chat history" src="https://raw.githubusercontent.com/RavenEibu/wayslate/main/docs/demo-wayslate-handoff.gif" width="840">
</p>

<p align="center">
  <sub>
    <a href="https://raveneibu.github.io/wayslate/#demos"><strong>Explore five fictional workspaces</strong></a> to see how preferences, decisions, skills, and handoffs carry over between assistants.
  </sub>
</p>

## New to AI or Wayslate? What to expect

Wayslate is **not** an instant magic assistant that already knows your habits on Day 1. On Day 1 it gives any AI a clean structure, safety guardrails, and a place to remember where you left off. As you correct the assistant and repeat tasks, every confirmed preference or routine compounds into rules and skills so you explain less and more runs smoothly on its own.

- **Day 1 -> Week 1 -> Month 1:** Day 1 starts with universal guardrails (plus an optional 3-question quick profile); by Week 1 new chats resume without copying old threads; by Month 1 repeated tasks run as approved step-by-step checklists.
- **Four simple building blocks:**
  - **`CONTEXT`** (*"Where we left off"*): current goal, decisions, blockers, and next step. Updated automatically after material progress; untouched on quick Q&A.
  - **`RULES`** (*"How I always want you to work"*): permanent boundaries and preferences checked in every chat (e.g., *"give me a hint first"*, *"use metric units"*, *"never edit the original file without asking"*).
  - **`SKILLS`** (*"How to do a recurring job step by step"*): saved recipes or checklists pulled out only when that specific job comes up (e.g., *"monthly budget check"*, *"review a draft"*).
  - **`PROPOSALS`** (*"Waiting room for your OK"*): suggested live-file edits or team rule changes waiting for your confirmation.
- **Automatic vs. always-ask:** Wayslate works proactively *inside your chats* (it is not a background daemon). It reads context, matches your language, updates `CONTEXT` after real progress, and drafts one-tap proposals (*save / tweak / skip*, bundled at session close) when it spots corrections or repeated routines. It **never** edits standing `RULES`, creates/changes `SKILLS`, or mutates important live files without your explicit yes.
- **How to talk to it (no commands needed):** say *"Save this as a rule: always..."*, *"We do this every month, draft a reusable skill for SKILLS"*, *"Fix this and propose a rule so it does not repeat"*, or *"What rules and skills are active right now?"*. See the full beginner guide at [New to AI? Start here](https://raveneibu.github.io/wayslate/docs/new-to-wayslate.html).

## Quick Start

Start with zero setup in any AI chat (portable 5-file convention), or install the CLI when you want local offline indexing, deterministic checks, and team guards (adding `CONTEXT.toml`, `$WAYSLATE_HOME`, and reviewable patches on top of the same core rules).

### Option A: Start in 30 seconds (any web chat, no terminal)

Paste this **general-purpose prompt** (in **any language**) into **any AI client** connected to Google Drive, Dropbox, Notion, or a local folder. Add your topic and storage, or let the AI ask you:

```text
Read these Wayslate files and set up my workspace (ask me for the topic and where I want to store it if I did not specify them):
https://raw.githubusercontent.com/RavenEibu/wayslate/v0.18.0/START_WITH_AI.md
https://raw.githubusercontent.com/RavenEibu/wayslate/v0.18.0/core/CORE_RULES.md
https://raw.githubusercontent.com/RavenEibu/wayslate/v0.18.0/core/PROACTIVE_LOOP.md
https://raw.githubusercontent.com/RavenEibu/wayslate/v0.18.0/core/STORAGE_CONNECTORS.md
https://raw.githubusercontent.com/RavenEibu/wayslate/v0.18.0/SKILLS_INDEX.md
```

> Why 5 `raw.githubusercontent.com` URLs? Web chats (Gemini, ChatGPT, Claude) often cannot read `github.com` HTML pages and block recursive secondary links for security; pasting the 5 raw URLs directly lets any cloud AI read the core protocol and the directory of all 35 active skills on Turn 1.

The AI detects your language automatically and creates domain-tailored `AI_BOOTSTRAP`, `RULES`, `CONTEXT`, `SKILLS` (with a starter skill), and `PROPOSALS` (with a staging queue). Tomorrow, in the same AI or a different one, point it to `AI_BOOTSTRAP`.

### Option B: Run the full engine anywhere (CLI, MCP server, or single-file zipapp)

```sh
# 1. Local CLI (Python 3.11+, zero runtime dependencies)
pipx install wayslate          # or: uv tool install wayslate
wayslate start ~/my-project

# 2. Any MCP client (Claude, Codex, Gemini CLI, Antigravity, Cursor, Windsurf, VS Code, OpenCode, Zed, Open WebUI)
wayslate mcp                   # stdio (default)
wayslate mcp --http 127.0.0.1:8765 --token-env WAYSLATE_MCP_TOKEN  # Streamable HTTP

# 3. Single-file portable zipapp (no install; works in Python sandboxes, Colab, air-gapped hosts)
python3 tools/build_zipapp.py --output dist/wayslate.pyz
python3 dist/wayslate.pyz start ~/my-project
```

*(Developing on Wayslate itself? Run `pip install -e .` or `./tools/bin/wayslate --help` inside a local checkout.)*

Everyday commands are eight (`start`, `ask`, `learn`, `apply`, `check`, `skills`, `goal`, `mcp`) out of 35 total CLI commands. For MCP integration, diagnostics, and bounded reading on 27B/local models, use `wayslate mcp`, `wayslate doctor --home`, and `wayslate slice`.

## How Wayslate Works

- **BYO-AI, BYO-Storage.** Git is the reference backend; pluggable storage connectors ([`core/STORAGE_CONNECTORS.md`](core/STORAGE_CONNECTORS.md)) extend the same core to cloud drives, wikis, and local folders. The repository includes hardened Python reference drivers for local folders and WebDAV; other services connect through your own client or MCP server. Any AI reads the same contract through thin adapters (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`).
- **Deterministic first.** Routing (`CONTEXT.toml`), freshness, privacy projection, slicing, and replay invariants are code and schemas, not prompts.
- **Proactive continuity & human-governed learning.** On every material turn the AI updates `CONTEXT` and proposes lessons or reusable skills ([`core/PROACTIVE_LOOP.md`](core/PROACTIVE_LOOP.md)). In solo mode your plain "yes" saves them; in team mode changes go through review and explicit promotion.
- **Any domain, any language.** Software, operations, finance, CAD architecture, creative or personal projects. Framework rules stay in English for portability; responses default to `auto` (the language you write in).

## Examples

All examples under [`examples/`](examples/README.md) are synthetic and runnable:

| Example | Storage | Highlights |
|---|---|---|
| [`examples/personal-gdrive/`](examples/personal-gdrive/README.md) | Google Drive (non-Git) | Zero-CLI 5-file workspace, `Tasks/` folder, validated `storage-connector.json` |
| [`examples/individual/`](examples/individual/README.md) | Git | Solo workspace with personal context and decisions |
| [`examples/team/`](examples/team/README.md) | Git (multi-user) | Per-user branches (`user/<login>`), `tasks/<id>/current.md` + `candidates/`, human merge gates |
| [`examples/creative/`](examples/creative/README.md) | Git | Canon and evolving creative direction |
| [`examples/architecture/`](examples/architecture/README.md) | Git | CAD/architecture workflow with domain skills |

## Teams & Safeguards

Wayslate is the primary generic framework. [Private methods](modules/private-state/README.md) customize how each person works within project rules. [Product guards](modules/product-guard/README.md) use a trusted broker and single-use approvals (`wayslate gate`). Work deployments may import reviewed releases internally; no work content, metadata, or lessons flow back to Wayslate.

## Documentation

Start at the **[Documentation Hub (`docs/README.md`)](docs/README.md)** or jump straight to a guide by experience level:

- **New to AI / Getting started:** [Beginner guide (site)](https://raveneibu.github.io/wayslate/docs/new-to-wayslate.html) · [`START_WITH_AI.md`](START_WITH_AI.md) · [`SKILLS_INDEX.md`](SKILLS_INDEX.md) · [`docs/cli.md`](docs/cli.md) (all 35 CLI commands including `wayslate mcp`, `rules`, `gate`, `where`, `fleet`, and `team-status`)
- **Core architecture:** [`core/CORE_RULES.md`](core/CORE_RULES.md) · [`core/PROACTIVE_LOOP.md`](core/PROACTIVE_LOOP.md) · [`core/STORAGE_CONNECTORS.md`](core/STORAGE_CONNECTORS.md) · [`core/EXECUTION_TOPOLOGY.md`](core/EXECUTION_TOPOLOGY.md)
- **Retrieval & language:** [`docs/knowledge.md`](docs/knowledge.md) (SQLite FTS5 / BM25 cited packs) · [`docs/i18n.md`](docs/i18n.md)
- **Teams & modules:** [`modules/team/README.md`](modules/team/README.md) · [`docs/features-matrix.md`](docs/features-matrix.md)
- **Static docs site:** [`site/`](site/index.html) (GitHub Pages landing and searchable docs)

## Support & Enterprise

- **Support independent development:** [Ko-fi (USD / International)](https://ko-fi.com/raveneibu) · [Cafecito (ARS / Argentina)](https://cafecito.app/raveneibu)
- **Enterprise & team use:** For commercial licensing, team deployments, custom storage connectors, or curated domain skill packs, contact [arcemartinez.agustin@gmail.com](mailto:arcemartinez.agustin@gmail.com?subject=Wayslate%20Enterprise%20Inquiry).

## Status & License

**Release `0.18.0` (Apache-2.0):** stdlib-only CLI (8 everyday commands + `wayslate gov` group + `upgrade`, `rollout`, `rules`, `gate`, `where`, `fleet`, `team-status`; 35 total), inline `wayslate learn -m` and `wayslate review list --inbox`, action-time rules card + fast solo learning loop, pre-rendered one-page-per-section docs site (`site/docs/*.html` + `.md` + `llms.txt` + 27B-budgeted `llms-full.txt` + `sitemap.xml`) with Level-0 beginner onboarding, automatic companion `<project>-context` layout for code repositories, workstation user-path privacy warnings, passive update detection, hardened MCP `2025-03-26` server with multi-client `--install`, single-file `wayslate.pyz` zipapp, Python reference drivers for `local_fs` + `webdav` storage, CJK + optional hybrid embeddings, 35 active skills + 99-skill MIT catalog, `CONTEXT.toml` `[aliases]` normalization, zero-CLI cloud start, and 3-OS CI (`ubuntu`, `macos`, `windows`).

- **Wayslate core & code:** [Apache License 2.0](LICENSE) (`SPDX: Apache-2.0`), Copyright 2026 Agustín Arce Martínez.
- **License scope & trademarks:** [`NOTICE.md`](NOTICE.md) (brand marks and motto are reserved under Apache-2.0 Section 6).
- **Third-party MIT catalog & adapted skills:** [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) (consolidated attributions, pinned commits, and verbatim MIT license texts).
