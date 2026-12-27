# Choose your setup

> Seven common ways to use AI, the parts of Wayslate that fit each one, and the first step to take.

- **For:** People who already use AI, or are about to, and want to know which parts they need.
- **You get:** One row that matches how you work, and where to begin.

HTML page: `choose-your-setup.html`

Every setup uses the same files. You can start with one, add another later and keep everything you saved.

## Find your row

| How you use AI | Good for | Parts of Wayslate | First step |
| --- | --- | --- | --- |
| **One AI in a web chat** | The quickest start, with nothing to install and no special computer. | The setup prompt and a folder. | [Paste one prompt](start-with-ai.md) |
| **A cloud agent with your repository** | Coding tasks that can go on while your computer is off. | Lite or Full with commands, if the machine has Python 3.11 or newer. | [Run `start` on the new machine](choose-your-setup.md#a-cloud-agent-with-your-repository) |
| **One small local model**<br>About 4B to 9B | Notes, questions about your files and guided tasks, with nothing sent to a cloud. | The Lite size, rule cards, hooks, and checks that run outside the model. | `wayslate start DIR --profile lite` |
| **One larger local model**<br>About 26B to 35B | Everyday offline work on bigger projects. | The Full size, cited search, hooks and your own controls. | `wayslate start DIR` |
| **A local model and a cloud AI** | Private documents: legal, health, HR, finance. | The optional skill `scrub-rehydrate`, the outgoing checks and your own review. | [Read the five phases](private-documents.md) |
| **Several AI chats at the same time** | Two or more chats, apps or computers on one project. | The optional skill `peer-threads`. | [Name one writer per file](parallel-chats.md) |
| **Cheap first, stronger when needed** | Saving money, quota, memory or energy. | Core rule 9, and the skills `local-model-run` and `providers`. | [Sort your tasks](choose-your-setup.md#cheap-first-stronger-when-needed) |

The letter B stands for billions of parameters, the usual measure of a model's size. A team adds shared rules and a review step to any of these rows: see [a team or a company](choose-your-setup.md#a-team-or-a-company). A second computer fits any of them too: see [several devices or remote agents](choose-your-setup.md#several-devices-or-remote-agents).

## One AI in a web chat

You paste a prompt, the assistant reads three public files and then creates five items in a folder you choose. This is Wayslate **without commands**. The chat gets rules to follow and nothing to run, so no check runs by itself. The rules guide the assistant, and you look at the result.

- **Start here:** [Get started in a chat](start-with-ai.md).
- **The chat cannot open links, or its window is small?** Use the [Lite Web prompt](https://github.com/RavenEibu/wayslate/blob/main/START_WITH_AI.md#lite-web-prompt), one short text with the same nine rules.
- **You use a cloud AI from a terminal or an editor?** Then you can have the commands too. Take the Full size and [connect every client in one step](quickstart.md#3-connect-your-ai-clients-in-one-step) with `wayslate connect`.

## A cloud agent with your repository

A coding agent with a cloud machine and a copy of your repository can use Wayslate **with commands**, in either size: Full works there too if the machine has Python 3.11 or newer. A chat that only reads your files cannot, even if you import the repository. To find out, ask it to run `python3 --version` and show the output, or to say that it cannot.

**Run `start` first on every new machine.** It has no Wayslate home yet, and if you clone only the code, your personal rules and your context do not come with it. In this order:

1. **Bring the context, not only the code.** A code project keeps its context in a [separate `<project>-context` folder](storage-git.md#companion-vs-inline-layout) by default. Clone both side by side, or set the project up with `--layout inline`. With the code alone, `start` creates a second, empty context in that same place, and warns you about it.
1. **Bring your personal rules, if you want them there.** They stay on your computer, in `~/.wayslate/rules/user.md`. To use them elsewhere, keep [your Wayslate home](installation.md) in a private repository, clone it there and point `WAYSLATE_HOME` to the clone. Whoever can read that machine can read your home.
1. **Run `start` before any other command.** Download [wayslate.pyz](https://github.com/RavenEibu/wayslate/releases/latest/download/wayslate.pyz) there and run `python3 wayslate.pyz start . --yes --no-sync` in your project. Until then `ask` stops and says that nothing is set up here, and `check` answers `NO_CONTEXT`. An AI can invent a result, so look for `WAYSLATE_CHECK=PASS` in the output and for the files themselves.
1. **Some steps are only yours.** Inside an agent session Wayslate refuses `hooks install`, `hooks remove` and `gate approve`. Run them in your own terminal.

Commit and push the changes to your context and rules before the machine goes away. [The same steps in the CLI guide](https://github.com/RavenEibu/wayslate/blob/main/docs/cli.md#on-a-cloud-machine-or-a-fresh-clone) add the details and the official pages behind them.

## One small local model

Small models lose track of long instructions and fill gaps with guesses. The Lite size keeps the first read to about 1,500 bytes. Then let code do the checking, because it does not depend on what the model remembers.

- **Start here:** [Local and small models](local-models.md). It has the results of our tests and seven ways to help.
- **The smallest size we recommend is about 4B.** A model of about 1B failed most of our cases.

## One larger local model

The larger models we tested followed the written rules without extra help. Use the Full size: it adds several projects, cited search with more evidence per question, and team files when you ask for them.

- **Start here:** [CLI quickstart](quickstart.md).
- **Check that it fits.** The first read of a new Full workspace needs a window of about 19,000 tokens or more. [Declare your window](configuration.md#4-model-controls-and-commit_format), and `wayslate doctor` tells you.
- **For long files,** [read one section at a time](context-slicing.md#2-deterministic-markdown-slicing-wayslate-slice).

## A local model and a cloud AI

The local model helps you list the names in a document. Plain code replaces them with labels such as `[PARTY_1]`, three checks look for what was left, and you say yes before anything leaves. The cloud AI works on the cleaned copy, and you put the real names back on your device.

This lowers exposure. It does not make a text anonymous, and it does not certify HIPAA, GDPR or any other requirement.

- **Start here:** [Private documents and a cloud AI](private-documents.md).

## Several AI chats at the same time

Two chats that edit the same file overwrite each other, and a mistake in one becomes a fact in the other. Give each file one writer, send short messages that stand alone, and keep approvals to yourself.

- **Start here:** [Several AI chats at once](parallel-chats.md).
- **One chat stops and another continues?** That is a handoff. Ask for the [handoff](skills-active.md#handoff) skill instead.

## Cheap first, stronger when needed

Core rule 9 says it in one line: use the lowest layer and model that can do the job, and ask before you move to a more expensive one.

1. **Let code do what code can do.** Counting, comparing, searching and checking formats need no model. `wayslate check`, `wayslate ask` and your own tests are free to repeat.
1. **Give a small model short, clear tasks.** Sorting, extracting and small edits with a test at the end work best.
1. **Move up when a check fails,** not when an answer only sounds weak. Allow one repair attempt, go back to the best version, and then use a stronger model.
1. **You decide about the cost.** The assistant asks before it uses a more expensive model.
1. **Write down what worked.** `wayslate route-log summary --days 14` compares the results you logged, so the next choice rests on them.

The skill [providers](skills-active.md#providers) matches kinds of task to model tiers, [local-model-run](skills-active.md#local-model-run) covers small models, and [the five layers of work](execution-modes.md#five-execution-layers) explain the idea. For scripts, [`wayslate plan`](cli-reference.md) picks a layer from files that describe your policy and your task. It has its own names for the layers, from `DIRECT_TOOL` to `REMOTE_ENVIRONMENT`.

## Several devices or remote agents

Your files are on one computer, and you want to ask them from a laptop, or from an agent that runs on another machine. That computer runs the MCP server, and a private network such as Tailscale, ZeroTier or your LAN carries the questions.

| Network | How the server listens | Encryption |
| --- | --- | --- |
| **Tailscale**<br>Recommended | On `127.0.0.1`, with `tailscale serve` in front | HTTPS |
| **ZeroTier** | On the ZeroTier address of the computer | By ZeroTier, between its members |
| **Plain LAN** | On `127.0.0.1`, behind an HTTPS proxy or an SSH tunnel | Only what you add |

- **Start here:** [Reach your files from other devices](mcp-integration.md#reach-your-files-from-other-devices). Always set a token (`--token-env`) and the name of the server (`--allow-host`), and add `--shared-only` for an agent that should not read your private notes.
- **On each other device,** `wayslate connect --all --url URL --token-env VAR` writes the address into every AI app there. The token stays in your variable. [What each client gets](mcp-integration.md#what-each-client-gets).
- **Several devices can ask at the same time.** [How answers stay apart](mcp-integration.md#several-clients-at-once). For a small model, start the server with `--profile lite`.
- **Your notes are in Obsidian?** Run [`wayslate start` on the vault](storage-local.md#search-an-obsidian-vault) first.
- **You want to edit on both devices?** The server answers questions and takes lessons. To change files, sync the folder or use [Git](storage-git.md).

## What about an automatic memory server?

Hindsight, Mem0 and Zep (Graphiti) let a model extract facts from your conversations, store them in a database or a graph, and bring them back later. That needs little from you. Wayslate keeps plain files, and a rule or a skill changes only after your yes, so you can trace an answer to a line and undo a mistake with an editor.

- **Take a memory server** to recall a lot from many conversations without deciding what to keep.
- **Take Wayslate** for decisions, rules and notes that must stay exact, readable and yours.
- **Both work together.** [The comparison in the README](https://github.com/RavenEibu/wayslate#how-wayslate-compares-to-agent-memory-servers-and-obsidian-mcp) has six points side by side.

## A team or a company

Everyone keeps the AI they like. The team shares one set of rules and one record per task, each person works on their own branch, and a person approves what changes for everybody.

- **Start here:** [Working with a team](team-mode.md).
- **Deciding for an organization?** [Wayslate for companies](../enterprise.html) covers data, licensing and what to check before a pilot.

## Two choices that fit any setup

Whatever your row, you also choose a **size** (Lite or Full) and a **way to run it** (without commands in a chat, or with commands, portable or installed). [One table compares them](quickstart.md#choose-a-size-and-a-way-to-run-it), and you can change your mind later.

**Still not sure?** Start with one AI in a web chat. It takes a few minutes, and the same folder works with everything else on this page.
