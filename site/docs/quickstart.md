# CLI quickstart

> Choose a size (Lite or Full) and a way to run it (installed or portable). One command sets up a project or adopts a chat folder.

HTML page: `quickstart.html`

**Is this page for you?**

This page uses a terminal. If you would rather stay in a chat, use [Get started in a chat](start-with-ai.md). You can add these tools to the same folder later.

## Choose a size and a way to run it

Two choices that do not depend on each other, on one file format. Starting small costs nothing later.

- **Size: Lite or Full.** It follows the project and the model. Lite is four short files for one person and for small windows (models of about 1B to 4B). Full is for several projects, teams and larger windows. Declare your model's window in `[model] context_tokens` and `wayslate doctor` says whether the first read fits.
- **How to run it: installed or portable.** Installed means the `wayslate` command. Portable needs no installation, no network and no local AI: run the single file `python3 wayslate.pyz ...`, or paste a prompt into any chat (no commands, only the rules and the files).

|  | Installed | Portable (nothing to install) |
| --- | --- | --- |
| **Lite** | `wayslate start DIR --profile lite` | `python3 wayslate.pyz start DIR --profile lite`, or the Lite Web prompt in a chat |
| **Full** | `wayslate start DIR` | `python3 wayslate.pyz start DIR`, or the three-file prompt in a chat |

[Hooks for your AI client](client-hooks.md) can point at `wayslate.pyz` too. Preview them with `wayslate hooks install --client claude --portable PATH --dry-run`. `wayslate doctor` tells portable, installed and connected apart. A chat prompt cannot run commands, so hooks, guards and receipts need the archive or the installed command. The older names below are starting points on these two choices: Portable is the chat prompt, Lite and Full are sizes.

|  | Wayslate Portable | Wayslate Lite | Wayslate Full |
| --- | --- | --- | --- |
| **Best for** | Web chats, with nothing to install | Small personal projects and local models of 1B to 4B | Several projects, teams, MCP, storage connectors and rollouts |
| **Start with** | [Paste one prompt](start-with-ai.md) | `wayslate start DIR --profile lite` | `wayslate start DIR` |
| **What the AI reads first** | Three files, at most 32,000 bytes, or the Lite Web prompt, at most 10,000 | An `AI_BOOTSTRAP.md` of at most 1,000 bytes | `AI_BOOTSTRAP.md`, `RULES.md` and the active context |
| **Files** | Five items in your storage | Four files | The workspace and client adapters. Team files on request |
| **Skills that start on their own** | 12 | 6 | 12 |
| **Evidence per question** | Needs Lite or Full | 2,048 bytes by default | 4,096 bytes by default |
| **To grow** | Run `wayslate start` on the folder | Run it again with `--profile full` | You are there |

The nine core rules and your approval step are the same in all of them. The rest of this page covers Lite and Full.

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

The wizard asks for your name, your language (`auto` replies in the language you write), the project name and solo or team mode. It adds a question about the goal for a new workspace, and two about layout for a code project. Press Enter to accept each default. Then it does five things:

1. Creates your personal home, `~/.wayslate`, with the universal `rules/core.md`, your own `rules/user.md`, 36 active skills, and a 100-skill optional catalog.
1. Links the active skills into the AI clients it finds on your computer. It never creates folders for a client you do not have. Change this in [providers.toml](configuration.md).
1. Writes the workspace: `AI_BOOTSTRAP.md`, `RULES.md`, `context.md`, `CONTEXT.toml`, `README.md` and short adapters (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`). Existing files are kept. Add `--full` or `--mode team` for `deployment.json` and starter templates.
1. Builds the local search index and runs `wayslate check`.
1. Shows a preview of the rules it can copy into each AI client, and asks. The default is yes. [What it copies and how to undo it](learning.md). Skip it with `--no-sync-rules`, or leave client folders alone entirely with `--no-sync`.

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

The start file is written for models that skip instructions or fill gaps:

- **The reading order comes first:** `FIRST read RULES.md, then CONTEXT.md.` Small models often stop at the first file they open.
- **No guesses:** `Never invent missing values.`
- **Repeated work gets noted:** the assistant writes `Seen once:` only for procedures with several steps that will come back, not for a finished one-off task.

For more help, copy the starter [`templates/cards.toml`](https://github.com/RavenEibu/wayslate/blob/main/templates/cards.toml) to `rules/cards.toml` in the workspace. Its four short rules cover secrets, invented values, `CONTEXT.md` edits and `Seen once:`. They appear when a request names their topic, if you [connect your AI client](client-hooks.md). To know whether the workspace fits your model, [declare its window](configuration.md#4-model-controls-and-commit_format) and run `wayslate doctor`.

Run `wayslate start ~/my-notes --profile full` on the same folder when you need more. It keeps your rules and notes. See the [Lite example](examples.md).

## Code projects keep a clean history

For a code repository, the wizard puts context in a sibling folder named `<project>-context`. Your code repository gets no new files. `check`, `doctor`, `route`, `ask`, and `rules` then find that folder on their own from the code repository, its subfolders, and its linked worktrees.

- `--link-code-pointer` adds a local `AGENTS.md` that points to the context folder. Git ignores it.
- `--layout inline` keeps everything in one folder. `--context-repo PATH` chooses another location.

## Non-interactive setup

```text
wayslate start ~/my-project --yes --owner "Sam" --name "My Project" --language auto --mode solo
```

`--yes` accepts every default, including the copy of your rules into installed clients. Add `--no-sync-rules` or `--no-sync` if a script should not touch them.

## Starter commands for day-to-day work

Most days you only talk to your assistant. These commands cover the rest (see all [37 CLI commands](cli-reference.md)):

| Command | What it does |
| --- | --- |
| `wayslate help` | Explain common tasks in plain words. Add a topic, such as `wayslate help rag`, or a command. |
| `wayslate start [DIR]` | Set up a project or adopt an existing folder. |
| `wayslate ask "question"` | Find the passages that answer a question, with citations you can check. It reads your latest edits first. |
| `wayslate rules list` | Show the project, personal and core rules in force, and which skills start on their own. |
| `wayslate rules add "RULE" --global` | Save a rule for every project after you confirm it. Use `--workspace DIR` for one project. |
| `wayslate learn SLUG -m "NOTE"` | Keep a lesson for later review. It does not change any rule. |
| `wayslate check [DIR]` | Check that the workspace is healthy. It changes nothing. |
