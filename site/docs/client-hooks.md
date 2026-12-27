# Connect your AI client

> Optional hooks remind the model of your rules and guard risky steps. What works with each client, how to install it and how to check it.

- **For:** People who use Antigravity, Claude Code, Codex, Gemini CLI or pi.
- **You get:** Rules that come back by themselves, and a way to check that they do.
- **You need:** A terminal, and `wayslate` or `wayslate.pyz`.

HTML page: `client-hooks.html`

**In plain words: what is a hook?**

A hook is a command that your AI client runs by itself at a fixed moment, such as before it uses a tool. Wayslate has five. They remind the model of your rules and stop some mistakes, which helps most with small models and long chats.

Hooks are optional. Without them, your files, [copied rules](learning.md) and [MCP](mcp-integration.md) keep working.

## What works with your client

| Client | Hooks | How to connect it |
| --- | --- | --- |
| **Antigravity** | Verified with CLI 1.6.4 on Linux. Four hooks, without `reload-compact` | `--client antigravity` or `agy`. Writes the `"wayslate"` key in `~/.gemini/config/hooks.json` and keeps your other named hooks untouched. |
| **Claude Code** | Verified | `--client claude` or `claude-code`. Writes `~/.claude/settings.json`, or the one in `CLAUDE_CONFIG_DIR` if you set that variable. |
| **Codex** | Verified. [Approve them in Codex](client-hooks.md#codex-approve-the-hooks) too | `--client codex`. Writes `hooks.json` in `$CODEX_HOME` or `~/.codex`. |
| **Gemini CLI** | Verified with 0.74.1 on Linux. Four hooks, without `reload-compact` | `--client gemini-cli`. Writes `~/.gemini/settings.json`, or the one below `GEMINI_CLI_HOME` if you set that variable. Its model reads the text of a hook as information, so also run `wayslate sync --rules`. |
| **pi** | Verified on Linux with pi 1.7.0 and 1.11.0. An extension you copy yourself | No `--client pi`. See [pi](client-hooks.md#pi). |
| Copilot, OpenCode, Windsurf | None | `wayslate sync --rules`, [MCP](mcp-integration.md) or both. |
| Cursor, Zed and other MCP clients | None | [MCP](mcp-integration.md). |

**Verified** means that the hooks ran inside the real program on Linux, that the rules, the cards and the review reached the model, and that the tool guard stopped a protected write: Antigravity CLI 1.6.4, Claude Code 2.1.358, Codex 0.179.0 and Gemini CLI 0.74.1 without a screen, and pi 1.7.0 and 1.11.0. Clients change often. After an update, ask for the first rule of your workspace in a new session. Use `--config FILE` if your client keeps its settings somewhere else.

## The five hooks

| Hook | What it does | What it needs |
| --- | --- | --- |
| `tool-guard` | Before a tool runs, refuses edits to the approval folder, Git's own files, client settings and your [protected repositories](gates.md#protected-repositories). | `--root` and `--state` |
| `prompt-cards` | When you send a request, shows the short rules whose topics appear in it. | A `rules/cards.toml` file |
| `reload-start` | When a session starts, resumes or is cleared, tells the model to read `AI_BOOTSTRAP.md` first, and hands it the core rules, the project's rules, yours and a short `CONTEXT.md`. You do not have to ask. | Nothing else |
| `reload-compact` | Does the same after a long chat is compacted, which is when rules tend to get lost. Antigravity and Gemini CLI have no compaction hook event; both send `GEMINI.md` with every request instead. | Nothing else |
| `draft-review` | Holds a reply that contains one of your forbidden terms, a card number or a literal secret, at most once per turn, and never prints it. | Nothing for cards and secrets. `deny_terms` in your [controls](configuration.md#4-model-controls-and-commit_format) for your own terms |

A hook without its data does nothing: no cards file means no cards. The core rules are never cut, and your own rules fill the space left by the client's limit, newest first. In a code repository with a [companion folder](configuration.md#1-contexttoml-project-routing), the hooks use the rules, cards and controls of that folder. When the rules changed since your last session, `reload-start` also names the files and asks the model to tell you. Hooks run with Python alone and use no network and no model.

## Install

Run this in your own terminal. Inside an agent session, `install` and `remove` are refused and only `--dry-run` works, so that an agent does not connect or disconnect its own hooks.

`wayslate connect --all --dry-run` previews the hooks together with skills, rules and the MCP server, for every client on this computer. The commands below are for the hooks alone.

If you moved your Wayslate home, the install writes `--home PATH` into each hook, so your client does not need the variable `WAYSLATE_HOME`. The [MCP server](mcp-integration.md#connect-a-desktop-client) still does. Wayslate `0.25` and older refuse every prompt at that option, so upgrade each copy that shares these settings first.

```text
# Shows the exact change and writes nothing
wayslate hooks install --client claude --dry-run

# Asks before it writes
wayslate hooks install --client claude

wayslate hooks status --client claude
```

- **Nothing installed?** Use the single file: `python3 wayslate.pyz hooks install --client claude --dry-run`. The hooks then start that same file. `--portable PATH` names another copy. The install writes its full path, because these settings apply to all your projects. Leave the file there: when it is gone, your client refuses every prompt until you put it back or remove the hooks.
- **Every client at once?** `--client all` stands for all clients on this computer that run hooks. It works with `install`, `uninstall` and `remove`.
- **Only some hooks?** Repeat `--only`, for example `--only prompt-cards --only reload-compact`. Each install replaces the Wayslate hooks already in the file, so name every one you want.
- **Your other hooks stay.** A settings file with an unusual layout is left alone unless you add `--reformat`.

### Add the tool guard

The guard needs the project to protect and a folder for your approvals. Keep that folder outside the project. Without both options, the other four hooks are installed.

```text
wayslate hooks install --client claude --root ~/my-project --state ~/gate-state --dry-run
```

**The guard is a convenience layer, not a boundary**

It reads each tool call as text. An agent can write a command in a way that it misses, and it cannot see inside a program that the command runs. Keep the operating system's permissions as the real control.

The installed guard does not check commit messages. To check their format, see [commit and branch formats](gates.md#commit-and-branch-formats).

### Start with four rule cards

The starter [`templates/cards.toml`](https://github.com/RavenEibu/wayslate/blob/main/templates/cards.toml) covers four frequent mistakes of small models: writing card numbers or secrets, inventing values, duplicating sections in `CONTEXT.md`, and recording one-off tasks as procedures. Save it as `rules/cards.toml` in a workspace, or in your Wayslate home for every project. Then try it:

```text
wayslate rules card --query "update the budget"
```

## Codex: approve the hooks

Codex runs a new hook only after you approve it in Codex itself. Start Codex after the install and review what it shows you. Until then the hooks do not run, even if `hooks status` says `connected`: Wayslate checks the file and the command, and cannot see that decision.

## Copied is not connected

Having `wayslate.pyz` or the Wayslate files in a folder does not connect a client. `wayslate hooks status` tells the difference:

| State | Meaning | What to do |
| --- | --- | --- |
| `not-installed` | The client's settings have no Wayslate hooks. | Run the install. |
| `installed-but-launcher-missing` | The settings name a `wayslate` command or file that is not there, or a Python with an old version in its name, such as `python3.9`. Without the command, Claude Code and Codex work on with no guard. Without the file, every prompt is refused. | Restore it, or install again with the right path. `--python` names another Python. |
| `installed-but-outdated` | A hook runs, and its text reaches nobody. An install from `0.24.0` or earlier has this in Codex, where the rules do not come back after compaction, and in Gemini CLI, where no rule or card reaches the model. | Install again with the same options, and approve the hook in Codex. |
| `unreadable` | The settings file is not valid JSON, or its hooks have an unexpected layout. | Fix the file. The message names it. |
| `connected` | The settings and the command are in place. | In Codex, approve the hooks. |

`wayslate doctor . --home` reports the same for every client you connected with `hooks install`. Without `--home` it does not open your personal client files. It also warns when hooks read another Wayslate home than this one (`HOOKS_OTHER_HOME`), for example after you moved yours again. If that other home is gone, the guard refuses every call. Install the hooks again with the same options.

## Pick up work that was cut off

A crash, a restart or a quota can end a turn before the assistant updates `CONTEXT`. The work journal is an optional note of each turn, kept on your computer. It is off until you turn it on. The first command says what it keeps, and asks.

```text
wayslate journal on
wayslate journal
wayslate journal off
```

- **Who writes it:** `prompt-cards` notes that a turn started, and `draft-review` that it ended, so install both. The model spends no tokens on it. The pi extension writes the same notes.
- **What it keeps:** the time, the branch, the folder, and at most 240 characters of your request and of the reply. A text that could hold a secret, a card number or one of your forbidden terms is left out whole. `wayslate journal on --no-text` keeps no text.
- **Who can read it:** only your account on this computer. That includes every AI that runs as you, also a cloud one. A session's notes go 14 days after its last turn (`keep_days` in [config/journal.toml](configuration.md) takes 1 to 90), and `journal off` deletes them all.
- **In an answer:** `wayslate ask "QUESTION" --include-journal` adds matching notes below the evidence. [They are no evidence](learning.md#notes-of-past-work-are-no-evidence).
- **After a cut:** the next session in that folder is told. It checks the files first and asks you, because another session may still be working on the same thing.

The journal is a hint. It never replaces `CONTEXT`, and it does not prove that anything was saved. In a chat without commands, use the [`[LOG]` line](https://github.com/RavenEibu/wayslate/blob/main/START_WITH_AI.md#log-line) instead.

## Disconnect

```text
wayslate hooks remove --client claude --dry-run
wayslate hooks remove --client claude
```

This removes only what Wayslate added.

<a id="pi-unverified"></a>

## pi

**What we checked, and what we did not**

We ran this extension inside pi 1.7.0 and 1.11.0 on Linux, with a scripted model in place of a real one. The rules arrived at the start and again after `/compact`, a rule card appeared with its topic, the guard refused a protected file, also when Wayslate could not answer, and a reply with a forbidden word was written again, once. We have not tried it on Windows. pi changes often, so repeat the six checks of its guide after you update it.

pi loads extensions instead of a settings file with commands, so there is no `--client pi`. You copy `wayslate.js` to `~/.pi/agent/extensions/` yourself, and delete it to disconnect. It runs the cards, both reloads and the draft review, and the guard once you set its two folders. pi shows a reply while it is written, so the first version of a reviewed one stays on your screen. After an update of Wayslate, copy the file again.

**`wayslate hooks status` and `wayslate doctor` cannot see it**, so neither can tell you whether it works. The [pi guide](https://github.com/RavenEibu/wayslate/blob/main/clients/pi/README.md) has the setup and six checks to do by hand.

## Without hooks

- **Any client with a global rules file:** preview `wayslate sync --rules --dry-run`, then run it without `--dry-run`. It copies the core rules, your rules and the cards marked `always = true`, with one line that sends the model to `AI_BOOTSTRAP.md` in every folder that has one. See [which files it writes](learning.md#copy-your-rules-into-each-ai-client).
- **Any MCP client:** the `wayslate_rule_cards` tool returns the cards for a request. The model has to call it.
- **By hand:** `wayslate rules reload --event compact --limit 4000` prints the rules to paste after a compaction, and `wayslate rules review-draft --file draft.md` checks a text for your forbidden terms, card numbers and secrets.
