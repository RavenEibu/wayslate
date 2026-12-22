# Configuration files

> Find the settings that control your workspace, search roots, provider connections and team checkout.

HTML page: `configuration.html`

## Where configuration lives

| File | Location | Purpose |
| --- | --- | --- |
| `CONTEXT.toml` | Project root | Machine-readable project identity, aliases, entry files, registered routes, and linked `[[sources]]`. |
| `storage-connector.json` | Project root | BYO-Storage backend descriptor (`wayslate-storage-connector/v1`). |
| `RULES.md` | Project root | Rules for this project, in plain Markdown. Add one with `wayslate rules add "RULE" --workspace DIR`. |
| `deployment.json` | Project root | Optional (`--full` or team mode). Deployment topology (`INDIVIDUAL_WORK` vs. `GIT_REVIEWED_TEAM`) and per-user language settings. |
| `config/knowledge.toml` | `$WAYSLATE_HOME` | Indexed repository roots, glob includes/excludes, `shared`/`private` visibility, and `auto_update`. |
| `config/autonomy.toml` | `$WAYSLATE_HOME` | Skills that should [not start on their own](proactive-loop.md#choose-what-runs-on-its-own). Everything is on by default. |
| `config/humans.toml` | `$WAYSLATE_HOME` | Who works here: login, display name, aliases and language (`auto` or BCP 47 tag). Names can use any script. |
| `config/providers.toml` | `$WAYSLATE_HOME` | Where each AI client keeps skills, global rules and session logs. Only needed to override a default or opt out. |
| `rules/user.md` | `$WAYSLATE_HOME` | Your personal rules for every project. Upgrades never change it. |
| `.wayslate-state/companions.toml` | `$WAYSLATE_HOME` | Private map from each code repository to its `<project>-context` folder. `wayslate start` writes it. |
| `projects.toml` | Current directory or `$WAYSLATE_HOME/config/` | Git repositories for `wayslate fleet`. An explicit `--registry` takes precedence. |
| `config/hosts.toml` | `$WAYSLATE_HOME` | Optional user-defined local host probes and peer definitions for `wayslate where`. |
| `.git/wayslate-team.toml` | Git clone-local | Cooperative team hooks, contributor branch prefix, and single-checkout guard state. |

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

For a code project, `wayslate start` creates a sibling `atlas-context` folder and adds this link to its `CONTEXT.toml`:

```text
[[sources]]
id = "atlas-code"
project = "atlas"
repository = "atlas"
path = "../atlas"
role = "code_repository"
```

The code repository itself gets no new files. `check`, `doctor`, `route`, `ask`, and `rules` find the companion from the code repository, its subfolders, and its linked worktrees. If an AI client only opens the code folder, add `--link-code-pointer`. It writes a local `AGENTS.md` that Git ignores and that points to the companion.

## 2. `providers.toml` (AI client skill mounts)

Most people never edit this file. Wayslate finds installed clients and treats them all the same. These are the built-in locations, in alphabetical order:

| Client | Skills folder | Global rules file (`sync --rules`) |
| --- | --- | --- |
| `antigravity` | `~/.gemini/config/skills` | `~/.gemini/GEMINI.md` (shared with `gemini-cli`) |
| `claude` | `~/.claude/skills` | `~/.claude/CLAUDE.md` |
| `codex` | `~/.codex/skills` | `~/.codex/AGENTS.md` |
| `copilot` | `~/.copilot/skills` | `~/.copilot/copilot-instructions.md` |
| `cursor` | `~/.cursor/skills` | None. Set user rules inside Cursor. |
| `gemini-cli` | `~/.gemini/skills` | `~/.gemini/GEMINI.md` (shared with `antigravity`) |
| `opencode` | `~/.config/opencode/skills` | `~/.config/opencode/AGENTS.md` |
| `windsurf` | `~/.codeium/windsurf/skills` | `~/.codeium/windsurf/memories/global_rules.md` |

Zed and other MCP clients connect through [the MCP server](mcp-integration.md). Web chats and local models without file access work from the files you paste or attach.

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

`wayslate sync` links skills only. To also copy the core rules, the automatic triggers and your approved `rules/user.md` into each client’s global rules file, accept the offer at the end of `wayslate start`, or preview `wayslate sync --rules --dry-run` and run it without `--dry-run`. It writes one marked block, keeps the rest of the file and skips symbolic links. The rules are capped at 16,000 bytes (5,000 for Windsurf), and the newest ones are kept. When two clients share a file, the block stays until the last one disconnects. `wayslate sync --rules --unsync` disconnects the clients and removes the block. See [Self-learning and review](learning.md).

## 3. `knowledge.toml`, `humans.toml` and `autonomy.toml`

See [Cited Retrieval](knowledge.md) for full `knowledge.toml` root configuration and [Multi-Language (i18n)](i18n.md) for `humans.toml` precedence rules. `autonomy.toml` is explained under [Choose what runs on its own](proactive-loop.md#choose-what-runs-on-its-own).
