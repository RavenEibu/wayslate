# Wayslate CLI

Wayslate runs on Python 3.11 or later and uses the standard library only (zero third-party runtime dependencies). Git is optional for local or cloud-drive workflows and required for applying patches, skill proposals, or PR-reviewed team mode.

## Installation

```sh
# Recommended: isolated one-command install from PyPI (no cloning required)
pipx install wayslate          # or: uv tool install wayslate

# Editable install for developing on Wayslate itself inside a local checkout
pip install -e .

# Or run directly from a checkout without installing
./tools/bin/wayslate --help
```

With `tools/` on `PYTHONPATH`, the equivalent entry point is `python3 -m wayslate`.

## Get help in plain words (`wayslate help`)

| Run | You get |
|---|---|
| `wayslate help` | A one-page guide by task |
| `wayslate help TOPIC` | One topic: `start`, `rules`, `skills`, `rag`, `lite`, `portable`, `mcp`, `autonomy` or `all` |
| `wayslate help COMMAND` | Every option of one command, such as `wayslate help check` or `wayslate help rules add` |

Help reads and writes nothing in your home. An unknown topic exits 2 and lists the valid ones.

## Which profile do I need?

All of them use the same file format, so moving up keeps your files. There are two independent choices: the **size**
(Lite or Full, which follows the project and your model's window) and **how you run it** (without commands or with
commands). Can your AI run commands where your files are? If not, use Wayslate **without commands**: paste a prompt in
a chat, and the AI works from the rules and the files. If it can, use it **with commands**: portable or installed. Both
have the same commands and need Python 3.11 or newer, on your computer or on a cloud machine. Portable is the single
file `wayslate.pyz`: no install, no network, no local AI. `[model] context_tokens` plus `wayslate doctor` tells you
whether the first read fits your window.

| Size | Without commands (in a chat) | With commands: portable (`wayslate.pyz`) | With commands: installed (`wayslate`) |
|---|---|---|---|
| **Lite**<br>Small personal projects and small local models (tested from 4B up, not recommended at 1B) | Paste the [Lite Web prompt](../START_WITH_AI.md#lite-web-prompt), one text of at most 2,500 bytes | `python3 wayslate.pyz start DIR --profile lite` | `wayslate start DIR --profile lite` |
| **Full**<br>Several projects, teams, MCP, storage connectors and rollouts | Paste the [Full Web prompt](../START_WITH_AI.md#full-web-prompt-recommended), which opens three files, at most 32,000 bytes | `python3 wayslate.pyz start DIR` | `wayslate start DIR` |

The two prompts need no file and no command. See [Lite profile](#lite-profile) for what each size creates and how to
upgrade.

<a id="command-overview-37-commands"></a>

## Command overview (42 commands)

| Group | Commands |
|---|---|
| **Everyday (8)** | `start`, `ask`, `learn`, `apply`, `check`, `skills`, `goal`, `mcp` |
| **Setup, safeguards & team (23)** | `upgrade`, `rollout`, `rules`, `connect`, `sync`, `index`, `init-home`, `init`, `lang`, `review`, `reflect`, `where`, `gate`, `pr-check`, `hooks`, `journal`, `fleet`, `team-status`, `route`, `slice`, `quota`, `doctor`, `selfcheck` |
| **Governance (`gov` + 10 subcommands)** | `gov` groups `plan`, `thread`, `handoff-check`, `preflight`, `onboard`, `privacy-check`, `discover`, `clean`, `replay`, and `route-log`. Each also runs directly. |

### Find a command by task

| I want to... | Run |
|---|---|
| Set up a project, or adopt a chat workspace | `wayslate start DIR` |
| Set up the smallest workspace, for one person | `wayslate start DIR --profile lite` |
| Get help by task | `wayslate help` |
| See the rules in force | `wayslate rules list` |
| Save a rule I approved | `wayslate rules add "RULE" --workspace DIR` or `--global` |
| Retire a rule, also in the copies | `wayslate rules remove "RULE" --workspace DIR` or `--global` |
| Give my rules to a chat that reads no file | `wayslate rules export --for "NAME OF THE CHAT"` |
| See which copies of my rules are old | `wayslate rules copies` |
| Keep a lesson for later review | `wayslate learn SLUG -m "TEXT"` |
| Apply a reviewed patch without touching client folders | `wayslate apply PATCH --no-sync` |
| Connect my AI clients: skills, rules, MCP server and hooks | `wayslate connect --all --dry-run`, then without `--dry-run`. [What it does](#connect-your-ai-clients-wayslate-connect) |
| Copy my rules into installed clients | `wayslate start` offers it. Later: `wayslate sync --rules --dry-run`, then without `--dry-run` |
| See or change what runs on its own | `wayslate rules list`, then [edit `config/autonomy.toml`](#choose-what-runs-on-its-own) |
| Turn pending lessons into a proposal | `wayslate reflect`, then [`wayslate reflect --make-patch`](#from-lessons-to-a-proposal-wayslate-reflect) |
| Record a review decision from a script | `wayslate review decide ID DECISION --reason "TEXT" --yes` |
| Ask my files and get citations | `wayslate ask "QUESTION"` |
| Ask only about files that changed lately | `wayslate ask "QUESTION" --since 7d` |
| Check that a workspace is healthy | `wayslate check DIR` |
| Remind an AI client of the rules, or guard its tools | `wayslate hooks install --client claude --dry-run` |
| Check a commit for card numbers, keys and terms I must not publish | `wayslate rules scan-output --staged` |
| See which lines of my rules a change edits, before it merges | `wayslate pr-check --base origin/main`. It can also be [a check on GitHub or GitLab](#rule-changes-in-a-pull-request) |
| Pick up work that a crash, a restart or a quota cut off | `wayslate journal`, after [`wayslate journal on`](#work-journal) |
| Balance multi-agent tasks across 5-hour and weekly account quotas | `wayslate quota status` and `wayslate quota pick --type impl-scoped --risk low` |
| Check that my copy of Wayslate works on this computer | `wayslate selfcheck` |

Use `team-status --include-remote --remote NAME` to compare local and remote-tracking branches, including divergent namesakes. To write a receipt, check out the matching user branch and increase `--epoch` when changing a previous receipt.

## Connect your AI clients (`wayslate connect`)

```sh
wayslate connect --all --dry-run     # every file that would change. Nothing is written
wayslate connect --all               # the same table, one question, then every step
wayslate connect --status            # what is connected now
wayslate connect --all --disconnect  # takes it all out again
```

It runs the steps of `sync`, `sync --rules`, `mcp --install` and `hooks install` for the clients on this computer, and of
`journal on` with `--journal`. `--client NAME` limits it to one client, by any of its names, and can be repeated.
`--no-hooks`, `--no-mcp` and `--no-rules` leave a step out. A client that `config/providers.toml` turns off gets nothing. A script
needs `--yes` with `--all` or `--client NAME`, after a person saw the preview.

- **Again and again.** A second run changes only what is missing. An entry of the server that works stays as it is, also one
  with `--read-only` or one that calls another computer. The tool guard and its folders stay in the hooks.
- **A server elsewhere.** `--url https://NAME/mcp --token-env VAR` connects the clients to it, and works without a Wayslate home
  on this computer. The file gets the name of the variable, never the token. An address with a token in it is refused.
- **Nothing installed.** `--portable PATH` starts the hooks and the server from that `wayslate.pyz`.
- **In an agent session,** the hooks are left out and reported, because only you connect or disconnect them. Everything else goes on.
- **One file with a mistake** is named and stops no other. The command then ends with 1.

## Run Wayslate as an MCP server (`wayslate mcp`)

Connect any MCP client (Antigravity, Claude, Codex, Cursor, Gemini CLI, Open WebUI, OpenCode, VS Code with Copilot, Windsurf, Zed) directly to Wayslate's deterministic tools (`wayslate_ask`, `wayslate_ask_check`, `wayslate_slice`, `wayslate_route`, `wayslate_check`, `wayslate_doctor`, `wayslate_skills_list`, `wayslate_skill_read`, `wayslate_learn`, `wayslate_rules_list`, `wayslate_rule_cards`, `wayslate_review_list`, `wayslate_journal`, `wayslate_reflect`, `wayslate_replay`, `wayslate_where`, `wayslate_fleet`, `wayslate_team_status`, `wayslate_quota`) and canonical resources (`wayslate://core/*`, `wayslate://skills/*`, `wayslate://home/rules/user.md`):

```sh
# Local stdio transport (default for desktop and IDE MCP clients)
wayslate mcp

# Alternatively, use HTTP after setting WAYSLATE_MCP_TOKEN in the server environment
wayslate mcp --http 127.0.0.1:8765 --token-env WAYSLATE_MCP_TOKEN
```

`wayslate mcp --install CLIENT` writes the entry into the file of one client, and `--install all` into every client on this machine. [`wayslate connect`](#connect-your-ai-clients-wayslate-connect) does it together with skills, rules and hooks. To connect a client to a server that already runs somewhere else, use `wayslate mcp --install CLIENT --url https://NAME/mcp --token-env WAYSLATE_MCP_TOKEN`. It writes the name of the variable and never the token. A client that cannot do that is refused, or skipped with `all`.

Several clients can ask one HTTP server at the same time. Each question ranks its own copy of the index in memory, so searching holds no lock and SQLite needs no write-ahead log. After an edit, one request refreshes the index. The others wait up to 5 seconds and then answer from the last version, marked `STALE`. Every answer has its own Pack-ID, and `wayslate_ask_check` takes it as `pack_id`. `project` or `workspace` limits `wayslate_ask` to one project, `since` to recent files, and `include_journal` adds work notes that no check accepts as evidence.

**If you moved your Wayslate home,** the client has to start the server with the same `WAYSLATE_HOME`. An entry has no option for it, unlike the hooks, so a server without the variable reads `~/.wayslate`.

To use it from your other devices, keep that address and put an encrypted private network in front of it. [Remote MCP over Tailscale, ZeroTier or a LAN](../site/docs/mcp-integration.md#reach-your-files-from-other-devices) has the steps.

To configure stdio, preview `wayslate mcp --install vscode --dry-run` from the project, review the destination and repeat without `--dry-run` to write the entry. The preview shows only the Wayslate entry. Use `--uninstall vscode` to remove the entry. An install run from `wayslate.pyz` writes an entry that starts that same file. See `wayslate mcp --help` for client names, executable and config path overrides. The entry goes to the folder that the client itself uses, so `CLAUDE_CONFIG_DIR`, `CODEX_HOME`, `GEMINI_CLI_HOME` and, for OpenCode, `XDG_CONFIG_HOME` count. Before `0.26.0`, the entry for OpenCode always went to `~/.config/opencode`. If one is still there, the install says so and prints the command that removes it.

`--read-only` refuses every write, including lessons, notes in the journal, quota reservations/cooldowns/snapshots, pack receipts and index creation. `--shared-only` serves only the kit and shared roots, without personal rules, private roots, the inbox, home diagnostics or host details. It leaves 7 of the 19 tools: `wayslate_ask`, `wayslate_ask_check`, `wayslate_slice`, `wayslate_skills_list`, `wayslate_skill_read`, `wayslate_rules_list` and `wayslate_replay`. The other twelve read your private home, or report on every file and branch of a repository, including what a shared root excludes. Both flags apply to every tool and resource, and an install accepts them too. The server refreshes the index before each answer. `--no-auto-update` turns that off, and `--read-only` implies it. For a model with a small window, `--profile lite` offers only `wayslate_ask`, `wayslate_ask_check`, `wayslate_slice`, `wayslate_rules_list` and `wayslate_learn`.

Three more flags go with `--http`:

- `--allow-host NAME` accepts requests for that host name, such as the name of the server on your network. Without it, a name other than the address you gave and the loopback names gets a 403. Repeat the flag for another one. `--allow-host "*.ts.net"` accepts every name below that domain, which needs two labels or more. When the server refuses a name, it says so on its own standard error, with the flag to add.
- `--allow-origin ORIGIN` accepts requests with that `Origin` header. It only filters. The server does not answer the preflight request of a browser, so a web page cannot use it.
- `--allow-unauthenticated` lets the server listen beyond this computer without a token. Everyone who reaches it can then use its tools. Prefer `--token-env`.

The server may read its working directory, the Wayslate home, the kit and your configured roots. It ignores the working directory when that is your home folder or a folder above it, such as `/`, where desktop apps often start servers. Start it in a project, register the project with `wayslate start`, or list other folders in `WAYSLATE_MCP_ALLOWED_ROOTS`.

**Restart the server after you upgrade Wayslate.** A running server picks up edited files on its own, but it keeps the old code until your AI app or the HTTP process starts it again.

## Run from a single portable file (`wayslate.pyz`)

For machines without `pipx` or `uv`, such as a cloud machine, a Python sandbox or an air-gapped server, [download the zero-dependency zipapp](https://github.com/RavenEibu/wayslate/releases/latest/download/wayslate.pyz) or build it:

```sh
python3 tools/build_zipapp.py --output dist/wayslate.pyz
python3 dist/wayslate.pyz replay
python3 dist/wayslate.pyz start ~/my-project
python3 dist/wayslate.pyz mcp
```

The file needs its rules, skills and checkers on disk, so its first run extracts them into a private cache folder named after the file's SHA-256 digest: `wayslate-zipapp/` in `$XDG_CACHE_HOME`, `%LOCALAPPDATA%` or `~/.cache`, or in the temporary folder when none of them can be written. Every later run compares that copy with the archive before using it. This happens with every command, including `--read-only` ones. Nothing is written to your workspace, and you can delete the folder at any time.

### On a cloud machine or a fresh clone

A coding agent with a cloud machine and a copy of your repository can run the commands in this guide, in Full or in Lite, if the machine has Python 3.11 or newer. A chat that only reads your files cannot, even if you import the repository. To find out, ask the AI to run `python3 --version` and show the output, or to say that it cannot.

**Run `start` first on every new machine.** It has no Wayslate home yet, and if you clone only the code, your personal rules and your context do not come with it. In this order:

1. **Bring the context, not only the code.** A code project keeps its context in a separate `<project>-context` folder by default. Clone both side by side, or set the project up with `--case single`, which keeps the context inside the code repository. With the code alone, `start` creates a second, empty context in that same place, and warns you about it.
2. **Bring your personal rules, if you want them there.** They stay on your computer, in `~/.wayslate/rules/user.md`. To use them elsewhere, keep your Wayslate home in a private repository, clone it there and point `WAYSLATE_HOME` to the clone. Whoever can read that machine can read your home.
3. **Run `start` before any other command.** [Download `wayslate.pyz`](https://github.com/RavenEibu/wayslate/releases/latest/download/wayslate.pyz) there and run this in your project:

   ```sh
   python3 wayslate.pyz start . --yes --no-sync
   ```

   `--yes` accepts every default, and `--no-sync` leaves the folders of AI clients alone. With a home from another computer, `start` names each project folder that is missing here and skips it. Until you run it, `ask` stops and says that nothing is set up here, and `check` answers `NO_CONTEXT`. `init-home` is not enough, because it does not add the project. An AI can invent a result, so look for `WAYSLATE_CHECK=PASS` in the output and for the files themselves.
4. **Some steps are only yours.** Inside an agent session Wayslate refuses `hooks install`, `hooks remove` and `gate approve`. Run them in your own terminal.

Commit and push the changes to your context and rules before the machine goes away.

This section names no product, because they differ and change. The [notes behind it](history/variants-clarity-plan.md#providers) list what the official pages of four coding agents and three chats said on 2026-12-24.

## Start in one command (`wayslate start`)

New users only need one command:

```sh
wayslate start ~/my-project
```

`wayslate start [REPO]` opens with a short menu, suggests the entry that fits the folder, and asks for your name, solo or team, and an optional goal of one line. When the context gets a folder of its own, it also offers a local `AGENTS.md` that points there and that Git ignores. Then it shows what it will write and waits for a yes. After that it runs `init-home`, `sync`, `init`, knowledge-root registration, `index build`, and `check` in one pass. At the end it previews the copy of your rules into each installed client's global file and asks, with yes as the default. The MCP server and the hooks come with [`wayslate connect`](#connect-your-ai-clients-wayslate-connect). `--yes` and runs without a terminal take that default. `--no-sync-rules` skips the copy, and `--no-sync` leaves client folders alone entirely. From a subfolder such as `src/`, it sets up the project that contains it. It refuses your home folder and the Wayslate home itself, because neither is a project. When the folder of another registered root is missing, `start` names it in a warning and goes on. Solo workspaces use a lean default (`AI_BOOTSTRAP.md`, `RULES.md`, `context.md` or adopted `CONTEXT.md`, `CONTEXT.toml`, `README.md`, and thin provider adapters); pass `--full` (or `--mode team`) to also scaffold `deployment.json` and `templates/*.md`, or `--minimal` to keep team mode lean. Team mode is always recorded in `CONTEXT.toml`, so rules go through review. A `--mode` that contradicts the workspace stops the command.

### What you can set up

| Menu | What you set up | In short | Option |
|---|---|---|---|
| 1 | A project that I already have | Its context goes into a folder of its own. The project gets no new files. | `--case project` |
| 2 | Several projects that share one context | One folder for the context, linked to each project. | `--case several` |
| 3 | Everything in one folder | For something personal and private, or to keep the context inside a project on purpose. | `--case single` |
| 4 | Join a context that already exists | One from another computer or from your team. Clone or copy it to this computer first. | `--case join` |

`start` looks at the folder to suggest one of them. It does not know languages, because no list of them would be complete: any file that is not a document, a picture, a sheet or a recording makes the folder a project. Hidden files count when Git tracks them and they are the content, as in a repository for dotfiles. Settings such as `.gitignore`, `.obsidian/` or `.vscode/` do not. The name of the project is the name of its folder, unless you pass `--name`.

| Your situation | Take | Why |
|---|---|---|
| Any project with code, configuration or designs, open source included | 1 | The history of the project stays clean, and your notes are not published with it. |
| A product in several repositories | 2 | One place for decisions that concern all of them. Each project finds it. |
| A team | 1 or 2, with `--mode team` | Everybody shares the context through Git. Your own rules stay in your Wayslate home on each computer, never in the shared context. |
| Personal notes, or one private project of your own | 3 | There is nothing to keep apart. |
| The context should live in the project, for contributors or in one commit with the code | 3 | It goes wherever the repository goes. If the repository is public, so are your notes and rules. |
| A second computer, or a team that has a context already | 4 | Clone the context first, next to the project. |

What happens at the edges:

| Situation | What `start` does |
|---|---|
| Wayslate is set up already | It says where the context is and which projects it has, asks nothing, and keeps every file. |
| An empty folder | Suggests 3. With 1 or 2, the folder becomes the context, and `start` asks where the project is. |
| A folder named `<project>-context` | It is a context. With `<project>` next to it, suggests 1 and that project. |
| Documents only | Suggests 3, and `--yes` takes it, because a separate context would leave the documents out of `ask`. |
| A folder that only collects other projects, without a repository of its own | Counts as documents. Take 2 for one context, or run `start` in each project. |
| The new context would lie in a repository with a remote | Warns that the notes and rules go there with the next push. Whether that repository is public, only you know. |
| No terminal | Never waits. It takes the options, or 1 for a project or an Obsidian vault and 3 for anything else. |
| It is cut off | A new folder appears complete or not at all. The same command finishes the rest. |

### Let an assistant set it up

An assistant asks you the same questions, and the program does the rest. The same answers always give the same files.

```sh
wayslate start ~/my-project --questions                                 # the cases and their questions, as JSON
wayslate start ~/my-project --case project --mode team --dry-run --json # what it would write
wayslate start ~/my-project --case project --mode team --yes --json     # write it
wayslate start ~/my-project --answers answers.json --json               # the same, with the answers in a file
```

- `--questions` and `--dry-run` write nothing, not even your Wayslate home.
- `answers.json` holds one object, for example `{"case": "several", "projects": ["../web"], "mode": "team"}`. Its keys are `case` and the question IDs. An option wins over the file, and `-` reads standard input. A relative path starts at the folder where the command runs, not at the file.
- With `--json`, standard output is one object with a `status`: `PREVIEW`, `READY`, `MISSING_ANSWERS`, `CHECK_FAILED` or `ERROR`. `--questions` answers `NEW` or `CONFIGURED`.
- When a case needs a folder that nobody named, `start` stops with exit code 2, `MISSING_ANSWERS` and the option for each one. It guesses nothing.
- `--layout companion` and `--layout inline` still work. They mean `--case project` and `--case single`.

### Lite profile

`wayslate start DIR --profile lite` (or `wayslate init DIR --name NAME --owner OWNER --profile lite`) creates four files: `AI_BOOTSTRAP.md` (at most 1,000 bytes), `RULES.md`, `CONTEXT.md` and `CONTEXT.toml` with `profile = "lite"`. It adds no README, adapters, templates or team files.

- `AI_BOOTSTRAP.md` opens with the two files to read and their order, because small models often stop at the first file. It also says `Never invent missing values.` and keeps `Seen once:` for procedures that repeat.
- All nine core rules and the approval step stay. Six skills start on their own: `epistemic-reconcile`, `learn`, `skill-forge`, `plan-change`, `diagnose` and `handoff`. Triggers you turned off in `config/autonomy.toml` are left off, and running `start` again applies later changes, including the wording of a newer release. Lines you added are kept.
- `wayslate ask` uses a 2048-byte evidence budget in a Lite workspace, and outside any workspace when every folder it searches is Lite. `--budget` and `--tokens` always win.
- It has no adapters, so something else points an AI client to these files: the `reload-start` [hook](#reloading-rules-after-compaction), or the line that `wayslate sync --rules` writes into the client's global rules. With either one, you do not have to ask. With neither, say "Read AI_BOOTSTRAP.md" in a new chat, or add adapters with `wayslate init ... --profile lite --adapters core`.
- `wayslate start DIR --profile full` upgrades the same folder. `RULES.md` and `CONTEXT.md` are not changed, lines you added to `AI_BOOTSTRAP.md` are kept at its end, and the missing files are added. Without `--profile`, a workspace keeps the profile it has. A Full workspace cannot be turned into a Lite one.

### Upgrade a chat workspace

Run `wayslate start` on a folder created in a chat and it adopts what is there:

- `CONTEXT.md`, `RULES.md`, `SKILLS.md`, `PROPOSALS.md`, `Tasks/` and `Proposals/` keep their names and contents. `CONTEXT.md` remains the only state file, with no second `context.md`.
- It adds `CONTEXT.toml`, a `README.md` when missing, and the `AGENTS.md`, `CLAUDE.md` and `GEMINI.md` adapters. When `AI_BOOTSTRAP.md` lacks the entry points or the `MODE = READ_ONLY` line, it appends a short note.
- With `--profile lite`, an `AI_BOOTSTRAP.md` that still holds exactly the text of the Lite Web prompt is replaced by the short one (at most 1,000 bytes). If you or the chat added anything, it stays as it is and a note says so.
- Two spellings of the same file (`context.md` and `CONTEXT.md`) stop the command with `WORKSPACE_AMBIGUOUS`. Merge them into one and run it again. On Linux they are two different files: Full creates `context.md`, and Lite and chat workspaces use `CONTEXT.md`. Edit the one that exists and never create the other.
- The CLI reads Markdown files on disk. Export Google Docs or Notion pages to Markdown first.

### Companion workspaces for code repositories

An Obsidian vault (a folder with `.obsidian/`) gets a companion as well, also when it holds scripts. `start` writes nothing into
the vault, names it in the companion's `[[sources]]` with `role = "obsidian_vault"`, and registers it as a knowledge root, so
`ask` finds your notes from both folders. `--layout inline` puts the files into the vault instead. For a folder inside a vault,
`start` takes the whole vault, unless the folder is a project or a repository of its own, or you name it together with `--layout`
or `--context-repo`.

When `REPO` holds [a project](#what-you-can-set-up) in any language, `wayslate start` defaults to creating a separate companion `<project>-context` workspace linked via `[[sources]]` in `CONTEXT.toml` and recorded privately in `$WAYSLATE_HOME/.wayslate-state/companions.toml` so `check`, `doctor`, `route`, `ask`, and `rules` resolve it automatically from the code repo (including subdirectories and linked worktrees) while keeping code history clean. Pass `--link-code-pointer` to opt into a Git-excluded local `AGENTS.md` pointer inside the code repository. `--context-repo PATH` puts the context somewhere else, and `--project-repo PATH` links another project to it. For one that exists already, run `wayslate start OTHER --case join --context-repo PATH`. For non-interactive use, see [Let an assistant set it up](#let-an-assistant-set-it-up).

The hooks work there too. In the code repository they hand over the companion's rules and cards and name its `AI_BOOTSTRAP.md`, and the tool guard and the draft review apply the `[controls]` of its `CONTEXT.toml`. `gate message`, `gate branch` and `pr-check` read its `[commit_format]` and `[pr_check]`. Before `0.25.0` all of them looked only at the code folder.

The code repository can also have a `CONTEXT.toml` of its own that holds only these three tables. A check on the forge needs `[pr_check]` there, because it does not see the companion. The `[controls]` and `[pr_check]` of both files add up, and a `[commit_format]` in the code repository goes first. Such a file does not cut the repository off from its companion. One that lists projects does, because then the code folder is a workspace of its own.

If the companion folder was moved or deleted, `ask` and `rules add` stop and explain how to recover, so an answer never comes from other projects by accident. `check` and `rules list` continue with the code folder and print a warning. Nobody can tell then what the missing folder protects, so nothing that protects switches off: the tool guard lets only reads pass, the draft review holds a reply once with the reason, the journal keeps no text, and `rules scan-output`, `rules controls`, `gate message` and `pr-check` stop. Restore the folder, register another one with `wayslate start CODE --context-repo PATH`, or delete its line in `.wayslate-state/companions.toml` of your Wayslate home. `ask --shared` still works, because it never uses the companion.

New search roots created by `start` are private to your OS login in solo mode and shared with `--mode team`. Existing entries keep their visibility. Review `config/knowledge.toml` before exporting results. In companion mode only the context directory is registered by this step. The source link alone does not index the code repository.

## Initialize and configure a home

Set `WAYSLATE_HOME` to the directory that holds your context. The default is `~/.wayslate`.

```sh
export WAYSLATE_HOME="$HOME/context"
wayslate init-home
git -C "$WAYSLATE_HOME" status --short
```

When Git is available, `init-home` attempts to initialize the home as its own worktree and commit newly created files. Check warnings before applying proposals.

`init-home` creates `rules/`, `skills/`, `catalog/`, `learning/inbox/`, `learning/applied/`, `learning/proposals/`, `learning/decisions/`, and the starter configuration below, and seeds `rules/core.md`, `rules/user.md`, `rules/AGENTS.md`, skills, the catalog, and `library.md` from the kit (pass `--no-seed` to skip seeding). It preserves existing files so your `rules/user.md` and custom skills are never overwritten. The starter `.gitignore` excludes local locks, goal state, and the derived index under `.wayslate-state/`. Add that entry to your ignore rules if you already have a `.gitignore`.

## Attach Wayslate to a project repository

`wayslate init REPO --name NAME --owner OWNER [--language TAG] [--entry FILE ...]` writes `AI_BOOTSTRAP.md`, `RULES.md`, `README.md`, thin provider adapters (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`), `CONTEXT.toml` and `context.md` into a project repository without overwriting existing files. Pass `--full` or `--mode team` to add `deployment.json` and starter `templates/`.

```sh
wayslate init /path/to/my-project --name "My Project" --owner "Sam" --language auto
```

Use `--adapters all` to add Copilot, Cursor and Windsurf adapters, or name a subset such as `--adapters cursor,copilot`. The core adapters remain. A name that Wayslate does not know stops the command before it writes anything.

`CLAUDE.md` and `GEMINI.md` import `AI_BOOTSTRAP.md`, so those clients load its text by themselves when a session starts. `AGENTS.md` has no import and asks the model to read it. An adapter that exists already is not changed: to get the import in a `GEMINI.md` from an earlier release, add the line `@./AI_BOOTSTRAP.md` to it.

Set each user's language in `config/humans.toml`. Use a BCP 47 tag or `auto`, which means to reply in the user's language.

```toml
[default]
language = "auto"

[humans.sam]
name = "Sam"
language = "es-AR"
```

`wayslate lang [--human LOGIN] [--json]` resolves the explicit login, then `WAYSLATE_HUMAN`, then legacy `AGENT_HUMAN`, then the OS login. It uses the user's language, the configured default, or `auto`, in that order. A value of the wrong type in `humans.toml` is an error that names the table. JSON includes the login, display name, and language. Names can use any script. See [Who is working](i18n.md#who-is-working-wayslate_human).

Wayslate detects installed clients by their configuration directory and never creates one for a client you do not have. A `[providers.<name>]` table in `config/providers.toml` configures a client explicitly, including one that was not detected. Set `skills_dir`, `rules_file` or `session_log_dirs` to override a default, or `enabled = false` to opt out. Paths support `~` and environment variables. Relative paths are based on the Wayslate home. Custom providers need a `skills_dir`, a `rules_file` or both.

| Provider | Default skill directory | Global rules file (`sync --rules`) | Default session logs |
|---|---|---|---|
| `claude` | `${CLAUDE_CONFIG_DIR}/skills` or `~/.claude/skills` | `CLAUDE.md` in the same folder | `projects` in the same folder |
| `codex` | `${CODEX_HOME}/skills` or `~/.codex/skills` | `AGENTS.md` in the same Codex home | `${CODEX_HOME}/sessions` or `~/.codex/sessions` |
| `gemini-cli` | `${GEMINI_CLI_HOME}/.gemini/skills` or `~/.gemini/skills` | `GEMINI.md` in the same `.gemini` folder | None |
| `antigravity` | `~/.gemini/config/skills` | `~/.gemini/GEMINI.md` | None |
| `cursor` | `~/.cursor/skills` | None (set user rules in Cursor) | None |
| `windsurf` | `~/.codeium/windsurf/skills` | `~/.codeium/windsurf/memories/global_rules.md` | None |
| `opencode` | `${XDG_CONFIG_HOME}/opencode/skills` or `~/.config/opencode/skills` | `AGENTS.md` in the same `opencode` folder | None |
| `copilot` | `${COPILOT_HOME}/skills` or `~/.copilot/skills` | `copilot-instructions.md` in the same folder | None |
| `amp`, `cline`, `continue`, `crush`, `devin`, `factory`, `goose`, `junie`, `kilo`, `kiro`, `pi`, `qwen`, `roo`, `warp`, `zed` | None | [One file for each](every-ai.md#1-and-2-in-a-file) | None |

`hooks`, `mcp` and `sync` read these names and folders from one table, so they agree on where a client is. `claude` and `claude-code` name the same client in all of them, also as `[providers.claude-code]`.

`[providers.gemini]` and `--only gemini` still work and stand for both `gemini-cli` and `antigravity`. Its `enabled = false` disables both unless one of them has its own `enabled = true`. After linking Antigravity's current directory, sync removes the Wayslate links that older releases left in `~/.gemini/antigravity-cli/skills`.

```toml
[providers.codex]
skills_dir = "~/agents/codex/skills"
session_log_dirs = ["~/agents/codex/sessions"]

[providers.antigravity]
enabled = false
```

## Choose what runs on its own

Twelve skills start without being asked when their moment comes, for example `diagnose` for a bug or `learn` after a correction. They only draft: changing a rule, a skill or a shared file always needs your yes.

`wayslate rules list` ends with the triggers that are on and a line with the ones you turned off. To turn some off, edit `config/autonomy.toml` in your Wayslate home:

```toml
[autonomy]
disabled_triggers = ["agent-retro", "audit"]
```

- The same `[autonomy]` table in one workspace's `CONTEXT.toml` applies to that workspace only. The two lists add up.
- To turn off the five learning skills together (`epistemic-reconcile`, `learn`, `skill-forge`, `improve`, `agent-retro`), write `auto_triggers = false` under `[learning]`.
- Then refresh the copies: `wayslate sync --rules` for client files, and `wayslate start DIR` for a Lite workspace.
  A client's rules file that is a symbolic link (a dotfiles repository, say) is shown with the real file it leads to and skipped; `wayslate sync --rules --follow-links` writes the block into that real file after you read it with `--dry-run`, and the link stays in place.
- You can still ask for any skill by name. The core rules, your own rules and your approval have no off switch. A file that cannot be read keeps every trigger on and prints a warning.

A [Lite workspace](#lite-profile) starts six of the twelve.

## Capture and apply changes

A correction becomes a standing rule in one of two ways. Both need a human yes.

| Path | Use it when | Commands |
|---|---|---|
| **Direct** | One short rule you already agree with | `rules add` |
| **Reviewed** | A lesson that needs thought, several lines, or a skill change | `learn`, then `reflect`, `reflect --make-patch` and `apply`. In a team, `review` before `apply` |

`sync --rules` also copies the core rules, the automatic triggers and your personal rules into the global file of each installed client. `wayslate start` offers the same copy.

- `wayslate learn SLUG [-m/--message TEXT] [--provider PROVIDER] [--task TYPE]` reads a Markdown lesson from standard input or `-m/--message`. With `-m`, standard input is never read, so the command returns even when an agent leaves a pipe open (text is normalized with a trailing newline to match stdin/MCP deduplication; prefer stdin/heredoc for multi-line or sensitive prose so text never enters shell history). An identical body in the inbox or applied lessons makes the command a no-op. Suspected secret values produce exit status 3 and input line numbers. SLUG becomes part of the file name: everything except `a` to `z` and digits turns into a hyphen, so a title in another script needs a short slug in Latin letters, while the lesson can be in any language. When the Git commit fails, for instance because a hook refuses it, the signing key is missing or another program holds `index.lock`, the lesson stays in the inbox and the warning gives the reason. Later lessons do not commit it, so commit it yourself once the cause is gone.
- `wayslate review list [--inbox]` lists nominated candidates (default JSON array); pass `--inbox` to view both nominated candidates and pending un-nominated lessons in `learning/inbox/` (`{"candidates": [...], "pending": [...]}`). `sha256` is computed from the lesson body each time. `"verified": false` means the body no longer matches the digest recorded at capture.
- `wayslate review decide ID DECISION --reason REASON [--patch PATCH] [--yes]` records a decision after it shows it and asks. Without a terminal it stops unless `--yes` is present. A script or agent passes `--yes` only after a person agreed to that exact decision. The record goes to standard output as JSON and the question to standard error, so the output is safe to parse.
- `wayslate apply PATCH` requires explicit confirmation. Non-interactive callers must provide `--yes`. Bind an approval with `wayslate review decide ID APPROVE_FOR_PROMOTION --patch PATCH --reason REASON` and verify it with `wayslate apply PATCH --candidate ID`. The patch digest must match the latest decision. The command accepts a path or a filename under `learning/proposals/`. It checks the patch against the home worktree and index, commits only the patch's own paths, and refreshes provider links and any rule copies you opted into (`--no-sync` skips both). It moves proposals from the home into `learning/applied/` in the same commit. Start with a clean index and clean tracked files. If the commit fails, the files, the proposal and its lessons return to where they were. A sync warning means the commit succeeded and links still need attention.
  - `wayslate reflect --make-patch` links the lessons behind a patch by itself. By hand, use a header line above the diff: `X-Wayslate-Lessons: FILENAME.md:SHA256, OTHER.md:SHA256`. Use the `sha256` from `review list --inbox` or the digest of the whole file. `--candidate` links its nominated lesson too. Linked lessons move from `learning/inbox/` to `learning/applied/` in the same commit. A lesson that is missing or changed since then stops the command before anything is applied. Patches without linked lessons, such as skill proposals, work as before.
- `wayslate sync [--only PROVIDER] [--dry-run]` links active directories that contain `SKILL.md`. It covers installed and configured clients, creates their skill directories when needed, and prunes only dangling links whose resolved targets are direct children of this home's `skills/`. When symlinks are unavailable, sync can create managed copies. Conflicting destinations are preserved. Preview disconnection with `wayslate sync --only codex --unsync --dry-run`.
- `wayslate sync --rules [--only PROVIDER] [--dry-run]` also copies the core rules, the automatic triggers and your approved `rules/user.md` into each client's global rules file. Clients load that file in any folder and after they compact a long chat. Without `--rules`, sync never adds a block to those files.
  - The copy sits between `<!-- wayslate:rules:begin -->` and `<!-- wayslate:rules:end -->`. Your own text, BOM, line endings and file mode are kept. The rules inside are capped at 16,000 bytes, or 5,000 for Windsurf, which reads less. The core rules and triggers always fit. When your own rules do not, the newest ones are kept whole and the copy says how many it shows, such as `Showing 12 of 30 user rules (newest kept)`.
  - A symbolic link is skipped with a warning that names the real file, unless you confirm in the terminal or add `--follow-links`. A block edited by hand or with duplicate markers is left unchanged, and the command exits 1. If `rules/user.md` holds a suspected secret, nothing is copied.
  - `--to FILE` keeps the same block in a file that you name, for a program that Wayslate does not know. Its folder has to exist, and it cannot be a settings file or lie inside the Wayslate home. A later `sync --rules` updates it like the others. `wayslate sync --rules --unsync --to FILE` takes it out again. [Every way to reach an AI](every-ai.md)
  - `.wayslate-state/sync-receipt.json` records which clients share each file. `wayslate sync --rules --unsync --only gemini-cli` keeps the block in `GEMINI.md` while `antigravity` still uses it. Without `--rules`, `--unsync` removes only skills.
- `wayslate rules list [--workspace DIR] [--global]` prints the project's `RULES.md`, your `rules/user.md` and `rules/core.md`, labeled by scope, then the automatic triggers that are on and off. `--global` omits the project.
- `wayslate rules add "RULE" (--workspace DIR | --global) [--yes]` saves one approved rule. It asks in the terminal. Without a terminal it needs `--yes`, which means the human already confirmed this exact rule. The check is the same for every client. A suspected secret exits 3, and a rule that is already there is a no-op.
  - `--workspace` resolves a registered companion `<project>-context` folder automatically, appends to `RULES.md`, refreshes an existing search index, and leaves the commit to you. In a team workspace (`GIT_REVIEWED_TEAM` in `deployment.json`, team metadata in `CONTEXT.toml`, or `.git/wayslate-team.toml`) it writes a proposal under `learning/proposals/` instead.
  - `--global` appends to `rules/user.md`, commits only that file, and refreshes the copies you opted into with `sync --rules`.
- `wayslate rules remove "RULE" (--workspace DIR | --global) [--yes]` retires one rule, a list item or a paragraph as `rules list` prints it, with every line that belongs to it. It shows the whole rule and asks, like `rules add`. `--global` commits `rules/user.md` and takes the rule out of the copies in files. It refuses a rule that stands there twice, and a team workspace, where the change goes through a review.
- `wayslate rules export [--for NAME] [--workspace DIR] [--limit CHARS] [--output FILE]` prints the core rules and yours as one text for a chat, a system prompt or an attachment. Only the text goes to standard output. `--for` notes which version you paste there, in `.wayslate-state/pasted-rules.json`, and remembers the limit and the project for the next time. The file holds names, dates and stamps, and no rules.
- `wayslate rules copies [--json] [--forget NAME]` says which copies hold your rules as they are now, in files and in chats. It exits 1 when one is old. [What the stamps mean](every-ai.md#is-a-copy-old)

```sh
wayslate learn document-checks --provider codex --task impl-scoped < lesson.md
wayslate apply review-notes.patch
wayslate sync --only codex --dry-run
wayslate rules add "Cite the source of every figure" --global
wayslate sync --rules --dry-run
wayslate rules remove "Cite the source of every figure" --global
```

### From lessons to a proposal (`wayslate reflect`)

`wayslate reflect` prints what a person or a model needs to turn lessons into a proposal, in at most `--budget` bytes (8192 by
default): the pending lessons by topic, each with its file and digest, and then recent journal notes and handoffs of this
project, model routing, skill use and the first words of the rules that exist. `--since` (30 days by default) limits the recent
work and never the lessons, and `--json` prints it as data. It only reads and asks no model. A text that could hold a secret or
one of your `deny_terms` is left out and counted, and so is a file that cannot be read. What had no room is counted too.

To build the proposal, copy the files that you want to change from your Wayslate home into an empty folder, at the same paths,
and edit the copies:

```sh
wayslate reflect --make-patch --lessons LESSON.md,OTHER.md --from-dir ~/draft --output index-rule.patch
wayslate apply index-rule.patch
```

- **It changes no rule and no skill.** It saves one new file in `learning/proposals/` and prints the command with which you review
  and apply it. In a team, those are `review nominate`, `review decide` and `apply --candidate`.
- **The lessons are linked with their digests,** so `apply` archives exactly those. Each one has to be in `learning/inbox/`.
- **What the folder does not have stays as it is.** In a clone of your home, a file that you deleted is deleted by the patch.
  Without a clone, a draft that would delete something is refused, such as one with a file named `skills`.
- **It refuses** a possible secret (exit 3), a file that is no text, a link, a name that is taken, a change to lessons,
  proposals or decisions, and a patch that does not apply.

An MCP client has the packet as `wayslate_reflect`. Building the patch stays in the terminal.

## Manage skills

- `wayslate skills list [--catalog]` lists active skills and optionally the [catalog](../modules/skills-learning/catalog/README.md).
- `wayslate skills usage [--days N]` counts skill use in recent JSONL session logs from the active clients: skill calls, slash commands and tool calls that read a `SKILL.md`. A skill that is only named, for example in a listing, a diff or a search result, is a mention. Mentions are shown apart and not counted. It selects files by modification time, so it can count older entries from recently updated logs. The counts are approximate. The report names every active client without logs (`not instrumented for <provider>`). Do not retire a skill because of a zero in that case.
- `wayslate skills activate CATALOG_PATH [--name NAME]` proposes copying a catalog skill to `skills/`. Reactivating from `catalog/retired/` proposes a move.
- `wayslate skills install DIRECTORY [--name NAME]` proposes importing a local directory containing `SKILL.md`. Review the source and any bundled scripts.
- `wayslate skills retire NAME` proposes moving an active skill to `catalog/retired/`.

Activation, installation and retirement write a patch to `learning/proposals/`. Review it and pass the printed filename to `wayslate apply` to change the skill directories.

```sh
wayslate skills list --catalog
wayslate skills activate mattpocock/engineering/code-review --name review-checklist
wayslate skills usage --days 30
```

## Verify a project goal

`wayslate goal set CONDITION --check COMMAND [--max N] [--timeout SECONDS]` registers a check in the current Git worktree or current directory. The check runs through the platform's shell from that project directory. The defaults are eight hook attempts and a 300-second timeout.

`wayslate goal check` runs the check and records its output and result. At the time limit it ends the command together with every process it started. It returns 0 on success, 1 when the check fails, and 2 if there is no goal. Use `wayslate goal status` to see the condition and last result and `wayslate goal clear` to remove the goal.

```sh
wayslate goal set "The CLI test suite passes" --check "python3 -m unittest discover -s tests"
wayslate goal check
wayslate goal status
```

Configure the provider's stop hook to run `wayslate goal stop-hook --format generic|antigravity|gemini-cli|claude|codex`, selecting one format (`agy` is an alias of `antigravity`). It reads a JSON event with an optional `cwd`. A failed check emits a reason with `"decision":"continue"` for Antigravity, `"decision":"deny"` for Gemini CLI, or `"decision":"block"` for Claude and Codex. The default, `generic`, answers `continue` to events that carry Antigravity's `terminationReason` and `block` to any other. Malformed events, unexpected errors, canceled sessions, satisfied goals, and exhausted goals return `{}` so the session can stop.

## Audit model routing

`wayslate route-log log` appends a JSON record to `learning/routing.jsonl`. `--model` uses `provider:model:level`. The choices for `--type` are `mechanical`, `explore`, `multimodal-web`, `impl-scoped`, `debug`, `impl-broad`, `design-risk`, and `review`. Use `low` or `high` for `--risk`, `yes` or `no` for `--first-try`, and `ok`, `oversized`, or `undersized` for `--verdict`. Optional `--instance`, `--quota-5h`, `--quota-7d`, `--rerouted-from`, `--settle-quota`, `--quota-bucket`, `--task-id`, `--escalation` and `--note` record quota context and the end of a reserved task. Use `wayslate route-log summary --by-instance` to break hit rates down by logical account.

```sh
wayslate route-log log --model codex:example:medium --type impl-scoped --risk low --first-try yes --verdict ok --instance codex:primary --quota-5h 42 --quota-7d 15 --settle-quota
wayslate route-log summary --days 14 --by-instance
```

## Adaptive multi-agent quota routing (`wayslate quota`)

`wayslate quota` ranks and allocates logical provider accounts across **5-hour session** and **7-day weekly** rolling quota windows using strictly documented, sanctioned sources (never reading credentials, cookies, or undocumented endpoints). Configuration lives in `$WAYSLATE_HOME/config/quota.toml` (schema: `contracts/quota.schema.json`; separate from `config/providers.toml`), and ephemeral runtime state lives outside Git in `$WAYSLATE_HOME/.wayslate-state/quota/`.

Use only accounts that each provider's terms let you use: several providers forbid sharing or pooling accounts between people. The documented sources are about where the numbers come from, not a permission to combine accounts.

- `wayslate quota status [--json] [--no-probe] [--bucket default|3p]` shows fused 5h and 7d usage, available 5h headroom above the protected 15% reserve, elapsed week %, weekly pace slack, reset times, the work recorded since the last reading, active cooldowns, and signal source per configured account.
- `wayslate quota pick --type TYPE --risk low|high [--size xs|small|medium|large|xl] [--files N] [--effort low|medium|high|xhigh] [--count N] [--exclude-provider P] [--current-instance I] [--instance I] [--model M] [--allow-reserve] [--reserve] [--escalate-ok] [--json]` allocates one task or a load-balanced parallel wave (`--count N`), enforces the protected 15% 5h reserve floor (`hard_5h_pct = 85%` unless `--allow-reserve`), maximizes weekly usage up to elapsed week % (and equalizes evenly when all accounts are over pace), captures unused/expiring 5h windows, defaults to minimum effort with auto-sizing (`--files` + risk + effort + model `cost_multiplier`), and gates model escalations (`escalate_needs_ok`) before reserving.
- `wayslate quota record`, `complete`, `cooldown`, `set`, `gc`, and `doctor` maintain the local sliding-window ledger, arm rate-limit cooldowns (with shared-checkout `limit-resume` warnings), calibrate manual snapshots per window, prune old events, and check the config, the state files and their PII and secret hygiene. `gc` never prunes what a configured window still counts, whatever `--days` says.

The newest reading of a window wins, whether a probe or `quota set` took it. Everything dispatched after that reading adds to it until the next reading or the reset. `complete` and `route-log --settle-quota` record that a task ended and do not lower the percentage: the work was spent, and the reading came before it. A reservation that never ran stays counted until the next reading, so run `quota set` with the real percentage to correct it sooner. When a probe does not answer, or with `--no-probe`, its last saved reading still counts. An account that T3 does not report is named in a warning and ranks after the measured ones. Give a reset as a time with its zone (`2026-01-31T14:00-03:00`) or as how long from now (`+2h30m`). `t3` and `usage_cmd` run only from an absolute folder of the `PATH`, never from the current one.

```sh
wayslate quota doctor
wayslate quota status
wayslate quota pick --type explore --risk low --count 4 --reserve --json
wayslate quota set claude:primary --used-5h 40 --reset-5h +2h30m --used-7d 55 --reset-7d +3d
wayslate quota cooldown --instance claude:primary --reset-at +3h --task-id task-123 --shared-checkout
```

An MCP client calls `status`, `pick`, `record`, `complete`, `cooldown` and `set` through `wayslate_quota` (withheld under `--shared-only`; limited to `status` and non-reserving `pick` under `--read-only`). `gc` and `doctor` are only commands. The client cannot choose the config, because it names programs to run (`usage_cmd`). Whoever starts the server can set `WAYSLATE_QUOTA_CONFIG`.

## Retrieve repository evidence

Use `wayslate ask "question"` to assemble a cited context pack and `wayslate ask --check answer.txt` to validate the answer. `ask` builds the index on first use and refreshes it before every question. `--since 7d` limits it to files that changed lately, and always keeps your standing rules. `wayslate index` has five actions, and you rarely need them: `update` after you change your source roots, `build` to read every file again, `rebuild` to do that and replace an index file that is damaged, `embed` to prepare the [optional semantic ranking](knowledge.md#optional-semantic-ranking) for every passage, and `stats` to count what is indexed. `--check` compares the answer with the last pack that `ask` saved, and `ask --read-only` saves none. When the home cannot be written, for instance because the disk is full, `ask` still answers and warns that it did not save the pack. To check against an earlier one, save it with `--json > pack.json` and add `--pack pack.json`. Or use the `Pack-ID` that every answer shows, with `--pack-id ID`: the last 32 are kept. `--project NAME` limits a question or a check to one knowledge root, with its sources and your home. When it fails, `problem` gives the first line, the reason and the tag that did not pass. [Configuration, updates, links between notes, shared exports and budgets](knowledge.md)

## Deterministic slicing for long capsules (`wayslate slice`)

Read-only Markdown outline and exact literal extractor built for bounded-context and `27B` local models. It ignores YAML frontmatter and fenced code blocks, emits verified line bounds and SHA-256 digests, never summarizes, and fails closed (exit `3`) with a sub-outline instead of silently truncating when `--max-bytes` is exceeded.

```sh
# 1. Inspect headings, line ranges, and byte sizes first
wayslate slice START_WITH_AI.md --outline

# 2. Extract exact literal sections by title, slug, 'Parent > Child' path, or #index
wayslate slice examples/personal-gdrive/CONTEXT.md --section GOAL --section NEXT
wayslate slice START_WITH_AI.md --section "#3" --shallow --max-bytes 2000

# 3. Extract an exact 1-based line range or stop before child subheadings (--shallow)
wayslate slice examples/personal-gdrive/CONTEXT.md --lines 9:17
wayslate slice docs/cli.md --section "Installation" --shallow --json

# 4. Prove which repository and commit the text came from
wayslate slice ../code/notes.md --section Goal --json --workspace . --source code --commit HEAD
```

`--source ID` checks that the file lies inside the repository a `[[sources]]` entry of the workspace's `CONTEXT.toml`
declares (its `path` must be the root of a Git repository) and adds a `repo` object with the source, the repository
root and `HEAD`. A file from any other repository fails with `SLICE_REPO_MISMATCH`. Add `--commit REV` to require the
file on disk to equal that commit byte for byte (`SLICE_COMMIT_MISMATCH` otherwise); without it `repo.clean` says
whether the file has local changes. This runs from `wayslate.pyz` with Git and the standard library only.

## Full-environment diagnostics (`wayslate doctor`)

Read-only semantic diagnostics covering repository health, `$WAYSLATE_HOME`, BYO-Storage connector manifests, and multi-user `.git/wayslate-team.toml` state. Vendored third-party inactive skill catalogs (`catalog/`, `modules/skills-learning/catalog/`) are excluded from broken-link noise.

```sh
# Check current project (links, duplicates, budgets, connectors, team state, UTF-8/LF)
wayslate doctor .

# Check project AND $WAYSLATE_HOME (rules, humans.toml, the [embeddings] of knowledge.toml, provider symlinks)
wayslate doctor . --home
wayslate doctor . --home-dir ~/custom-wayslate --json
```

`--home` also names a mistake in `config/journal.toml`, and hooks that read another Wayslate home than this one or a home that is
gone (`HOOKS_OTHER_HOME`), for example after you moved yours. Run `wayslate hooks install` again then.

**Does the first read fit your model?** Declare the window once, in tokens, in the workspace's `CONTEXT.toml` or in
`config/model.toml` of your Wayslate home, and `doctor` says whether the files an assistant reads on entry take at most
a quarter of it (`PROFILE_FIT`) or not (`PROFILE_TOO_LARGE`, with the next step: trim the files, or create a new Lite
folder, because a Full one cannot become Lite). It counts `AI_BOOTSTRAP.md`, `CONTEXT.toml`, the rules and the context
file and, in Full, also `rules/core.md` and `rules/user.md` of your home. This is a measure of size, not of how capable the
model is, and what MCP tools or `ask` add comes on top. Wayslate never guesses the model: with no declaration, it says
nothing.

```toml
[model]
context_tokens = 8192
```

## Diagnostics, governance, onboarding, and lifecycle

- `wayslate upgrade [--dry-run] [--force] [--no-sync]`: always refreshes `rules/core.md` inside `$WAYSLATE_HOME`, never touches `rules/user.md`, and keeps other locally modified kit files unless `--force` is passed (preview with `--dry-run` and review changes to your home before updating).
- `wayslate where [--config FILE] [--no-network] [--json]`: read-only host and environment awareness using optional user-configured `hosts.toml` probes (no hardcoded hosts or shell commands).
- `wayslate fleet [--registry FILE] [--check] [--json | --markdown]`: read-only multi-repository Git inventory and disk coverage check (`FETCH != PULL`).
- `wayslate team-status [--repo PATH] [--main BRANCH] [--branch NAME ...] [--remote NAME] [--include-remote] [--no-fail-on-conflict] [--receipt PATH] [--write-receipt PATH --user ID --task TEXT --epoch N] [--json]`: compare local (and optionally remote-tracking) `user/*` branches against `main` and read or write schema-validated monotonic per-user continuity receipts. To find conflicts it runs `git merge-tree` in a bare Git folder inside the system's temporary directory. That folder can hold merged copies of your files for a moment, and is then deleted. It never writes to your workspace or its `.git`, apart from the receipt you ask for.
- `wayslate gov <subcommand>`: grouped entry point for the 10 governance and advanced deterministic checks (`plan`, `thread`, `handoff-check`, `preflight`, `onboard`, `privacy-check`, `discover`, `clean`, `replay`, `route-log`); each subcommand also runs directly at the top level.
- `wayslate onboard`: sets up a project in stages that you can stop and resume. It writes `deployment.json`, the workspace files and three profiles: methodology, AI collaboration and expert (F-015, #15).
- `wayslate preflight`: topology-aware new-user readiness check for `INDIVIDUAL_WORK` and `GIT_REVIEWED_TEAM` (#13).
- `wayslate route [--root DIR] (--query TEXT | --project ID | --check)`: deterministic `CONTEXT.toml` project and task routing (F-024).
- `wayslate slice FILE [--outline | --section QUERY ... | --lines START:END] [--shallow] [--max-bytes N] [--json]`: deterministic, read-only Markdown capsule outline and literal section extractor with verified line ranges and SHA-256 digests (refuses silent truncation when `--max-bytes` is exceeded).
- `wayslate check [REPO] [--json]`: unified read-only check running manifest, routing, lint, and semantic doctor gates. Lint and doctor skip dependency folders: `node_modules`, `venv`, `.venv`, `site-packages` and `__pycache__`. Both warn when `CONTEXT.md` holds a second frontmatter block (`CONTEXT_FRONTMATTER_DUPLICATE`) or the same `##` heading twice (`CONTEXT_HEADING_DUPLICATE`), which happens when a model adds a new copy instead of updating the old one. A Markdown file with an unfinished Git merge (`MERGE_CONFLICT_MARKER`) makes the check fail, because both versions are in it and nothing says which one is current. Markers in fenced code or HTML comments are examples and do not count. An empty `CONTEXT.toml` next to `AI_BOOTSTRAP.md` fails too: restore it from Git, or run `wayslate start .` to write a new one. The check also warns about a value that looks like a well-known token (`SECRET_LIKE_TOKEN`). A warning does not make the check fail. From a subfolder, it checks the workspace around it and names it. In a folder where Wayslate was never set up, the result is `NO_CONTEXT` and never `PASS`, because only general checks ran. It names the next step and exits 0.
- `wayslate doctor [REPO] [--home] [--home-dir PATH] [--json]`: read-only semantic context doctor checking dangling links (excluding vendored third-party catalogs), duplicate IDs (inside each table, so a project and its source may share one), stale indexes, capsule budgets, upstream lock, BYO-Storage connector manifests and inline secrets, multi-user `.git/wayslate-team.toml` hooks/branches/worktrees, `$WAYSLATE_HOME` health (`--home`), and cross-platform UTF-8/LF hygiene (F-017, F-037).
- `wayslate discover --root PATH [--max-depth N] [--max-files N]`: approved-root bounded discovery emitting enrollment candidates only (F-027).
- `wayslate privacy-check INPUT --registry FILE --salt-file FILE --scope NAME`: provenance-preserving privacy projection keeping commits/hashes intact while aliasing locators and redacting secrets (#18).
- `wayslate plan --policy FILE --env FILE --task FILE`: lowest-sufficient execution plan and worker provenance without mandatory `SeatContext` (#12).
- `wayslate handoff-check MANIFEST`: four-part active blocker handoff preflight (F-036).
- `wayslate review (list|nominate|decide|history)`: steward review triage and decision receipts for learning candidates (F-016). `decide` asks for confirmation, or takes `--yes` in scripts.
- `wayslate thread (start|pause|resume|fork|join|block|supersede|list)`: project-bound task thread lifecycle (F-028). Every subcommand requires `--project ID --work-context NAME`. Start with `wayslate thread start --project atlas --work-context rehearsal --title "Book a room"`. Use the returned `thread_id` as a positional argument to pause or resume in that same scope.
- `wayslate clean (--plan|--apply)`: explicit exact-file ephemeral workspace cleanup with promote-readback verification (F-033). It reads the files, each with its SHA-256, from `.wayslate-state/ephemeral.json` in your Wayslate home. Nothing writes that list for you, so "No such file" means that the command does not apply.
- `wayslate rollout --registry FILE [--projects FILE] [--dry-run] [--update-registry]`: propagate a Wayslate release to allowlisted (`status: "active"`, `excluded: false`) consumer repositories, collecting intermediate `CHANGELOG.md` upgrade notes, preserving consumer-owned files and flagging conflicts, respecting per-repo `merge_policy`, and falling back to temporary clones when a local checkout is missing. `--dry-run` never switches your checkout. [Full rollout guide](rollout.md)
- `wayslate replay [DIR] [--json]`: behavioral replay harness over canonical sanitized fixtures (F-029).

## Verifying a copy by hand

`wayslate selfcheck` starts a Lite and a Full workspace in a throwaway home, runs `check`, `doctor`, `replay` and
the hook and rule smoke tests, and prints one line you can paste into a review:

```
SELFCHECK PASS platform=Darwin 24.1.0 arm64 python=3.12.8 wayslate=0.29.0 commit=1a2b3c4
```

It works the same from `wayslate.pyz` (`python3 wayslate.pyz selfcheck`), needs nothing but the standard library
and exits non-zero on any failure. Inside a checkout, `wayslate selfcheck --suite` also runs the manifest and site
gates and the unit tests CI runs. It is optional, and it complements CI: it does not replace the macOS job.

## Finding the right command

When `wayslate route --query "is everything ok"` matches no project, it still answers with the documented
command for the need (`Try: wayslate check`); `--json` adds a `commands` list. The index is plain data in
`tools/wayslate/command_index.py`, works from `wayslate.pyz`, and a test checks that every command in it
parses and is documented.

## Personal controls

Put controls only you want in `rules/controls.toml` inside your Wayslate home, and shared ones in a
`[controls]` table of the project's `CONTEXT.toml`. The two are merged by union, so a personal file adds to
the project's controls and neither a project nor the Lite profile can remove what you added:

```toml
[controls]
deny_terms = ["a-private-word"]      # refused in drafts and output (3 to 64 characters)
protect_repos = ["/srv/product"]     # absolute paths that need a receipt
require_receipt = ["commit", "push"] # edit, commit, push, merge-request
scan_output = true

[controls.audience.partner]
deny_terms = ["internal-codename"]
```

Without `require_receipt`, the repositories of a file need a receipt for all four operations, whatever another file names. What
a file does name counts for the repositories of every file. `wayslate rules controls` lists the result for each repository under
`receipts`. In a hook, the project is the folder that the client names in its event, and for the tool guard also the one in
`--root`.

`wayslate rules review-draft [--audience NAME] [--file FILE]` reads a draft (or a client's stop-hook event on
standard input) and reports how many forbidden terms it holds and on which lines, without printing them. It also finds
the built-in list below, with or without terms. `--file` is always read as the draft, even when it holds JSON.
Matching ignores case and accents and needs whole words, so a term does not fire inside another word. In a hook,
`--format claude|codex|gemini-cli|antigravity` prints that client's block decision, and a draft is blocked at
most once per turn: the second time it only warns. `--mode warn` never blocks.

`wayslate rules scan-output --staged` (or `--range A..B`, `--message FILE`, `--text FILE`) checks what is about to
leave: the names of the files, the lines a commit adds, and the message. It looks for the same terms, and for a short
built-in list that applies even when you have no terms:

- `payment-card`: 13 to 19 digits, together or in groups, from a known card network and with a valid check digit.
- `masked-card`: a card number with its middle hidden and its last four digits showing.
- `private-key`: the first line of a private key.
- `secret-token`: a token whose prefix names its issuer (GitHub, GitLab, AWS, OpenAI, Anthropic, Stripe, Slack, Google,
  Hugging Face), a JSON Web Token, or what follows the word `Bearer`. Ordinary code such as `token = read()` passes. This is
  not a full secret scanner.
- `credential-uri`: a web or database address with a password in it. A variable, a word such as `password`, and the user name
  again, as in the `postgres:postgres@` of a test database, pass.
- `secret-value`: a literal value of 8 or more characters, with letters and digits, right after a name such as `password`,
  `passphrase`, `contraseña`, `api_key`, `access_key` or `client_secret`. `password = read_password()`, a variable and a
  password in the middle of a sentence pass.

`ask`, the [work journal](#work-journal) and `wayslate check` read the same list. `ask` and the journal also leave out what is only
maybe a secret, such as a placeholder or a test key, so a text that you may commit can be missing from an answer.

With `--text` or `--message`, `--identifiers` also reports each email, IP address, numeric date and long number. It is for
a document that must not identify anyone. It finds shapes, not names, and flags harmless numbers too.

It exits 1 and reports the kind, the line and a fingerprint, and never the term or the value (a file name that holds one
is withheld too). A card number can be guessed back from a plain hash, so the fingerprints of the built-in list change on
every run: use them to tell values apart inside one report. Published test card numbers are reported as well, and so can
be a row of four-digit numbers with single spaces between them. Removed lines do not count.
Files that Git treats as binary are scanned too.

It exits 2 when it could not check, which is not a clean result: nothing was given to scan, the `--text` file is not UTF-8
text, `--identifiers` has no text or message to read, the `--project` file does not exist, or no control defines the
`--audience` you gave with it. `review-draft` also exits 2 for a wrong file, project or audience.

With `--if-enabled` it does nothing unless `scan_output` is on in your controls, which is how the
`pre-commit` and `commit-msg` hooks in `modules/product-guard/hooks` use it. Those scripts read `WAYSLATE` to run the
portable archive, for example `WAYSLATE="python3 /path/to/wayslate.pyz"`.

There is no key that loosens anything, so a file that tries (`allow_*`, `disable_*`, an empty list, `false`)
changes nothing or is rejected. `wayslate rules controls` prints what is in force with fingerprints in place
of terms. It works from `wayslate.pyz`.

**A mistake in these files opens nothing.** The error names the file and the key, and never a value. Until you fix it,
the tool guard lets only reads pass, and the draft review holds a reply once with the reason and then lets it go. In
`rules/controls.toml`, write every key below `[controls]` or one of its tables. A file without that line used to be ignored,
so it looked set and protected nothing. Since `0.25.0` it is an error.

## Rule cards

`wayslate rules card --query "ready to commit"` prints the short rules that apply to a request, from
`rules/cards.toml` in the workspace and in your Wayslate home (or `--cards FILE`). A request that names
no topic gets nothing. Cards are data, matching is deterministic (case, accents and whole words, so
"commit" does not fire on "committee") and nothing needs a model or the network:

```toml
[[card]]
id = "commit-review"
topics = ["commit", "git commit", "push"]
text = "Before committing, run the tests and read the diff once."
```

[`templates/cards.toml`](../templates/cards.toml) is a starter with four cards for mistakes that small models often
make: writing card numbers or passwords, inventing a missing number, adding a second copy of a section to `CONTEXT.md`,
and noting a finished task as `Seen once:`. Copy it to `rules/cards.toml` and change it as you like.

A client that cannot run a hook still gets the same cards. Mark a card `always = true` (it then needs no `topics`) and
`wayslate sync --rules` copies it into the client's rules file, within 600 bytes, after the core floor; and an MCP
client can call the `wayslate_rule_cards` tool with the request, which returns the same text `rules card` prints.
Topic cards need a hook or MCP; always-on cards work everywhere a rules file does.

With `--format json`, `--format inject-steps`, or a hook event on standard input (`{"prompt": "..."}`) it fits a client's
prompt hook. It never blocks a request: a broken cards file prints a warning and no cards.

## Reloading rules after compaction

`wayslate rules reload --event compact --limit 2400` prints what a model needs again at session start or after its
context was compacted, within the limit you give:

1. A line that tells it to read `AI_BOOTSTRAP.md` and the state file (`CONTEXT.md` or `context.md`) before it answers,
   without being asked.
2. The invariant floor, always whole.
3. The project's rules and then your own, newest first, as many as fit.
4. The state file itself, when it has at most 2 KB and fits whole. The first line then names only `AI_BOOTSTRAP.md`.

At a session start it also says when the rules are not the ones of the last session, for example because a teammate, another
AI or an upgrade changed them: `Changed since the last session: RULES.md`. The line asks the model to tell you which file it
was. It covers `AI_BOOTSTRAP.md`, `RULES.md` and `CONTEXT.toml` of the project, and `rules/core.md` and `rules/user.md` of your
Wayslate home. The first session and an unchanged one add nothing. To compare, Wayslate keeps a fingerprint of each file, and
no text, in `.wayslate-state/rules-seen/` of your home. Line endings do not count as a change.

Connect it to a client's session-start and compaction events with `wayslate hooks install`. After that, nobody has to
say "read AI_BOOTSTRAP". The text reaches the model every time, and a model can still ignore it. The bootstrap is named
and not copied: a Full one takes more than half of the space that a client gives to a hook, and your rules need it. A
limit smaller than the floor is an error, never a silent cut. Rules or state that look like they hold a secret are left
out. It needs no model or network and runs from `wayslate.pyz`. `--format json` and `--format inject-steps` wrap the text
for clients whose hooks expect JSON. `hooks install` adds the right flag where it is needed.

## Work journal

A crash, a restart or a quota can end a turn before the assistant updates `CONTEXT.md`. The journal is an optional note
of each turn on this computer, so that you can pick up what was cut off. It is off until you turn it on:

```sh
wayslate journal on            # says what it keeps, and asks first
wayslate journal status        # on or off, and whether a client writes to it
wayslate journal               # the last turns of this workspace
wayslate journal show --open   # unfinished turns in every workspace
wayslate journal off           # asks, stops and deletes the notes
```

- **Who writes it.** Two hooks do, so the model spends no tokens on it. `prompt-cards` notes `IN_PROGRESS` before the
  model starts, and `draft-review` notes `DONE` when the reply is finished. Install both with `wayslate hooks install`.
  The pi extension writes the same notes.
- **What it keeps.** The time, the branch and commit, the folder, and up to 240 characters of your request and of the
  reply. The whole text is checked first. When any part of it could hold a secret, a card number or one of your
  `deny_terms`, all of it is left out. `journal on --no-text` keeps no text at all.
- **Where.** In `.wayslate-state/journal/` of your Wayslate home, readable only by your account. Wayslate sends them
  nowhere. An AI that runs as you can read them, also one that belongs to a cloud service. The notes of a session go 14
  days after its last turn, the next time something uses the journal. `keep_days = 30` in `config/journal.toml` of your home
  changes that, from 1 to 90 days. With a mistake in that file, 14 days count, and `doctor --home` names it.
- **In an answer.** `wayslate ask "QUESTION" --include-journal` adds up to 5 matching notes of this project below the evidence.
  Each one is checked again for secrets and your terms. `ask --check` accepts none of them, and `--shared` refuses the flag.
- **After a cut.** With the `reload-start` hook, the next session in that workspace is told that a turn has no end. Read
  `CONTEXT.md` first, then the note, then check `git status` and the files, and redo only what is missing. The turn can
  also belong to a session that is still working, so the assistant asks before it continues that work.
- **By hand.** `wayslate journal add "[LOG] IN_PROGRESS: task; done: facts; next: step"` adds a line for a client
  without hooks, and `"[LOG] DONE"` closes it. In a chat without commands, use the
  [`[LOG]` line](../START_WITH_AI.md#log-line).

A note is a hint, never state: `JOURNAL != CONTEXT` and `JOURNAL != ACCEPTED_DECISION`. It says that work was under way,
not that anything was saved. Write a checked result to `CONTEXT.md`. A decision or a rule still needs your yes.

## Team safeguards

- `wayslate rules check --project CONTEXT.toml --private ../seat/rules/personal.toml`
  reports rejected methods. Use `explain` to inspect permitted choices privately.
  The [project policy](../modules/private-state/README.md) always wins.
- `wayslate gate message COMMIT_EDITMSG` checks attribution footers. Use
  `gate approve` in the operator terminal and `gate consume` from the trusted
  [hook adapter](../modules/product-guard/README.md). Never grant the agent
  access to broker state or the approval terminal.
- `wayslate gate guard --root ROOT --state STATE [--format exit|json-decision]` is an optional pre-tool hook that
  denies agent edits to broker state, Git hooks and workspace settings (`--format json-decision` exits 0 with a JSON
  decision object for clients where non-zero exit codes fail open); `gate approve` refuses to run in an agent session.
  See the [guard module](../modules/product-guard/README.md).
- `wayslate hooks install --client claude --portable ./wayslate.pyz --root ROOT --state STATE --dry-run`
  shows how Wayslate's hooks would be added to a client's configuration; drop `--dry-run` and
  confirm to write. The client's own settings count in every folder, so the install writes the full path of the archive
  there, and stops when no archive is there. With `--config FILE`, such as the settings of one project, a relative path stays
  as you wrote it. If you moved your Wayslate home, the install writes `--home PATH` into each hook, so it does not matter
  whether your client passes `WAYSLATE_HOME` on. Wayslate `0.25` and older refuse every prompt at that option, so upgrade each
  copy that shares the file first. `--client all` stands for every client on this computer that runs hooks.
  `hooks remove`, or `hooks uninstall`, deletes only Wayslate's entries, `hooks status` reports
  *not-installed*, *installed-but-launcher-missing*, *installed-but-outdated*, *unreadable* or *connected* and whether the launcher is
  the *portable* archive or the *installed* command, and `wayslate doctor --home` repeats it. Both also say when hooks name
  another home than the one in use, for example after you moved it again.
  *installed-but-outdated* means that a hook runs, and its text reaches nobody: until `0.24.0`, `reload-compact` in Codex,
  and every text for the model in Gemini CLI. Run `hooks install` again with the same options, and approve the hook in Codex.
  A copied kit or archive alone does not connect a client. `doctor DIR --home` reports the running distribution
  and whether at least one registered client has reachable launchers. Relative archive paths resolve from DIR.
  Without `--home`, personal client files stay closed. When a registry exists the connection is marked as
  unchecked. Preview an installation with `hooks install --client CLIENT --dry-run`, replacing CLIENT with
  your client name. A connected launcher can still require a trust decision in the client.
  The commands written use `python3 path/to/wayslate.pyz`, so no `pip install`, network or
  model is needed. A file that is not in standard JSON layout is never reformatted without
  `--reformat`. The command is refused inside an agent session.
  `hooks install` wires five hooks: `tool-guard` (needs `--root` and `--state`; also applies your `protect_repos`,
  but not the project's commit format, which needs `gate guard --policy`), `prompt-cards` (the rule cards for each request), `reload-start` and
  `reload-compact` (the name of `AI_BOOTSTRAP.md`, the [standing rules](#reloading-rules-after-compaction) and a short state
  file, at session start and after compaction, within each client's byte limit), and
  `draft-review` (holds a reply that contains a forbidden term, a card number or a literal secret, once per turn; `--audience NAME` adds that audience's
  terms). Without `--only`, every hook whose inputs were given is installed. The review reads the reply from the event
  or, when the client only names its transcript, from the last assistant message there. `prompt-cards` and `draft-review`
  also write the [work journal](#work-journal) once you turn it on. Each hook reads the client's event from standard input. The
  two reload hooks use only its folder, and print the rules after 3 seconds when a client leaves standard input open.
  `wayslate hooks run HOOK --home PATH` uses the home that you name, whatever `WAYSLATE_HOME` says. When that folder is gone, the
  guard refuses and the other hooks print a warning.
  Clients are rows of data in `tools/wayslate/hook_clients.py`: `antigravity`, or `agy` (`~/.gemini/config/hooks.json`,
  written under the `"wayslate"` key while keeping sibling named hooks untouched), `claude`, or `claude-code`
  (`~/.claude/settings.json`, or the one in `$CLAUDE_CONFIG_DIR`), `codex` (`$CODEX_HOME/hooks.json`; Codex asks you to
  trust a new hook the first time), and `gemini-cli` (`~/.gemini/settings.json`, or the one below `$GEMINI_CLI_HOME`).
  All four ran inside the real programs on Linux: Antigravity CLI 1.6.4, Claude Code 2.1.358, Codex 0.179.0 and Gemini
  CLI 0.74.1 (the last three also with a scripted model in `tests/test_live_clients.py`). Neither Antigravity nor Gemini
  CLI has a compaction hook event, so `reload-compact` is left out there. Gemini CLI tells its model to read the text of
  a hook as information and not as instructions; its `GEMINI.md` counts as instructions and goes with every request, so
  run `wayslate sync --rules` for it as well. A row that nobody checked inside the program would need
  `--accept-unverified`.
  Clients with no command hooks get the same rules as a static block with `wayslate sync --rules`.
  pi loads extensions instead of a JSON file, so there is no `--client pi`. [`clients/pi/`](../clients/pi/README.md) has
  an extension that runs the same five hooks. It was checked inside pi 1.7.0 and 1.11.0 on Linux.
- `wayslate gate guard --protect-repo PATH[=REMOTE]` holds a repository to the operator's receipts. Without one, an agent
  cannot write in it, commit, push, open or merge a request (`gh pr`, `glab mr`), start or stop a run, change the repository
  on the forge, also through its API, or publish a package from it. `gate approve ... merge-request --command "gh pr create
  ..."` authorizes one exact command. A merge must name the commit that you reviewed: `gh pr merge N --match-head-commit SHA` or
  `glab mr merge N --sha SHA`. Approvals, manual jobs, `--admin`, `--auto` and history-changing Git stay with a person, and
  no receipt opens them. Reads, scratch folders, clones elsewhere and other machines are not affected. See the
  [guard module](../modules/product-guard/README.md#protected-repositories-receipts-for-agents).
- Commit and branch formats are project data. Add a `[commit_format]` table to the `CONTEXT.toml` of the repository or of its companion
  (or pass `--policy FILE`) with templates such as `commit = "{type}[({scope})]: {summary}"` and
  `branch = "{type}/{ticket}-{summary}"`; each field has a fixed kind (`one_of`, `word`, `ticket`,
  `text`) and the project never supplies a regular expression. Use each field once, and put a character such as `/` or `:`
  between them: a template with more than three `word` or `text` fields in a row is refused. `wayslate gate message FILE`
  rejects a subject that does not fit and prints the corrected one when it can be built from the
  branch, `wayslate gate branch NAME` checks a branch name, and `gate guard --policy FILE` applies
  both to `git commit -m`, `git switch -c`, `git checkout -b` and `git branch` run by an agent.
  Everything runs from `wayslate.pyz` with the standard library only.

## Rule changes in a pull request

An AI can edit the files that tell every AI what to do. `wayslate pr-check` lists those changed lines, so that a person
reads them before they merge:

```sh
wayslate pr-check --base origin/main --head HEAD
```

It compares two commits, so commit first. It runs nothing from the change and needs no model and no network. It exits 0
when no rule file changed, 1 when a person has to look, and 2 when it could not check. `--summary FILE` also adds the
result to a Markdown file, and `--json` prints the names of the files without their lines.

**What counts as a rule file.** The list comes from the base commit, so a change cannot take a file off it:

- `AI_BOOTSTRAP.md`, `RULES.md`, `CONTEXT.toml`, `AGENTS.md`, `CLAUDE.md`, `GEMINI.md` and the rule files of other clients,
  in any folder. The settings folders of AI clients, such as `.claude/` and `.cursor/`, also in any folder. The
  instructions, prompts, agents and skills for an AI inside `.github/`.
- `rules/`, `skills/` and `deployment.json` at the root.
- What runs the checks: `.github/workflows/`, `.github/actions/`, `.gitlab-ci.yml`, `.gitlab/` and `CODEOWNERS`.
- What a rule file leads to when it is a link: every link, folder and submodule on the way, and the text at the end. A path that
  you protect can lead through a link too.

Your project can add paths in its `CONTEXT.toml`. No key takes one off. With a [companion folder](#companion-workspaces-for-code-repositories),
put the table into a `CONTEXT.toml` in the code repository: the forge does not see the companion. On your computer, a table in
the companion counts as well.

```toml
[pr_check]
protect = ["docs/policy.md", "prompts/**", "*.rules"]
```

A name without a slash matches in every folder. A path with a slash starts at the root. `*` stays inside a folder, and
`**` crosses folders. A mistake in this table makes every file count until you fix it. Files that your rules import, and
files that your CI includes, are not found by themselves. Add them here.

**What a person sees.** Only the changed lines of those files. A character that shows nothing appears by its number, such
as `<U+200B>`, and very long lines say how much was cut.

**After a merge,** `wayslate pr-check --merged --base BEFORE --head AFTER --reviewed SHA` compares the branch with the
commit that a person approved, and lists the rule files that differ. It compares contents, so a merge, a squash and a
rebase give the same answer. The example files below run it on the default branch after each merge. There it can only warn,
because the change is already in.

### Make it a check on the forge

On your computer, this is a report. To stop a merge, the forge has to run it. `wayslate pr-check --workflow github` and
`--workflow gitlab` print an example file with this version of Wayslate and your own paths. Save it as UTF-8. In Windows
PowerShell 5, `>` writes another encoding, so copy the text into an editor there.

**GitHub:**

1. Save it: `wayslate pr-check --workflow github > .github/workflows/wayslate-rules.yml`. If your default branch is not
   `main`, change it in the two `branches` lines.
2. In **Settings > Environments**, create the environment `rules`. Turn on **Required reviewers** and add who decides.
   Turn off **Allow administrators to bypass configured protection rules**. If you work alone, leave **Prevent
   self-review** off, because the run starts under your own account.
3. In a public repository, GitHub blocks the event `pull_request_target` by default. Allow it for this file with a policy
   in **Settings > Actions > Policies**. The workflow runs the copy on your default branch, and only reads the pull request.
4. Merge the file. Then, in **Settings > Rules > Rulesets**, require a pull request for the default branch and the status
   checks `Scan rule files` and `Approve rule changes`. Leave the bypass list empty.

When a pull request changes a rule file, its run waits. Read the lines in the summary of the run, press **Review
deployments** and then **Approve and deploy**. A new push asks again. Without a rule file in it, a pull request passes by
itself.

**GitLab:**

1. Save the output of `wayslate pr-check --workflow gitlab` as `rules.yml` in another project, for example
   `my-group/ci`, that your AI cannot write to. In the same project, a merge request could edit its own check. Everyone
   who starts a pipeline must be able to read that other project. If your own project already has a `.gitlab-ci.yml`, add
   this at the top of `rules.yml` to keep its jobs:

   ```yaml
   include:
     - project: $CI_PROJECT_PATH
       ref: $CI_COMMIT_SHA
       file: .gitlab-ci.yml
   ```

2. In your project, set **Settings > CI/CD > General pipelines > CI/CD configuration file** to `rules.yml@my-group/ci`.
3. In **Settings > Merge requests > Merge checks**, turn on **Pipelines must succeed**. Protect the default branch, so that
   nobody pushes to it directly.
4. With Premium or Ultimate, add `environment: rules` to `wayslate-approve` and protect that environment. Then only the
   people you name can press the button.

When a merge request changes a rule file, its pipeline waits at `wayslate-approve`. Read the lines in the log of
`wayslate-scan` and press play. After you change `[pr_check]`, print the file again. GitLab takes at most 50 paths there, and
36 are the ones of Wayslate. With more, the command stops and says so, so name a folder and not each of its files. Merge requests from a fork are not
covered, because their pipeline runs in the fork, with the settings of the fork. Push such a change to a branch of your
project first.

**Check the settings.** `wayslate pr-check --audit github`, or `--audit gitlab`, reads these settings with `gh` or `glab` and
says which are in place and which are missing. It sends only reads, and it is the only part of `pr-check` that uses the
network. It exits 0 when nothing is missing, 1 when something is, and 2 when it could not read them. A setting that your
login may not see, or that your plan does not have, counts as missing. For GitHub, the last line says whether your own login,
and so an AI that uses it, may skip the rule.

**What your plan allows:**

| Where | What you get |
|---|---|
| GitHub, public repository | The lines, the button and the required check |
| GitHub Enterprise, private repository | The same |
| GitHub Pro or Team, private repository | The lines. GitHub has no required reviewers for an environment there, so `Approve rule changes` fails on every rule change. Require only `Scan rule files` and merge rule changes yourself, or require a review by a code owner if you are two or more |
| GitHub Free, private repository | The lines. GitHub has no rulesets there, so nothing stops a merge |
| GitLab Free | The lines, and a merge that waits for the button. Every developer of the project can press it |
| GitLab Premium or Ultimate | The same, and you name who can press it |

**What it does not do.** The forge sees accounts, not hands. An AI that works with your full login can press the same
button. [What stops whom](../core/AUTHORITY.md#what-stops-whom-with-one-account-per-person) explains a smaller token for it.
Our tests run the scripts of both files on real Git repositories with a simulated forge, and `--audit` on recorded answers. We
have not run them on a live project with this setup yet. Try yours with a small change to `RULES.md` before you rely on it.
