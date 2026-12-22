# CLI quickstart

> One command sets up your personal home, universal core rules, personal rules file, skills, and project adapters.

HTML page: `quickstart.html`

## Prerequisites

- **Python 3.11+:** The CLI, governance tools, and retrieval index use only the Python standard library.
- **Git:** Optional for local-only or Google Drive workflows; required for applying patches and PR-reviewed team mode.

## 1. Install the CLI

Install directly from PyPI with zero runtime dependencies (no cloning required):

```text
pipx install wayslate
```

```text
uv tool install wayslate
```

```text
pip install -e .
./tools/bin/wayslate --help
```

## 2. Run the guided wizard

For a trial without provider changes, use the [isolated exercise](first-answer.md). For your own project, choose the target folder first. By default the wizard connects skills to providers and registers the context folder in the local index. Solo mode (the default) registers it as `private` to your computer login, so `--shared` exports leave it out. `--mode team` registers it as `shared`, which makes its Markdown eligible for shared packs. Review the contents before exporting one.

```text
wayslate start ~/my-project
```

The wizard asks up to five questions: your name, your preferred language (`auto` replies in the language you write), your project name, solo or team mode, and (when a new code workspace is detected) whether to keep context in a separate `<project>-context` folder or inline. In one pass it performs four steps:

1. Creates `~/.wayslate` with universal `rules/core.md`, your personal `rules/user.md`, 36 active skills, and a 100-skill optional catalog.
1. Symlinks active skills into your configured AI clients (customizable in `config/providers.toml`).
1. Writes `AI_BOOTSTRAP.md`, provider adapters (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`), `CONTEXT.toml`, `context.md`, and `deployment.json` into the target context workspace (a separate sibling `<project>-context` folder for code repositories, or inline for personal/non-code folders).
1. Builds the local SQLite FTS5 knowledge index and verifies the layout with `wayslate check`.

Open the printed project entry point. Use `--layout inline` to keep the files together or `--context-repo PATH` for a separate folder outside the source tree. Add `--no-sync` to defer provider changes or `--minimal` to omit templates and deployment metadata.

## Non-interactive setup

```text
wayslate start ~/my-project --yes --owner "Sam" --name "My Project" --language auto --mode solo
```

## Starter commands for day-to-day work

Open your preferred AI client or local model in your project folder after setup. These four commands cover the core daily loop (part of the 8 everyday commands out of [35 total CLI commands](cli-reference.md)):

| Command | What it does |
| --- | --- |
| `wayslate start [DIR]` | Initialize your personal home and attach Wayslate to a project or folder. |
| `wayslate ask "question"` | Build a cited, freshness-checked context pack from your storage. |
| `wayslate learn slug < note.md` | Save a verified lesson into `learning/inbox/` without auto-applying it. |
| `wayslate check [DIR]` | Run read-only manifest, routing, lint, and semantic doctor checks. |
