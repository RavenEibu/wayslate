# CLI quickstart

> Choose a size (Lite or Full) and a way to run it (without commands, or with them: portable or installed). One command sets up a project or adopts a chat folder.

- **For:** People comfortable with a terminal, and anyone adding tools to a chat folder.
- **You get:** A checked workspace that your AI client can open.
- **You need:** Python 3.11 or newer. Git is optional.

HTML page: `quickstart.html`

**Is this page for you?**

This page uses a terminal. If you would rather stay in a chat, use [Get started in a chat](start-with-ai.md). You can add these tools to the same folder later. Not sure what fits you? [Choose your setup](choose-your-setup.md).

## Choose a size and a way to run it

Two choices that do not depend on each other, on one file format. Starting small costs nothing later.

- **Size: Lite or Full.** It follows the project and the model. Lite is four short files for one person and for small local models (tested from 4B up, not recommended at 1B). Full is for several projects, teams and larger windows. Declare your model's window in `[model] context_tokens` and `wayslate doctor` says whether the first read fits.
- **How to run it: without commands or with commands.** Can your AI run commands where your files are? If not, use Wayslate **without commands**: paste a prompt in a chat, and the AI works from the rules and the files. If it can, use it **with commands**: the **portable** file `wayslate.pyz`, with nothing to install, or the **installed** `wayslate` command. Both have the same commands and need Python 3.11 or newer, on your computer or on a cloud machine.

| Size | Without commands (in a chat) | With commands: portable (`wayslate.pyz`) | With commands: installed (`wayslate`) |
| --- | --- | --- | --- |
| **Lite**<br>Small personal projects and small local models | Paste the [Lite Web prompt](https://github.com/RavenEibu/wayslate/blob/main/START_WITH_AI.md#lite-web-prompt), one text of at most 2,500 bytes | `python3 wayslate.pyz start DIR --profile lite` | `wayslate start DIR --profile lite` |
| **Full**<br>Several projects, teams, MCP, storage connectors and rollouts | Paste the [Full Web prompt](start-with-ai.md), which opens three files, at most 32,000 bytes | `python3 wayslate.pyz start DIR` | `wayslate start DIR` |

**Is your AI in the cloud?** That alone does not decide it. A coding agent with a cloud machine and a copy of your repository can run the commands, in either size: Full works there too if the machine has Python 3.11 or newer. A chat that only reads your files cannot, even if you import the repository. If you clone only the code, your personal rules and your context do not come with it. So bring them along, and run `start` before any other command: `python3 wayslate.pyz start . --yes --no-sync`. [The steps for a cloud agent](choose-your-setup.md#a-cloud-agent-with-your-repository).

What you get with each one:

- **Lite with commands** creates four files. The AI first reads an `AI_BOOTSTRAP.md` of at most 1,000 bytes. Six skills start on their own, and each question gets 2,048 bytes of evidence by default. To grow, run `start` again with `--profile full`.
- **Full with commands** creates the workspace and client adapters, and team files on request. The AI first reads `AI_BOOTSTRAP.md`, `RULES.md` and the active context. Twelve skills start on their own, and each question gets 4,096 bytes of evidence by default.
- **Without commands,** a chat creates the files in your storage, and twelve skills start on their own with either prompt. For cited search and checks, run `wayslate start` on the same folder later.

[Hooks for your AI client](client-hooks.md) can point at `wayslate.pyz` too. Preview them with `wayslate hooks install --client claude --portable PATH --dry-run`. `wayslate doctor` tells portable, installed and connected apart. A chat prompt gives the AI rules to follow and nothing to run, so hooks, guards and receipts need the archive or the installed command.

The nine core rules and your approval step are the same in every cell. The rest of this page covers the commands.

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

The wizard opens with a menu of four and marks the entry that fits the folder:

| What you set up | Where the context goes | Same choice as an option |
| --- | --- | --- |
| **A project that I already have** | A folder of its own next to the project, `<project>-context`. The project gets no new files. | `--case project` |
| **Several projects that share one context** | One folder, linked to each project. | `--case several` |
| **Everything in one folder** | The folder itself. For something personal and private, or to keep the context inside a project on purpose. | `--case single` |
| **Join a context that already exists** | Where you cloned or copied it, from another computer or from your team. | `--case join` |

Then it asks for your name, solo or team mode, and a goal. When the context gets a folder of its own, it also offers a local `AGENTS.md` that points there and that Git ignores. Press Enter to accept each default. It shows what it will write, and after your yes it does five things:

1. Creates your personal home, `~/.wayslate`, with the universal `rules/core.md`, your own `rules/user.md`, 36 active skills, and a 102-skill optional catalog.
1. Links the active skills into the AI clients it finds on your computer. It never creates folders for a client you do not have. Change this in [providers.toml](configuration.md).
1. Writes the workspace: `AI_BOOTSTRAP.md`, `RULES.md`, `context.md`, `CONTEXT.toml`, `README.md` and short adapters (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`). Existing files are kept. Add `--full` or `--mode team` for `deployment.json` and starter templates.
1. Builds the local search index and runs `wayslate check`.
1. Shows a preview of the rules it can copy into each AI client, and asks. The default is yes. [What it copies and how to undo it](learning.md). Skip it with `--no-sync-rules`, or leave client folders alone entirely with `--no-sync`.

You are done when you see `WAYSLATE_CHECK=PASS` and a project entry point ending in `AI_BOOTSTRAP.md`. Open that folder in the AI client you prefer and ask, “Where did we leave off?”

Solo projects are **private** to your computer login, so `--shared` exports leave them out. `--mode team` registers the project as **shared**. Review its contents before you export anything.

## 3. Connect your AI clients in one step

`start` linked your skills and offered to copy your rules. `wayslate connect` adds the [MCP server](mcp-integration.md) and the [hooks](client-hooks.md), for every AI app that it finds on this computer. Run it in your own terminal.

```text
# Shows every file that would change and writes nothing
wayslate connect --all --dry-run

# The same table, one question, then every step
wayslate connect --all

wayslate connect --status
```

- **One app only?** `--client codex` instead of `--all`. `--no-hooks`, `--no-mcp` and `--no-rules` leave a step out.
- **What you chose before stays,** such as the tool guard or a server with `--read-only`. A second run changes only what is missing.
- **Nothing installed?** Add `--portable PATH` with the path of your `wayslate.pyz`.
- **Undo:** `wayslate connect --all --disconnect`.

Restart your AI apps afterwards. Codex asks you to [approve the hooks](client-hooks.md#codex-approve-the-hooks) itself.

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

An Obsidian vault gets the same treatment: `wayslate start ~/Notes` knows it by its `.obsidian` folder and [writes nothing into it](storage-local.md#search-an-obsidian-vault). For a project in any language, the wizard puts context in a sibling folder named `<project>-context`. Your code repository gets no new files. `check`, `doctor`, `route`, `ask`, and `rules` then find that folder on their own from the code repository, its subfolders, and its linked worktrees.

- `--link-code-pointer` adds a local `AGENTS.md` that points to the context folder. Git ignores it.
- `--case single` keeps everything in one folder. `--context-repo PATH` chooses another location.
- `--project-repo PATH` links another project to the same context.

## Non-interactive setup

```text
wayslate start ~/my-project --yes --owner "Sam" --name "My Project" --language auto --mode solo
```

`--yes` accepts every default, including the copy of your rules into installed clients. Add `--no-sync-rules` or `--no-sync` if a script should not touch them.

## Let an assistant set it up

An AI assistant that can run commands asks you the same questions, shows you the preview, and sets it up after your yes. The first two commands write nothing.

```text
# The four cases and their questions for this folder, as JSON
wayslate start ~/my-project --questions

# What it would write
wayslate start ~/my-project --case project --mode team --dry-run --json

# Write it
wayslate start ~/my-project --case project --mode team --yes --json
```

When an answer is missing, the command changes nothing and names it. [Answers in a file, and every status](https://github.com/RavenEibu/wayslate/blob/main/docs/cli.md#let-an-assistant-set-it-up).

## Starter commands for day-to-day work

Most days you only talk to your assistant. These commands cover the rest (see all [42 CLI commands](cli-reference.md)):

| Command | What it does |
| --- | --- |
| `wayslate help` | Explain common tasks in plain words. Add a topic, such as `wayslate help rag`, or a command. |
| `wayslate start [DIR]` | Set up a project or adopt an existing folder. |
| `wayslate connect --all` | Connect your AI clients: skills, rules, the MCP server and hooks. It shows every file and asks once. |
| `wayslate ask "question"` | Find the passages that answer a question, with citations you can check. It reads your latest edits first. |
| `wayslate rules list` | Show the project, personal and core rules in force, and which skills start on their own. |
| `wayslate rules add "RULE" --global` | Save a rule for every project after you confirm it. Use `--workspace DIR` for one project. |
| `wayslate learn SLUG -m "NOTE"` | Keep a lesson for later review. It does not change any rule. |
| `wayslate reflect` | Gather the lessons that wait, by topic, to [draft one proposal](learning.md#several-lessons-one-proposal-wayslate-reflect). It only reads. |
| `wayslate check [DIR]` | Check that the workspace is healthy. It changes nothing. |
