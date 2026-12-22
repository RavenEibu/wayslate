# CLI quickstart

> One command sets up a project, or adopts a folder you started in a chat.

HTML page: `quickstart.html`

**Is this page for you?**

This page uses a terminal. If you would rather stay in a chat, use [Get started in a chat](start-with-ai.md). You can add these tools to the same folder later.

## Prerequisites

- **Python 3.11+:** The CLI, governance tools, and retrieval index use only the Python standard library.
- **Git:** Optional for local-only or Google Drive workflows; required for applying patches and PR-reviewed team mode.

## 1. Install the CLI

Install from PyPI. There are no other packages to install. If you cannot install software, download [wayslate.pyz](https://github.com/RavenEibu/wayslate/releases/latest/download/wayslate.pyz) and run the same commands as `python3 wayslate.pyz start ~/my-project`.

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

Point it at your project folder. To try it without touching your AI clients, use the [isolated exercise](first-answer.md) or add `--no-sync`.

```text
wayslate start ~/my-project
```

The wizard asks for your name, your language (`auto` replies in the language you write), the project name and solo or team mode. It adds a question about the goal for a new workspace, and two about layout for a code project. Press Enter to accept each default. Then it does four things:

1. Creates your personal home, `~/.wayslate`, with the universal `rules/core.md`, your own `rules/user.md`, 36 active skills, and a 100-skill optional catalog.
1. Links the active skills into the AI clients it finds on your computer. It never creates folders for a client you do not have. Change this in [providers.toml](configuration.md).
1. Writes the workspace: `AI_BOOTSTRAP.md`, `RULES.md`, `context.md`, `CONTEXT.toml`, `README.md` and short adapters (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`). Existing files are kept. Add `--full` or `--mode team` for `deployment.json` and starter templates.
1. Builds the local search index and runs `wayslate check`.

You are done when you see `WAYSLATE_CHECK=PASS` and a project entry point ending in `AI_BOOTSTRAP.md`. Open that folder in the AI client you prefer and ask, “Where did we leave off?”

Solo projects are **private** to your computer login, so `--shared` exports leave them out. `--mode team` registers the project as **shared**. Review its contents before you export anything.

## Already have a chat workspace?

Run `wayslate start` on the same folder. It adopts your files:

- `CONTEXT.md`, `RULES.md`, `SKILLS.md` and `PROPOSALS.md` stay as they are. `CONTEXT.md` remains the only state file, with no duplicate `context.md`.
- It adds the routing file, the adapters and, if needed, a short note at the end of `AI_BOOTSTRAP.md`.
- The tools read Markdown files on disk. Export Google Docs or Notion pages to Markdown first.

To see it on sample data, [adopt a copy of the example budget](examples.md).

## Lite: the smallest workspace

For personal notes, small or local models and short tasks, `wayslate start ~/my-notes --profile lite` creates four files: `AI_BOOTSTRAP.md` (under 1,000 bytes), `RULES.md`, `CONTEXT.md` and `CONTEXT.toml`. All nine core rules stay. Six skills start on their own instead of twelve, and `wayslate ask` returns 2048 bytes of evidence unless you pass `--budget`.

Run `wayslate start ~/my-notes --profile full` on the same folder when you need more. It keeps your rules and notes. See the [Lite example](examples.md).

## Code projects keep a clean history

For a code repository, the wizard puts context in a sibling folder named `<project>-context`. Your code repository gets no new files. `check`, `doctor`, `route`, `ask`, and `rules` then find that folder on their own from the code repository, its subfolders, and its linked worktrees.

- `--link-code-pointer` adds a local `AGENTS.md` that points to the context folder. Git ignores it.
- `--layout inline` keeps everything in one folder. `--context-repo PATH` chooses another location.

## Non-interactive setup

```text
wayslate start ~/my-project --yes --owner "Sam" --name "My Project" --language auto --mode solo
```

## Starter commands for day-to-day work

Most days you only talk to your assistant. These commands cover the rest (see all [35 CLI commands](cli-reference.md)):

| Command | What it does |
| --- | --- |
| `wayslate start [DIR]` | Set up a project or adopt an existing folder. |
| `wayslate ask "question"` | Find the passages that answer a question, with citations you can check. |
| `wayslate rules list` | Show the project, personal and core rules in force. |
| `wayslate rules add "RULE" --global` | Save a rule for every project after you confirm it. Use `--workspace DIR` for one project. |
| `wayslate learn SLUG -m "NOTE"` | Keep a lesson for later review. It does not change any rule. |
| `wayslate check [DIR]` | Check that the workspace is healthy. It changes nothing. |
