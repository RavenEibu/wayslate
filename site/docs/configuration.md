# Configuration files

> Find the settings that control your workspace, search roots, provider connections and team checkout.

HTML page: `configuration.html`

## Where configuration lives

| File | Location | Purpose |
| --- | --- | --- |
| `CONTEXT.toml` | Project root | Machine-readable project identity, aliases, entry files, registered routes, and linked `[[sources]]`. |
| `storage-connector.json` | Project root | BYO-Storage backend descriptor (`wayslate-storage-connector/v1`). |
| `deployment.json` | Project root | Deployment topology (`INDIVIDUAL_WORK` vs. `GIT_REVIEWED_TEAM`) and per-user language settings. |
| `config/knowledge.toml` | `$WAYSLATE_HOME` | Indexed repository roots, glob includes/excludes, and `shared`/`private` visibility. |
| `config/humans.toml` | `$WAYSLATE_HOME` | Per-user language preferences (`auto` or BCP 47 tag). |
| `config/providers.toml` | `$WAYSLATE_HOME` | Per-provider skill symlink directories and session log paths. |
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

## 2. `providers.toml` (AI client skill mounts)

```text
# Installed clients are detected. Add a table to override one or opt out (enabled = false)
[providers.claude]
skills_dir = "~/.claude/skills"
session_log_dirs = ["~/.claude/projects"]

[providers.codex]
skills_dir = "~/.codex/skills"
session_log_dirs = ["~/.codex/sessions"]

[providers.gemini-cli]
skills_dir = "~/.gemini/skills"

[providers.antigravity]
skills_dir = "~/.gemini/config/skills"

# Cursor, Windsurf, OpenCode and Copilot also have built-in defaults.
# Add any other client with its own table
[providers.my-client]
skills_dir = "~/.my-client/skills"
rules_file = "~/.my-client/RULES.md"
```

An existing `[providers.gemini]` table still works and covers both Gemini CLI and Antigravity. Wayslate never creates directories for a client that is neither installed nor listed here.

`wayslate sync` links skills only. To also copy your approved `rules/user.md` into each client’s global rules file, preview `wayslate sync --rules --dry-run` and run it without `--dry-run`. It writes one marked block, keeps the rest of the file and skips symbolic links. `wayslate sync --rules --unsync` disconnects the clients and removes the block.

## 3. `knowledge.toml` & `humans.toml`

See [Cited Retrieval](knowledge.md) for full `knowledge.toml` root configuration and [Multi-Language (i18n)](i18n.md) for `humans.toml` precedence rules.
