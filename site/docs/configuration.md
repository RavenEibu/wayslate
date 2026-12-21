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
# Built-in defaults (override or disable any entry with enabled = false)
[providers.claude]
skills_dir = "~/.claude/skills"
session_log_dirs = ["~/.claude/projects"]

[providers.codex]
skills_dir = "~/.codex/skills"
session_log_dirs = ["~/.codex/sessions"]

[providers.gemini]
skills_dir = "~/.gemini/antigravity-cli/skills"

# Add any other client (OpenCode, Copilot, local MCP host)
[providers.opencode]
skills_dir = "~/.config/opencode/skills"
```

## 3. `knowledge.toml` & `humans.toml`

See [Cited Retrieval](knowledge.md) for full `knowledge.toml` root configuration and [Multi-Language (i18n)](i18n.md) for `humans.toml` precedence rules.
