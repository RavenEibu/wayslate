# Installation and home layout

> Where Wayslate stores rules, active skills, the optional skill catalog, lessons, and rebuildable caches.

- **For:** People who installed the command line and want to know what it created.
- **You get:** The layout of `~/.wayslate`, and how to move or upgrade it.

HTML page: `installation.html`

## Setting WAYSLATE_HOME

Install the package from PyPI with `pipx install wayslate` or `uv tool install wayslate`. It needs nothing besides Python, and it brings the core rules, contracts, templates, skills and replay cases. To work on Wayslate itself, run `pip install -e .` in a local clone.

Your own rules, skills and lessons live in your **Wayslate home**, the folder `~/.wayslate`. To keep them somewhere else, set `WAYSLATE_HOME` to another folder: a Git repository, a NAS or a folder that syncs to the cloud. After a move, run `wayslate hooks install` again: it writes the new folder into each [hook](client-hooks.md). The [MCP server](mcp-integration.md#connect-a-desktop-client) takes the folder from the variable, so set it where your AI app starts. `wayslate doctor . --home` warns when hooks read another home.

```text
export WAYSLATE_HOME="$HOME/.wayslate"
wayslate init-home
wayslate sync --dry-run
wayslate doctor . --home
```

When Git is available, initialization attempts to commit newly created home files. If you see a warning, inspect the home with `git status` before using `apply`. Use a dedicated private directory. A synced folder can expose indexed text and receipts even when Git ignores them.

## Home directory structure

```text
~/.wayslate/
├── config/
│   ├── autonomy.toml        # Skills that should not start on their own
│   ├── humans.toml          # Optional language override (default: auto)
│   ├── model.toml           # Optional: your model's window in tokens
│   ├── providers.toml       # Skill directories and session log paths
│   └── knowledge.toml       # Registered source roots / storage caches
├── rules/
│   ├── core.md              # Universal baseline (portable across updates)
│   ├── user.md              # Your rules (wayslate rules add ... --global)
│   ├── cards.toml           # Optional: short rules shown by topic
│   ├── controls.toml        # Optional: terms to refuse, repositories to protect
│   └── AGENTS.md            # Entry adapter referencing core.md + user.md
├── skills/                  # 36 active skills linked into AI providers
├── catalog/                 # 102 inactive catalog skills (activate on demand)
├── library.md               # Notes about your tools and models
├── learning/
│   ├── inbox/               # Unreviewed lessons from wayslate learn
│   ├── proposals/           # Patches waiting for human approval
│   ├── decisions/           # Review history
│   ├── applied/             # Approved and applied history
│   └── routing.jsonl        # Model routing audit log
└── .wayslate-state/         # Index, receipts, locks, goals, journal and companions.toml
                             # (which code repo uses which -context folder)
```

You create the files marked optional. [Configuration files](configuration.md#4-model-controls-and-commit_format) shows what goes in `model.toml` and `controls.toml`, and [the starter templates](examples.md) include a `cards.toml` to copy.

**Safe to run again**

Re-running `wayslate init-home` preserves your customized `rules/user.md` and custom skills. It creates only missing files.

## Upgrade to a newer version

```text
pipx upgrade wayslate          # or: uv tool upgrade wayslate
wayslate upgrade --dry-run
wayslate upgrade
```

**Then restart your AI apps.** A running [MCP server](mcp-integration.md) notices edited files on its own, but it keeps the old Wayslate code until it starts again. The search index needs nothing: the next question rebuilds it if the new version requires it.
