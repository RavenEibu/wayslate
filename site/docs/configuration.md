# Configuration files

> Find the settings that control your workspace, search roots, provider connections and team checkout.

- **For:** People who want to change a default.
- **You get:** Which file to edit, where it lives and what to write in it.

HTML page: `configuration.html`

## Where configuration lives

| File | Location | Purpose |
| --- | --- | --- |
| `CONTEXT.toml` | Project root | Machine-readable project identity, aliases, entry files, registered routes, and linked `[[sources]]`. |
| `storage-connector.json` | Project root | BYO-Storage backend descriptor (`wayslate-storage-connector/v1`). |
| `RULES.md` | Project root | Rules for this project, in plain Markdown. Add one with `wayslate rules add "RULE" --workspace DIR`. |
| `deployment.json` | Project root | Optional (`--full` or team mode). Deployment topology (`INDIVIDUAL_WORK` vs. `GIT_REVIEWED_TEAM`) and per-user language settings. |
| `config/knowledge.toml` | `$WAYSLATE_HOME` | Indexed repository roots, glob includes/excludes, `exclude_tags`, `shared`/`private` visibility, `auto_update`, and the optional [`[embeddings]`](configuration.md#embeddings-in-knowledgetoml). |
| `config/autonomy.toml` | `$WAYSLATE_HOME` | Skills that should [not start on their own](proactive-loop.md#choose-what-runs-on-its-own). Everything is on by default. |
| `config/humans.toml` | `$WAYSLATE_HOME` | Who works here: login, display name, aliases and language (`auto` or BCP 47 tag). Names can use any script. |
| `config/providers.toml` | `$WAYSLATE_HOME` | Where each AI client keeps skills, global rules and session logs. Only needed to override a default or opt out. |
| `config/model.toml` | `$WAYSLATE_HOME` | Optional. Your model's window, for every workspace that does not declare its own. See [below](configuration.md#4-model-controls-and-commit_format). |
| `config/journal.toml` | `$WAYSLATE_HOME` | Optional. `keep_days = 30` keeps the notes of the [work journal](client-hooks.md#pick-up-work-that-was-cut-off) for that many days, from 1 to 90. The default is 14, also after a mistake in this file, which `doctor --home` names. |
| `rules/user.md` | `$WAYSLATE_HOME` | Your personal rules for every project. Upgrades never change it. |
| `rules/controls.toml` | `$WAYSLATE_HOME` | Optional. Your personal [controls](configuration.md#4-model-controls-and-commit_format): terms to refuse and repositories to protect. No project can loosen them. |
| `rules/cards.toml` | Project root or `$WAYSLATE_HOME` | Optional. Short rules shown when a request names their topic. Start from [the template](examples.md). |
| `.wayslate-state/companions.toml` | `$WAYSLATE_HOME` | Private map from each code repository to its `<project>-context` folder. `wayslate start` writes it. |
| `.wayslate-state/rules-seen/` | `$WAYSLATE_HOME` | Fingerprints of the rule files that the last session saw, so that the next one can say what changed. No text. You can delete it. |
| `.wayslate-state/journal/` | `$WAYSLATE_HOME` | Optional. The [work journal](client-hooks.md#pick-up-work-that-was-cut-off). `wayslate journal on` creates it and `journal off` deletes it. |
| `projects.toml` | Current directory or `$WAYSLATE_HOME/config/` | Git repositories for `wayslate fleet`. An explicit `--registry` takes precedence. |
| `config/hosts.toml` | `$WAYSLATE_HOME` | Optional user-defined local host probes and peer definitions for `wayslate where`. |
| `.git/wayslate-team.toml` | Git clone-local | Cooperative team hooks, contributor branch prefix, and single-checkout guard state. |

### When you moved your Wayslate home

`$WAYSLATE_HOME` is `~/.wayslate` unless you set the variable. An AI client does not always pass it on, so each part finds your home in its own way:

- **Hooks:** `wayslate hooks install` and `wayslate connect` write `--home PATH` into each one. You need no variable. Install them again after another move.
- **MCP server:** it reads the variable. Set it where the client starts.
- **Check:** `wayslate doctor . --home` reports `HOOKS_OTHER_HOME` when hooks name another folder, or one that is gone.

## 1. `CONTEXT.toml` (project routing)

```text
version = 1
project = "Atlas"
owner = "Sam"
language = "auto"

[[projects]]
id = "atlas"
label = "Atlas"
aliases = ["rehearsal"]
readme = "README.md"
context = "context.md"
```

Use this as a complete example in a folder with both named files. In an existing registry, edit the relevant `[[projects]]` entry. From that folder, run `wayslate route --root . --check` and then `wayslate route --root . --project atlas --json`. Confirm the result points to Atlas before adding more aliases.

### Code repository and its companion folder

For a project that you already have, `wayslate start` creates a sibling `atlas-context` folder and adds this link to its `CONTEXT.toml`:

```text
[[sources]]
id = "atlas-code"
project = "atlas"
repository = "atlas"
path = "../atlas"
role = "code_repository"
```

For an [Obsidian vault](storage-local.md#search-an-obsidian-vault), the role is `obsidian_vault`, and `start` also registers the vault as a place to search.

The code repository itself gets no new files. `check`, `doctor`, `route`, `ask`, and `rules` find the companion from the code repository, its subfolders, and its linked worktrees. The [hooks](client-hooks.md) use its rules, cards and controls there too. If an AI client only opens the code folder, add `--link-code-pointer`. It writes a local `AGENTS.md` that Git ignores and that points to the companion.

## 2. `providers.toml` (AI client skill mounts)

Most people never edit this file. Wayslate finds installed clients and links your skills into each of them. These are the built-in locations, in alphabetical order:

| Client | Skills folder | Global rules file (`sync --rules`) |
| --- | --- | --- |
| `antigravity` | `~/.gemini/config/skills` | `~/.gemini/GEMINI.md` (shared with `gemini-cli`) |
| `claude` or `claude-code` | `~/.claude/skills`, or below `CLAUDE_CONFIG_DIR` | `~/.claude/CLAUDE.md` |
| `codex` | `~/.codex/skills`, or below `CODEX_HOME` | `~/.codex/AGENTS.md` |
| `copilot` | `~/.copilot/skills`, or below `COPILOT_HOME` | `~/.copilot/copilot-instructions.md` |
| `cursor` | `~/.cursor/skills` | None. `wayslate rules export` prints the text to paste in its settings. |
| `gemini-cli` | `~/.gemini/skills`, with `.gemini` below `GEMINI_CLI_HOME` if you set it | `~/.gemini/GEMINI.md` (shared with `antigravity`) |
| `opencode` | `~/.config/opencode/skills`, with `opencode` below `XDG_CONFIG_HOME` if you set it | `~/.config/opencode/AGENTS.md` |
| `windsurf` | `~/.codeium/windsurf/skills` | `~/.codeium/windsurf/memories/global_rules.md` |

Fifteen more clients get your rules and no skills folder: Amp, Cline, Continue, Crush, Devin, Factory Droid, goose, Junie, Kilo Code, Kiro, pi, Qwen Code, Roo Code, Warp and Zed. [The file of each one, and what was checked](https://github.com/RavenEibu/wayslate/blob/main/docs/every-ai.md).

When you set one of these variables, the rules file moves with it. `hooks` follows those of Claude Code, Codex and Gemini CLI, and `mcp --install` also the one of OpenCode. Zed and other MCP clients connect through [the MCP server](mcp-integration.md). Web chats and local models without file access work from the files you paste or attach.

```text
# Move one client's skills folder
[providers.codex]
skills_dir = "~/agents/codex/skills"

# Leave an installed client alone
[providers.cursor]
enabled = false

# Add a client that is not in the list
[providers.my-client]
skills_dir = "~/.my-client/skills"
rules_file = "~/.my-client/RULES.md"
```

An existing `[providers.gemini]` table still works and covers both Gemini CLI and Antigravity. Wayslate never creates directories for a client that is neither installed nor listed here.

`wayslate sync` links skills only. To also copy the core rules, the automatic triggers and your approved `rules/user.md` into each client’s global rules file, accept the offer at the end of `wayslate start`, or preview `wayslate sync --rules --dry-run` and run it without `--dry-run`. It writes one marked block and keeps the rest of the file. A symbolic link is skipped unless you add `--follow-links` or confirm in the terminal. The rules are capped at 16,000 bytes (5,000 for Windsurf), and the newest ones are kept. When two clients share a file, the block stays until the last one disconnects. `wayslate sync --rules --unsync` disconnects the clients and removes the block. See [Self-learning and review](learning.md).

## 3. `knowledge.toml`, `humans.toml` and `autonomy.toml`

See [Cited Retrieval](knowledge.md) for full `knowledge.toml` root configuration and [Multi-Language (i18n)](i18n.md) for `humans.toml` precedence rules. `autonomy.toml` is explained under [Choose what runs on its own](proactive-loop.md#choose-what-runs-on-its-own).

### `[embeddings]` in `knowledge.toml`

Optional. It names a model server that ranks passages by meaning, next to the word search. Without `url`, nothing changes. [What it does and what it sends](knowledge.md#optional-rank-by-meaning-too).

```text
[embeddings]
url = "http://127.0.0.1:11434"
model = "nomic-embed-text"      # the default
api_key_env = "MY_EMBED_KEY"    # the name of a variable, never the key
timeout = 5                     # seconds for one question, at most 3600
max_uncached = 64               # new passages that one question may embed
```

## 4. `[model]`, `[controls]` and `[commit_format]`

Three optional tables for `CONTEXT.toml`. Without them, nothing changes.

### Your model's window

Write the window in tokens. `wayslate doctor` then says whether the files an assistant reads first take at most a quarter of it. In Full, that includes the core rules and your own rules. It measures size, not how capable the model is. Wayslate never guesses the model. For all your workspaces at once, put the same table in `config/model.toml` in your Wayslate home.

```text
[model]
context_tokens = 8192
```

### Controls that only add

Put your own controls in `rules/controls.toml` in your Wayslate home, and shared ones in the project's `CONTEXT.toml`. The two lists add up. No key loosens anything, so a project cannot remove what you added.

```text
[controls]
deny_terms = ["project-lanternfish"]
protect_repos = ["/srv/atlas"]
require_receipt = ["commit", "push"]
scan_output = true

[controls.audience.partner]
deny_terms = ["internal-budget"]
```

- `deny_terms`: words to refuse in drafts and commits, from 3 to 64 characters each.
- `protect_repos`: absolute paths of [repositories that need your approval](gates.md#protected-repositories).
- `require_receipt`: which of `edit`, `commit`, `push` and `merge-request` need it. Without this key, all four do for the repositories in this file, whatever another file names.
- `scan_output`: turns on the scan in the [product guard's Git hooks](https://github.com/RavenEibu/wayslate/tree/main/modules/product-guard). A commit then stops when it adds one of your terms, a card number, a private key, a well-known token, an address with a password in it or a literal password, even one made up for a test. [What it finds and misses](gates.md).

`wayslate rules controls` shows what is in force, with fingerprints instead of your terms. The guard and the draft review apply after you [connect the hooks](client-hooks.md). In a code repository with a [companion folder](storage-git.md#companion-vs-inline-layout), the table of the companion counts, and so does one in the repository's own `CONTEXT.toml`. When that folder is gone, the guard lets only reads pass, because nobody knows what it protects.

A mistake in these files opens nothing. The error names the file and the key. Until you fix it, the guard lets only reads pass, and a reply is held once with the reason. In your own file, write every key below `[controls]`. A file without that line was ignored before `0.25.0`, so it protected nothing. It is an error now.

### Commit and branch format

Each field has a fixed kind (`one_of`, `word`, `ticket` or `text`), and square brackets mark an optional part. Check it with [`wayslate gate message` and `gate branch`](gates.md#commit-and-branch-formats).

```text
[commit_format]
commit = "{type}[({scope})]: {summary}"
branch = "{type}/{summary}"
max_subject = 72

[commit_format.fields]
type = { one_of = ["feat", "fix", "docs"] }
scope = { kind = "word" }
summary = { kind = "text" }
```

## 5. `[pr_check]` (files that count as rules)

[`wayslate pr-check`](gates.md#rule-changes-in-a-pull-request) already knows the rule files of Wayslate and of AI clients, and the files that run your checks. This optional table in `CONTEXT.toml` adds your own. Nothing takes a file off the list. For a check on GitHub or GitLab, the table has to be in the code repository, because the forge does not see a companion folder. A `CONTEXT.toml` with only such tables does not cut the repository off from its companion.

```text
[pr_check]
protect = ["docs/policy.md", "prompts/**", "*.rules"]
```

A name without a slash matches in every folder. A path with a slash starts at the root. `*` stays inside a folder and `**` crosses folders. With a mistake in the table, every file counts until you fix it.
