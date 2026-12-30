<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/RavenEibu/wayslate/main/docs/brand/wayslate-wordmark-white-transparent.png">
    <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/RavenEibu/wayslate/main/docs/brand/wayslate-wordmark-black-transparent.png">
    <img alt="WAYSLATE: Tua scientia · Tuae leges · Quavis mente" src="https://raw.githubusercontent.com/RavenEibu/wayslate/main/docs/brand/wayslate-wordmark-light.png" width="520">
  </picture>
</p>

# Wayslate

**Your notes, rules and skills live in files you own, so any AI can pick up where the last one left off.**
*Tua scientia · Tuae leges · Quavis mente.*

Wayslate keeps what an AI needs to work with you (context, standing rules, decisions, and reusable skills) in **storage you own**: Git, a local folder, Google Drive, Dropbox, Notion, Nextcloud, or S3. Switch models, providers, or machines anytime; your context stays with you.

In technical terms, it is a **local-first, federated context and learning environment**:

- **Local-first:** plain files in your own storage. Search, checks and the command line run on your computer.
- **Federated:** every AI client and teammate works from the same context, approved rules and skills. [How a rule reaches each AI](docs/every-ai.md). Private notes stay in your own space and out of shared exports.
- **Learning:** a correction you approve becomes a rule, and a task you repeat becomes a skill. This is text you can read, edit and delete. **No model is trained and no neural weights change.**

A cloud assistant still sees what you share with it. See [what leaves your device](https://raveneibu.github.io/wayslate/#privacy).

<p align="center">
  <img alt="Terminal demo of a handoff: one assistant saves that a rehearsal is on Friday, a different one finds that line with its source, and the old answer fails the check once the day changes." src="https://raw.githubusercontent.com/RavenEibu/wayslate/main/docs/demo-wayslate-handoff.gif" width="840">
</p>

<details>
<summary>The same demo as text (real output, shortened)</summary>

```console
$ wayslate start ~/rehearsal --profile lite --yes --no-sync
wrote 4 files (AI_BOOTSTRAP.md, CONTEXT.toml, CONTEXT.md, RULES.md)
WAYSLATE_CHECK=PASS
In a new chat, start with: "Read AI_BOOTSTRAP.md and tell me where we left off."

# Monday: your assistant saves where you left off
$ cd ~/rehearsal
$ printf '## CURRENT\nThe lanternfish rehearsal is on Friday.\n' > CONTEXT.md

# Tuesday: a different assistant, with no shared chat, finds it
$ wayslate ask "When is the lanternfish rehearsal?"
[rehearsal:CONTEXT.md:L1-L2@wt-d1aeeb24]
The lanternfish rehearsal is on Friday.

# An answer that names its source can be checked
$ echo 'It is on Friday [rehearsal:CONTEXT.md:L1-L2@wt-d1aeeb24].' > ~/answer.md
$ wayslate ask --check ~/answer.md
"citations_valid": true

# The plan changes, and the old answer stops passing
$ printf '## CURRENT\nThe lanternfish rehearsal is on Monday.\n' > CONTEXT.md
$ wayslate ask --check ~/answer.md
"citations_valid": false
```

</details>

<p align="center">
  <sub>
    <a href="https://raveneibu.github.io/wayslate/docs/examples.html"><strong>Explore six fictional workspaces</strong></a> to see how preferences, decisions, skills, and handoffs carry over between assistants.
  </sub>
</p>

**Find your starting point:**

| You are... | Start here | You need |
|---|---|---|
| New to AI tools or terminals | [What to expect](#new-to-ai-or-wayslate-what-to-expect), then [Option A](#option-a-start-in-any-web-chat-no-terminal-required) | An AI chat and a folder |
| Already using AI chats every day | [Option A](#option-a-start-in-any-web-chat-no-terminal-required) | An AI chat that can open links |
| A developer or operator | [Option B](#option-b-run-the-full-engine-anywhere-cli-mcp-server-or-single-file-zipapp), then [Fast paths](#fast-paths-for-developers-and-operators) | Python 3.11+ |
| Using several AI apps on this computer | [Option B](#option-b-run-the-full-engine-anywhere-cli-mcp-server-or-single-file-zipapp), then `wayslate connect --all --dry-run` | Python 3.11+ |
| Working with a coding agent in the cloud | [On a cloud machine or a fresh clone](docs/cli.md#on-a-cloud-machine-or-a-fresh-clone) | Python 3.11+ on that machine |
| Running a model on your own computer | [Local and small models](https://raveneibu.github.io/wayslate/docs/local-models.html) | A model of about 4B or larger |
| Working with private documents and a cloud AI | [Remove the names on your device first](https://raveneibu.github.io/wayslate/docs/private-documents.html) | Permission to share a cleaned copy |
| Using several AI chats at the same time | [One writer per file](https://raveneibu.github.io/wayslate/docs/parallel-chats.html) | Two or more chats |
| A team or a company | [Working with a team](https://raveneibu.github.io/wayslate/docs/team-mode.html) | Git and someone who reviews |

[Choose your setup](https://raveneibu.github.io/wayslate/docs/choose-your-setup.html) compares seven ways to use AI side by side.

## Choose a size and a way to run it

Two choices that do not depend on each other. Every combination uses the **same file format**, so you can start small and grow in the same folder.

- **Size: Lite or Full.** It follows the project and the model. Lite is four short files for one person and for small local models (tested from 4B up, not recommended at 1B). Full is for several projects, teams and larger windows. Declare your model's window in `[model] context_tokens` and `wayslate doctor` says whether the first read fits.
- **How to run it: without commands or with commands.** Can your AI run commands where your files are? If not, use Wayslate **without commands**: paste a prompt in a chat, and the AI works from the rules and the files. If it can, use it **with commands**: the **portable** file `wayslate.pyz`, with nothing to install, or the **installed** `wayslate` command. Both have the same commands and need Python 3.11 or newer, on your computer or on a cloud machine.

| Size | Without commands (in a chat) | With commands: portable (`wayslate.pyz`) | With commands: installed (`wayslate`) |
|---|---|---|---|
| **Lite**<br>Small personal projects and small local models | Paste the [Lite Web prompt](START_WITH_AI.md#lite-web-prompt), one text of at most 2,500 bytes | `python3 wayslate.pyz start DIR --profile lite` | `wayslate start DIR --profile lite` |
| **Full**<br>Several projects, teams, MCP, storage connectors and rollouts | Paste the [Full Web prompt](#option-a-start-in-any-web-chat-no-terminal-required), which opens three files, at most 32,000 bytes | `python3 wayslate.pyz start DIR` | `wayslate start DIR` |

**Is your AI in the cloud?** That alone does not decide it. A coding agent with a cloud machine and a copy of your repository can run the commands, in either size: Full works there too if the machine has Python 3.11 or newer. A chat that only reads your files cannot, even if you import the repository. To find out, ask it to run `python3 --version` and show the output, or to say that it cannot. If you clone only the code, your personal rules and your context do not come with it. So bring them along, and run `start` before any other command: `python3 wayslate.pyz start . --yes --no-sync`. [On a cloud machine or a fresh clone](docs/cli.md#on-a-cloud-machine-or-a-fresh-clone) has the steps.

[Hooks that connect Wayslate to your AI client](https://raveneibu.github.io/wayslate/docs/client-hooks.html) can point at `wayslate.pyz` too (preview with `wayslate hooks install --client claude --portable PATH --dry-run`), and `wayslate doctor` tells *portable*, *installed* and *connected* apart. A chat prompt gives the AI rules to follow and nothing to run, so hooks, guards and receipts need the archive or the installed command.

### The three starting points

What you get with each one:

- **Lite with commands** creates four files. The AI first reads an `AI_BOOTSTRAP.md` of at most 1,000 bytes. Six skills start on their own, and each question to `wayslate ask` gets 2,048 bytes of evidence by default. To grow, run `start` again with `--profile full`.
- **Full with commands** creates the workspace and client adapters, and team files on request. The AI first reads `AI_BOOTSTRAP.md`, `RULES.md` and the active context. Twelve skills start on their own, and each question gets 4,096 bytes of evidence by default.
- **Without commands,** a chat creates five items in your storage, and twelve skills start on their own with either prompt. It opens the storage and per-turn guides only when a request needs them. For cited search and checks, run `wayslate start` on the same folder later.

All nine core rules and your approval step are the same in every cell. Not sure? Start in a chat, or with Full in a terminal.

**Small models.** The smallest size we recommend is about 4B, with checks that run outside the model. In one pass of eight written cases on `0.23.1` (temperature 0, no tools), a model of about 1B passed 3, two of about 4B passed 5 and 6, one of about 9B passed 6, and three of about 26B to 35B passed 7, 8 and 8. That is a small sample, not a promise. [What we tested, and how much text each setup reads first](https://raveneibu.github.io/wayslate/docs/local-models.html).

## New to AI or Wayslate? What to expect

A new AI chat usually starts from zero. It does not know what you decided yesterday or how you like things done, and what one app remembers stays inside that app. Wayslate keeps that knowledge in a few files you own, so any assistant can read them before it starts.

**Day 1 does not feel like magic.** You get a clear structure and safety rules, but the assistant does not know your habits yet. You still correct it, like in any chat. The difference is what happens to the correction:

| | Ordinary chat | With Wayslate |
|---|---|---|
| **You say** | "Give me a hint before the answer." | "Give me a hint before the answer." |
| **Right now** | The assistant does it. | The assistant does it, then offers: *"Save as a rule: always give one hint before the full answer? (save / tweak / skip)"* |
| **Next week, in a new chat or a different AI** | You explain it again. | It reads your rule and starts with a hint. |

Repeat that for a month and the payoff compounds: you explain less, and more of the work runs the way you want. By **Week 1**, new chats pick up where you left off. By **Month 1**, tasks you repeat run from checklists you approved.

### Three pieces and a waiting room

| File | In plain words | Example | When it changes |
|---|---|---|---|
| **`CONTEXT`** | *"Where we left off"* | "Hall booked for Friday. Next: choose a caterer." | By itself, after real progress |
| **`RULES`** | *"How I always want you to work"* | "Use metric units." | Only when you say yes |
| **`SKILLS`** | *"How to repeat a task, step by step"* | "Monthly budget check" | Only when you say yes |
| **`PROPOSALS`** | *"Drafts waiting for your yes or no"* | "Move 40 from travel to food?" | Whenever something needs your decision |

Rule or skill? If it applies to **every** conversation, it is a rule. If it is a recipe for **one kind of job**, it is a skill.

### What to say

No commands to learn. Use your own words, in any language:

| You say | What happens |
|---|---|
| "Check where we left off." | It reads `CONTEXT` and tells you the last decision and the next step. |
| "Save this as a rule: always use metric units." | It shows you the exact line and saves it to `RULES`. |
| "We do this every month. Turn this into a skill." | It drafts the steps and checks, and saves them once you approve. |
| "Audit this before we ship." | It checks every promise against evidence and changes nothing. |
| "Which rules and skills are active?" | It lists them in plain language. |

### What it does alone, and what always waits for you

| Automatic, during your chats | Always needs your yes |
|---|---|
| Reading your rules and context at the start | Adding, changing or removing a rule |
| Replying in the language you write in | Creating, changing or retiring a skill |
| Updating `CONTEXT` after real progress | Editing your live documents, spreadsheets or code |
| Drafting a proposal when you correct it or repeat a task | Changing anything shared with a team |

Nothing runs in the background while your chat is closed. If the chat cannot write to your folder, it gives you the exact text to save yourself. An assistant can still miss a rule in a long chat: say *"Check RULES and try again."*

The [beginner guide](https://raveneibu.github.io/wayslate/docs/new-to-wayslate.html) has more examples and prompts you can copy.

## Quick Start

Two ways to start, one set of files. Begin with either and [move between them](#one-workspace-both-ways) later.

### Option A: Start in any web chat (no terminal required)

Paste this **Full Web prompt** (in **any language**) into **any AI client** connected to Google Drive, Dropbox, Notion, or a local folder. Add your topic and storage, or let the AI ask you:

```text
Read these Wayslate files and set up my workspace (ask me for the topic and where I want to store it if I did not specify them):
https://raw.githubusercontent.com/RavenEibu/wayslate/v0.29.0/START_WITH_AI.md
https://raw.githubusercontent.com/RavenEibu/wayslate/v0.29.0/core/CORE_RULES.md
https://raw.githubusercontent.com/RavenEibu/wayslate/v0.29.0/SKILLS_INDEX.md
```

> Why three links? Many web chats cannot read `github.com` pages and will not follow links inside a page they opened. Pasting the raw links lets any assistant read the setup steps, the rules and the directory of all 36 active skills in its first reply (about 8,000 tokens). It opens the storage and team guides only if you need them.

**Small context window, or a chat that cannot open links?** Copy the [Lite Web prompt](START_WITH_AI.md#lite-web-prompt). It is one self-contained text of at most 2,500 bytes with the same nine rules and the same automatic skills.

The assistant creates five items in your language: `AI_BOOTSTRAP` (where any assistant starts reading), `RULES`, `CONTEXT`, `SKILLS` with one starter skill, and `PROPOSALS`. Tomorrow, in the same AI or a different one, say: *"Read AI_BOOTSTRAP in my project folder and tell me where we left off."*

### Option B: Run the full engine anywhere (CLI, MCP server, or single-file zipapp)

```sh
# 1. Local CLI (Python 3.11+, zero runtime dependencies)
pipx install wayslate          # or: uv tool install wayslate
wayslate start ~/my-project    # opens with a menu, shows what it will write, and waits for your yes

# 2. Connect every AI app on this computer in one step: skills, rules, MCP server and hooks
wayslate connect --all --dry-run         # every file that would change; nothing is written
wayslate connect --all                   # the same table, one question, then every step

# 3. Or only the MCP server, for any MCP client
wayslate mcp --install CLIENT --dry-run  # preview the entry; `wayslate mcp --help` lists the client names
wayslate mcp                             # stdio (default)
wayslate mcp --http 127.0.0.1:8765 --token-env WAYSLATE_MCP_TOKEN  # Streamable HTTP, several clients at once

# 4. Portable: a single file, nothing to install (cloud machines, Python sandboxes, air-gapped hosts)
python3 wayslate.pyz start ~/my-project
```

Download [`wayslate.pyz`](https://github.com/RavenEibu/wayslate/releases/latest/download/wayslate.pyz) from the latest release, or build it from a checkout with `python3 tools/build_zipapp.py --output dist/wayslate.pyz`. *(Developing on Wayslate itself? Run `pip install -e .` or `./tools/bin/wayslate --help` inside a local checkout.)*

**`start` asks what you want to set up:** one project, several projects that share a context, everything in one folder, or a context that already exists. It suggests the one that fits the folder, in any programming language. Is an assistant doing it for you? It runs `wayslate start DIR --questions` and asks you the same things. [What you can set up](docs/cli.md#what-you-can-set-up)

Eight everyday commands cover daily work (`start`, `ask`, `learn`, `apply`, `check`, `skills`, `goal`, `mcp`), out of 41 in total. Run `wayslate help` for a short guide by task, or `wayslate help TOPIC` for one topic.

**`connect` asks once and can be undone.** What you chose before stays, such as the tool guard or a server with `--read-only`. `wayslate connect --status` says what is connected, and `wayslate connect --all --disconnect` takes it out again. Run it in your own terminal: inside an agent session it leaves the hooks to you. [What it does](docs/cli.md#connect-your-ai-clients-wayslate-connect)

**Want the smallest setup?** `wayslate start ~/my-notes --profile lite` creates four short files for one person. `wayslate start ~/my-notes --profile full` upgrades the same folder later and keeps your rules and notes.

### One workspace, both ways

Started in a chat and want the tools later? Run `wayslate start` on the same folder. It adopts the files you have:

- Your `CONTEXT.md`, `RULES.md`, `SKILLS.md` and `PROPOSALS.md` stay as they are. `CONTEXT.md` remains the only state file, with no duplicate `context.md`.
- It adds `CONTEXT.toml` (routing), a `README.md` if you have none, and short `AGENTS.md`, `CLAUDE.md` and `GEMINI.md` adapters. If `AI_BOOTSTRAP.md` lacks the entry points, it gets a short note at the end.
- It works on Markdown files on disk. Export Google Docs or Notion pages to Markdown first.

You gain offline search with citations, secret checks and health checks. The same folder still works in a web chat.

## Fast paths for developers and operators

**From a correction to a rule every client follows:**

```sh
wayslate rules list                                                    # project, personal and core rules
wayslate rules add "Cite the source of every figure" --workspace .     # this project
wayslate rules add "Cite the source of every figure" --global          # every project
wayslate learn cite-sources -m "Reports without sources were sent back twice."   # not a rule yet: keep the lesson
wayslate reflect                                                       # pending lessons by topic, to draft a proposal from
wayslate apply reviewed.patch --no-sync                                # apply a reviewed patch, leave client folders alone
wayslate sync --rules --dry-run                                        # preview copying personal rules into each client
wayslate rules export                                                  # one text, for a chat that reads no file of yours
wayslate rules copies                                                  # which copies are current, in files and in chats
```

- `rules add` asks in the terminal. An agent without one must show you the exact rule and pass `--yes` only after you agree. In a team workspace, it writes a proposal and leaves `RULES.md` alone.
- `reflect` only reads. Its packet has the pending lessons, recent work and the rules that exist. You or a model edit copies of the files, `wayslate reflect --make-patch` saves the difference as a proposal, and only your `wayslate apply` changes a rule. [From lessons to a proposal](docs/cli.md#from-lessons-to-a-proposal-wayslate-reflect)
- `start` previews `sync --rules` and then asks, with **yes** as the default. `--yes` accepts it too. Answer no or pass `--no-sync-rules` to skip it, or `--no-sync` to leave client folders alone entirely.
- A rule reaches 22 clients through the file that they already read, any other program through `sync --rules --to FILE`, an MCP client through the server, and any chat as a text to paste. `rules remove` retires a rule in every file, and `rules copies` says where you have to paste again. [What was checked in each one](docs/every-ai.md)
- The copy is one marked block per client file. It keeps your own text, skips symbolic links (unless you add `--follow-links` or confirm in the terminal) and, when your rules are too long for a client, keeps the newest ones. Undo it with `wayslate sync --rules --unsync`.
- `wayslate review decide ID DECISION --reason "..." --yes` records a decision from a script. Pass `--yes` only after a person agreed to that exact decision.

**Search that updates itself.** Ask right after you edit. `wayslate ask` and the MCP tool `wayslate_ask` pick up new and changed files before they answer. To turn that off, pass `--no-auto-update` or set `auto_update = false` in `config/knowledge.toml`. `--read-only` never writes to disk. [How search stays current](docs/knowledge.md#source-selection-and-updates)

**Search that follows your links.** `ask` understands `[[wikilinks]]`, `aliases` and tags of an Obsidian vault, finds "commit" when you ask for "commits", and `--since 7d` limits it to recent files. `exclude_tags` keeps private notes out. `wayslate start ~/Notes` knows a vault by its `.obsidian` folder and writes nothing into it. [Links between notes](docs/knowledge.md#links-between-notes)

**Runs on its own, with an off switch.** Twelve skills start without being asked, such as `diagnose` for a bug. They only draft. List the ones you do not want in `config/autonomy.toml`, and see what is on or off with `wayslate rules list`. The core rules and your approval have no off switch. [Choose what runs on its own](docs/cli.md#choose-what-runs-on-its-own)

**Your files from another device.** One `wayslate mcp --http` server answers several clients at the same time, and each answer has its own `Pack-ID` for the check. `wayslate mcp --install CLIENT --url URL --token-env VAR` connects a client on another device, and `--profile lite` offers five tools to a small model. [The guide for Tailscale, ZeroTier and a LAN](https://raveneibu.github.io/wayslate/docs/mcp-integration.html#sec-reach-your-files-from-other-devices)

**After an upgrade, restart your AI app or MCP server.** A running server keeps the old code until then.

**Code repositories stay clean.** `wayslate start` on a project in any language creates a sibling `<project>-context` folder, and several projects can share one. `check`, `doctor`, `route`, `ask`, and `rules` then find it automatically from the code repository, its subdirectories, and its linked worktrees. The mapping stays in your private home (`companions.toml`). Add `--link-code-pointer` for an untracked local `AGENTS.md` pointer, or choose `--case single` to keep everything together. [What happens in each case](docs/cli.md#what-you-can-set-up)

**Read-only until you approve.** Workspaces start in `MODE = READ_ONLY` (called `MODE = AUDIT` before `0.20.0`). The `audit` skill goes further: it tests the promises of software, documents, finances or agent instructions and reports evidence, without touching the target.

**Go deeper:**

| You want | Go to |
|---|---|
| All 41 commands | [`docs/cli.md`](docs/cli.md) |
| Every AI client connected in one step | [`wayslate connect`](docs/cli.md#connect-your-ai-clients-wayslate-connect) |
| Hooks for Claude Code, Codex and other clients | [Connect your AI client (site)](https://raveneibu.github.io/wayslate/docs/client-hooks.html) |
| How a rule reaches each AI, and what was checked | [`docs/every-ai.md`](docs/every-ai.md) |
| Rules that reach every session without asking | [Reloading rules](docs/cli.md#reloading-rules-after-compaction) |
| Work that a crash or a quota cut off | [`wayslate journal`](docs/cli.md#work-journal), off until you turn it on |
| A person's yes before rule changes merge | [`wayslate pr-check`](docs/cli.md#rule-changes-in-a-pull-request) for GitHub and GitLab |
| What stops your AI, and what stops a teammate | [What stops whom](core/AUTHORITY.md#what-stops-whom-with-one-account-per-person) |
| MCP tools, `--read-only` and `--shared-only` | [MCP guide (site)](https://raveneibu.github.io/wayslate/docs/mcp-integration.html) |
| Offline cited search | [`docs/knowledge.md`](docs/knowledge.md) |
| Your Obsidian vault | [Search an Obsidian vault (site)](https://raveneibu.github.io/wayslate/docs/storage-local.html#sec-search-an-obsidian-vault) |
| Your files from another device | [Remote MCP over Tailscale, ZeroTier or a LAN (site)](https://raveneibu.github.io/wayslate/docs/mcp-integration.html#sec-reach-your-files-from-other-devices) |
| Long files on 27B and other local models | [`wayslate slice`](docs/cli.md#deterministic-slicing-for-long-capsules-wayslate-slice) |
| Team branches, review gates and receipts | [`modules/team/README.md`](modules/team/README.md) |
| JSON schemas | [`contracts/`](contracts/README.md) |
| Upgrades across many repositories | [`docs/rollout.md`](docs/rollout.md) |
| Version numbers and release checklist | [`docs/releasing.md`](docs/releasing.md) |
| Release checks (from a checkout) | `python3 tools/dev/release_audit.py --strict-dist --require-jsonschema` |

## How Wayslate Works

- **Bring your own AI.** No vendor is preferred. Antigravity, Claude, Codex, Copilot, Cursor, Gemini CLI, OpenCode, Windsurf, Zed, local models and web chats all work from the same files. Each one gets your rules [by a file, by MCP or as a text](docs/every-ai.md). Thin adapters (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`) only point to `AI_BOOTSTRAP.md`.
- **Bring your own storage.** Git is the reference backend; pluggable storage connectors ([`core/STORAGE_CONNECTORS.md`](core/STORAGE_CONNECTORS.md)) extend the same core to cloud drives, wikis, and local folders. Your own client or MCP server connects them, `wayslate doctor` checks their manifest, and [an example](examples/storage-connector/README.md) shows drivers for local folders and WebDAV.
- **Deterministic first.** Routing (`CONTEXT.toml`), privacy projection, slicing and replay are code and schemas, not prompts.
- **Proactive continuity & human-governed learning.** On every material turn the AI updates `CONTEXT` and proposes lessons or reusable skills ([`core/PROACTIVE_LOOP.md`](core/PROACTIVE_LOOP.md)). In solo mode your plain "yes" saves them. In team mode changes go through review first.
- **Any domain, any language.** Software, operations, finance, CAD architecture, creative or personal projects. Framework rules stay in English for portability; responses default to `auto` (the language you write in). Names work in any script: set `WAYSLATE_HUMAN` to choose who is working ([details](docs/i18n.md)).

## How Wayslate compares to agent-memory servers and Obsidian MCP

Agent-memory servers such as Hindsight, Mem0 and Zep (with its open-source library Graphiti) let a model extract facts from conversations and bring them back later. An Obsidian MCP server lets an AI read and edit your vault. Wayslate keeps context and rules in files, and a person approves what becomes a rule.

| | Wayslate | Automatic agent-memory servers | Plain Obsidian MCP |
|---|---|---|---|
| **Source of truth** | Plain files that you own, in Git if you want their history. The search index only holds copies | The store of the server: facts that a model extracted, in a database, a vector store or a graph | The notes in your vault |
| **What has to run** | Python 3.11 or newer, no other dependency and no daemon. The portable `wayslate.pyz` is about 1.2 MB | A model that extracts, and a store. Hindsight uses PostgreSQL with pgvector and can bring its own. The Mem0 server uses PostgreSQL with pgvector, and its library a local Qdrant. Graphiti needs a graph database such as Neo4j or FalkorDB, or an embedded one | The MCP server, and for some of them Obsidian itself, open and with a plugin |
| **Proof behind an answer** | File, lines and revision of each passage (`path:L4-L6@commit`). `ask --check` fails when a citation is missing, made up or out of date | The wording of a fact comes from a model. Some keep a link to its source: Graphiti to the episode, Hindsight to quotes behind its observations | The text of a note as it is now |
| **What it learns** | A correction stays a draft until you say yes (`CANDIDATE != ACCEPTED`), so a wrong or planted sentence does not become a rule by itself. `CONTEXT` does change on its own, as text that you can read and compare | It learns from each conversation, without a review step in the default setup. That is less work for you, and a wrong or planted statement can be stored like a right one | Whatever the assistant writes, if you let it write |
| **Secrets and private notes** | On by default. Passages that look like a password, token or key never enter the index, and each folder is private or shared. It knows common shapes, not every secret | Optional or up to you. Hindsight has a policy that you turn on, and Mem0 takes instructions for its model | Depends on the server |
| **Using them together** | Index a vault with its `[[wikilinks]]`, aliases and `exclude_tags`, and serve it to your other devices with `wayslate mcp --http` behind `tailscale serve` | Let it remember conversations, and keep decisions and rules in your files | Let it edit notes, and ask Wayslate for passages with a source |

Do you want an assistant that remembers a lot from many conversations, without deciding what to keep? Then a memory server fits better. We read the public documentation of these projects in December 2026, and they change often: [Hindsight](https://github.com/vectorize-io/hindsight), [Mem0](https://docs.mem0.ai/open-source/overview), [Graphiti](https://github.com/getzep/graphiti).

To try it, see [an Obsidian vault](https://raveneibu.github.io/wayslate/docs/storage-local.html#sec-search-an-obsidian-vault) and [remote MCP](https://raveneibu.github.io/wayslate/docs/mcp-integration.html#sec-reach-your-files-from-other-devices).

## Examples

All examples under [`examples/`](examples/README.md) are synthetic and runnable:

| Example | Storage | Highlights |
|---|---|---|
| [`examples/personal-gdrive/`](examples/personal-gdrive/README.md) | Google Drive (non-Git) | Zero-CLI 5-file workspace, `Tasks/` folder, validated `storage-connector.json` |
| [`examples/personal-lite/`](examples/personal-lite/CONTEXT.md) | Local folder (**Lite** profile) | Four short files: a personal agenda and weekly tasks |
| [`examples/individual/`](examples/individual/README.md) | Git | Solo workspace with personal context and decisions |
| [`examples/team/`](examples/team/README.md) | Git (multi-user) | Per-user branches (`user/<login>`), `tasks/<id>/current.md` + `candidates/`, human merge gates |
| [`examples/creative/`](examples/creative/README.md) | Git | Canon and evolving creative direction |
| [`examples/architecture/`](examples/architecture/README.md) | Git | CAD/architecture workflow with domain skills |

## Teams & Safeguards

Wayslate is the primary generic framework. [Private methods](modules/private-state/README.md) customize how each person works within project rules. [Product guards](modules/product-guard/README.md) use a trusted broker and single-use approvals (`wayslate gate`). Work deployments may import reviewed releases internally. Only a rewritten, domain-free mechanism may be proposed back, by explicit human submission; no work content, data, examples, tasks or lessons return ([policy](docs/rollout.md)).

## Documentation

Start at the **[Documentation Hub (`docs/README.md`)](docs/README.md)** or jump straight to a guide by experience level:

- **New to AI / Getting started:** [Beginner guide (site)](https://raveneibu.github.io/wayslate/docs/new-to-wayslate.html) · [`START_WITH_AI.md`](START_WITH_AI.md) · [`SKILLS_INDEX.md`](SKILLS_INDEX.md) · [`docs/cli.md`](docs/cli.md) (all 41 CLI commands including `wayslate connect`, `reflect`, `mcp`, `rules`, `gate`, `pr-check`, `journal`, `where`, `fleet`, and `team-status`)
- **Core architecture:** [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) · [`core/CORE_RULES.md`](core/CORE_RULES.md) · [`core/PROACTIVE_LOOP.md`](core/PROACTIVE_LOOP.md) · [`core/STORAGE_CONNECTORS.md`](core/STORAGE_CONNECTORS.md) · [`core/EXECUTION_TOPOLOGY.md`](core/EXECUTION_TOPOLOGY.md)
- **Retrieval & language:** [`docs/knowledge.md`](docs/knowledge.md) (SQLite FTS5 / BM25 cited packs) · [`docs/i18n.md`](docs/i18n.md)
- **Teams & modules:** [`modules/team/README.md`](modules/team/README.md) · [`docs/features-matrix.md`](docs/features-matrix.md)
- **Static docs site:** [`site/`](site/index.html) (GitHub Pages landing and searchable docs)

## Support & Enterprise

- **Support independent development:** [Ko-fi (USD / International)](https://ko-fi.com/raveneibu) · [Cafecito (ARS / Argentina)](https://cafecito.app/raveneibu)
- **Enterprise & team use:** For commercial licensing, team deployments, custom storage connectors, or curated domain skill packs, contact [arcemartinez.agustin@gmail.com](mailto:arcemartinez.agustin@gmail.com?subject=Wayslate%20Enterprise%20Inquiry).

## Status & License

**Release `0.29.0` (Apache-2.0):** stdlib-only CLI (8 everyday commands, 41 in total), a guided setup for a project in any language, several projects, one folder or an existing context, for a person or an assistant (`start`), with two independent choices over one file format (size: Lite or Full; way to run: without commands in a chat, or with commands, portable or installed), tightened Lite guardrails and starter `templates/cards.toml` for small/local models, `CONTEXT.md` duplicate-frontmatter/heading warnings in `check` and `doctor`, every AI client connected in one step (`connect`), client hooks (`hooks install/remove/status/run`) with data-driven adapters for Antigravity, Claude Code, Codex and Gemini CLI plus a `clients/pi/` extension (checked inside pi 1.7.0 and 1.11.0), prompt rule cards (`rules card`), start/compaction reload that also names `AI_BOOTSTRAP.md` (`rules reload`), an optional local work journal to pick up cut-off work (`journal`, `ask --include-journal`), a person's approval for rule changes before they merge on GitHub or GitLab (`pr-check`), personal hardening controls (`controls.toml`), audience draft review (`rules review-draft`) and outgoing change scanning (`rules scan-output`, including built-in payment-card, private-key, token, address-with-password and literal-password detection, and `--identifiers`), protected-repository receipts (`gate approve`, `gate guard --protect-repo`), with merges tied to the reviewed commit and approvals left to a person, and user hook-file protection (including `.agents/`, `.agent/` and `.pi/`), typed commit/branch format checks, write classes and verified `slice`, need-to-command routing, `doctor` connection and `PROFILE_FIT` checks, local `selfcheck`, offline release policy auditing (`rollout --audit-release`) and published-release rollout gating, closed-loop learning (`learn`, `reflect`, `review`, `rules`, transactional `apply`), ranked self-updating retrieval that follows `[[wikilinks]]`, aliases, tags and word forms, with optional embeddings (`[embeddings]`, `index embed`) and `ask --since`, `sync --rules` (including through symlinks), an MCP `2025-03-26` server that answers several clients at once over HTTP, with `--read-only`, `--shared-only`, `--profile lite`, installs for a server elsewhere (`mcp --install --url`) and rule cards without hooks, single-file `wayslate.pyz`, 36 active skills and 102 optional catalog skills (including `peer-threads` for AI chats that work at the same time and `scrub-rehydrate` for private documents), a pre-rendered docs site for people and AI assistants, zero-CLI cloud start, and CI on Linux, macOS and Windows with Python 3.11 to 3.13. See [`CHANGELOG.md`](CHANGELOG.md) for upgrade notes.

- **Wayslate core & code:** [Apache License 2.0](LICENSE) (`SPDX: Apache-2.0`), Copyright 2026 Agustín Arce Martínez.
- **License scope & trademarks:** [`NOTICE.md`](NOTICE.md) (brand marks and motto are reserved under Apache-2.0 Section 6).
- **Third-party MIT catalog & adapted skills:** [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) (consolidated attributions, pinned commits, and verbatim MIT license texts).
