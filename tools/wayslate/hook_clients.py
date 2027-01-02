"""The one table of AI clients: their names, folders, rules and skills, MCP entry, stop answer, and hooks.

`hooks`, `sync`, `start`, `connect`, `mcp --install`, `goal` and `init --adapters` all read it, so one client has one set of folders
wherever it is named. Data and small path functions only, and nothing imported from Wayslate, so that every module can read
it. A new client is a new row; hooks.py and the guard never name one.

In CLIENTS, the rows for hooks, one marked `verified: False` is written from the client's documentation and not yet checked
against the installed program, so installing it needs --accept-unverified; read the --dry-run diff first. All four rows ran
inside the real programs on Linux: Claude Code 2.1.358, Codex 0.179.0, Gemini CLI 0.74.1 and Antigravity CLI 1.6.4.
tests/test_live_clients.py repeats the first three with a scripted model. Codex trusts a hook only after the person approves
it in Codex itself.

pi has no row, because it has no JSON hook file: it loads JavaScript or TypeScript extensions. A row would write a table
that pi ignores and report it as connected. clients/pi/ holds an extension that runs the same hooks instead.
"""
import os
from pathlib import Path
import sys

# ---- Names ----

# Other names for a client -> its name in this file, in `config/providers.toml` and in what the commands print.
ALIASES = {"claude-code": "claude", "gemini": "gemini-cli", "agy": "antigravity"}
# In `sync` and `config/providers.toml`, "gemini" stays both clients that share ~/.gemini: older releases had one profile.
LEGACY_ALIASES = {"gemini": ("gemini-cli", "antigravity")}
EVERY_CLIENT = "all"  # what `--client` and `--install` take for all of them


def canonical(name):
    """The name of a client in this file. An unknown name comes back as it is, for the caller to refuse."""
    return ALIASES.get(name, name)


# ---- Folders. A variable that a client reads for itself counts here too ----

def _folder(variable, default):
    """The folder that the person chose with this variable, or the usual one inside their home folder."""
    chosen = os.environ.get(variable)
    return Path(chosen).expanduser() if chosen else Path.home() / default


def claude_folder():
    return _folder("CLAUDE_CONFIG_DIR", ".claude")


def codex_folder():
    return _folder("CODEX_HOME", ".codex")


def gemini_folder():
    """GEMINI_CLI_HOME takes the place of the home folder, and Gemini CLI makes its .gemini inside it."""
    return _folder("GEMINI_CLI_HOME", "") / ".gemini"


def antigravity_folder():
    """Antigravity shares the usual folder of Gemini CLI, and does not read that program's variable."""
    return Path.home() / ".gemini"


def antigravity_legacy_skills():
    """The directory older releases linked skills into, before Antigravity had a shared one."""
    return antigravity_folder() / "antigravity-cli" / "skills"


def opencode_folder():
    return _folder("XDG_CONFIG_HOME", ".config") / "opencode"


def copilot_folder():
    return _folder("COPILOT_HOME", ".copilot")


def _config_folder(name):
    return _folder("XDG_CONFIG_HOME", ".config") / name


def zed_folder():
    """Where Zed keeps the instructions of the person. Its settings can be elsewhere: see MCP."""
    return _desktop_folder("Zed") if os.name == "nt" else Path.home() / ".config" / "zed"


def devin_cli_folder():
    return _desktop_folder("devin") if os.name == "nt" else Path.home() / ".config" / "devin"


def goose_folder():
    return _desktop_folder("Block") / "goose" / "config" if os.name == "nt" else Path.home() / ".config" / "goose"


def pi_folder():
    return _folder("PI_CODING_AGENT_DIR", ".pi/agent")


def shared_agents_file():
    """A rules file that belongs to no single client. Cline and Warp both read it in every project."""
    return Path.home() / ".agents" / "AGENTS.md"


def _desktop_folder(name):
    """Where a desktop program keeps its settings on this system."""
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / name
    if os.name == "nt":
        return _folder("APPDATA", "AppData/Roaming") / name
    return Path.home() / ".config" / name


# ---- Which clients are on this machine ----

def _antigravity_installed():
    base = antigravity_folder()
    if (base / "antigravity").is_dir() or (base / "config").is_dir():
        return True
    # Older releases created antigravity-cli/skills themselves, even without the client.
    # Only contents that Wayslate did not put there show that the client is installed.
    legacy = antigravity_legacy_skills()
    if not legacy.parent.is_dir():
        return False
    if any(entry != legacy for entry in legacy.parent.iterdir()):
        return True
    return legacy.is_dir() and any(
        not entry.is_symlink() and not (entry / ".wayslate-managed").is_file() for entry in legacy.iterdir())


def _gemini_cli_installed():
    base = gemini_folder()
    own = ("settings.json", "installation_id", "oauth_creds.json", "google_accounts.json", "skills", "tmp", "history")
    if any((base / name).exists() for name in own):
        return True
    if base != antigravity_folder():
        return base.is_dir()
    return base.is_dir() and not (base / "antigravity-cli").is_dir() and not _antigravity_installed()


INSTALLED = {
    "claude": lambda: claude_folder().is_dir(),
    "codex": lambda: codex_folder().is_dir(),
    "gemini-cli": _gemini_cli_installed,
    "antigravity": _antigravity_installed,
    "cursor": lambda: (Path.home() / ".cursor").is_dir(),
    "windsurf": lambda: (Path.home() / ".codeium" / "windsurf").is_dir(),
    "opencode": lambda: opencode_folder().is_dir(),
    "copilot": lambda: copilot_folder().is_dir(),
    "claude-desktop": lambda: _desktop_folder("Claude").is_dir(),
    "vscode": lambda: (Path.home() / ".vscode").is_dir() or (_desktop_folder("Code") / "User").is_dir(),
    "zed": lambda: (Path.home() / ".config" / "zed").is_dir() or _desktop_folder("Zed").is_dir(),
    "amp": lambda: (Path.home() / ".config" / "amp").is_dir(),
    "cline": lambda: (Path.home() / ".cline").is_dir(),
    "continue": lambda: (Path.home() / ".continue").is_dir(),
    "crush": lambda: _config_folder("crush").is_dir(),
    # The desktop program was called Windsurf before. An older one keeps its own folder and its own row.
    "devin": lambda: (Path.home() / ".devin").is_dir() or devin_cli_folder().is_dir(),
    "factory": lambda: (Path.home() / ".factory").is_dir(),
    "goose": lambda: goose_folder().is_dir(),
    "junie": lambda: (Path.home() / ".junie").is_dir(),
    "kilo": lambda: _config_folder("kilo").is_dir(),
    "kiro": lambda: (Path.home() / ".kiro").is_dir(),
    "pi": lambda: pi_folder().is_dir(),
    "qwen": lambda: (Path.home() / ".qwen").is_dir(),
    "roo": lambda: (Path.home() / ".roo").is_dir(),
    "warp": lambda: (Path.home() / ".warp").is_dir() or (Path.home() / ".config" / "warp-terminal").is_dir(),
}

# ---- Skills, session logs and global rules: client -> (skills folder or None, log folders, rules file or None) ----
# Without a skills folder, the client gets the rules, and its skills through the MCP server or not at all. The rules files come
# from the documentation of each client, read in December 2026. docs/every-ai.md says which ones were also checked inside the
# real program, and tests/test_live_rules.py repeats those checks.

PROFILES = {
    "claude": lambda: (claude_folder() / "skills", (claude_folder() / "projects",), claude_folder() / "CLAUDE.md"),
    "codex": lambda: (codex_folder() / "skills", (codex_folder() / "sessions",), codex_folder() / "AGENTS.md"),
    "gemini-cli": lambda: (gemini_folder() / "skills", (), gemini_folder() / "GEMINI.md"),
    "antigravity": lambda: (antigravity_folder() / "config" / "skills", (), antigravity_folder() / "GEMINI.md"),
    # Cursor keeps user rules in its settings, not in a file.
    "cursor": lambda: (Path.home() / ".cursor" / "skills", (), None),
    "windsurf": lambda: (Path.home() / ".codeium" / "windsurf" / "skills", (),
                         Path.home() / ".codeium" / "windsurf" / "memories" / "global_rules.md"),
    "opencode": lambda: (opencode_folder() / "skills", (), opencode_folder() / "AGENTS.md"),
    "copilot": lambda: (copilot_folder() / "skills", (), copilot_folder() / "copilot-instructions.md"),
    "zed": lambda: (None, (), zed_folder() / "AGENTS.md"),
    "amp": lambda: (None, (), Path.home() / ".config" / "amp" / "AGENTS.md"),
    "cline": lambda: (None, (), shared_agents_file()),
    "continue": lambda: (None, (), Path.home() / ".continue" / "rules" / "wayslate.md"),
    "crush": lambda: (None, (), _config_folder("crush") / "CRUSH.md"),
    "devin": lambda: (None, (), Path.home() / ".devin" / "global_rules.md"),
    "factory": lambda: (None, (), Path.home() / ".factory" / "AGENTS.md"),
    "goose": lambda: (None, (), goose_folder() / "AGENTS.md"),
    "junie": lambda: (None, (), Path.home() / ".junie" / "AGENTS.md"),
    "kilo": lambda: (None, (), _config_folder("kilo") / "AGENTS.md"),
    "kiro": lambda: (None, (), Path.home() / ".kiro" / "steering" / "AGENTS.md"),
    "pi": lambda: (None, (), pi_folder() / "AGENTS.md"),
    "qwen": lambda: (None, (), Path.home() / ".qwen" / "QWEN.md"),
    "roo": lambda: (None, (), Path.home() / ".roo" / "rules" / "wayslate.md"),
    "warp": lambda: (None, (), shared_agents_file()),
}

# ---- The MCP server entry ----

def _plain_entry(command, args):
    return {"command": command, "args": args}


def _claude_server_file():
    # Without the variable, this file is next to the folder and not in it.
    return (claude_folder() if os.environ.get("CLAUDE_CONFIG_DIR") else Path.home()) / ".claude.json"


_VSCODE_SERVER = {"path": lambda: Path.cwd() / ".vscode" / "mcp.json", "key": "servers", "comments": True,
                  "entry": lambda command, args: {"type": "stdio", "command": command, "args": args},
                  "remote": {"address": "url", "fixed": {"type": "http"}, "variable": "${env:%s}"}}
# `key` is the table that holds the servers. `comments` says that the client accepts comments in its JSON. `former` is a file
# where an older release put the entry and that the client may not read.
# `remote` is the entry of a server that answers over HTTP on another machine: `address` is the key of its URL, and `fixed` what
# else the client needs. `variable` is how a header of this client names an environment variable, and `variable_key` a key that
# takes the bare name. With neither, the client sends a header as it is written, so a token would have to stand in the file.
# Without `remote`, the file only takes servers that the client starts itself. The forms come from the documentation of each
# client, read in December 2026.
MCP = {
    "claude-desktop": {"path": lambda: _desktop_folder("Claude") / "claude_desktop_config.json", "key": "mcpServers"},
    "claude": {"path": _claude_server_file, "key": "mcpServers",
               "remote": {"address": "url", "fixed": {"type": "http"}, "variable": "${%s}"}},
    "codex": {"path": lambda: codex_folder() / "config.toml", "key": "mcp_servers", "format": "toml",
              "remote": {"address": "url", "variable_key": "bearer_token_env_var"}},
    "gemini-cli": {"path": lambda: gemini_folder() / "settings.json", "key": "mcpServers", "comments": True,
                   "remote": {"address": "httpUrl", "variable": "$%s"}},
    "antigravity": {"path": lambda: antigravity_folder() / "config" / "mcp_config.json", "key": "mcpServers",
                    "remote": {"address": "serverUrl"}},
    "cursor": {"path": lambda: Path.home() / ".cursor" / "mcp.json", "key": "mcpServers",
               "remote": {"address": "url", "fixed": {"type": "http"}, "variable": "${env:%s}"}},
    "windsurf": {"path": lambda: Path.home() / ".codeium" / "windsurf" / "mcp_config.json", "key": "mcpServers",
                 "remote": {"address": "serverUrl", "variable": "${env:%s}"}},
    "vscode": _VSCODE_SERVER,
    "copilot": _VSCODE_SERVER,  # here, Copilot is the one inside VS Code. In `sync`, it is the command-line program
    "opencode": {"path": lambda: opencode_folder() / "opencode.json", "key": "mcp", "comments": True,
                 "former": lambda: Path.home() / ".config" / "opencode" / "opencode.json",  # before 0.26, also with the variable
                 "entry": lambda command, args: {"type": "local", "command": [command, *args]},
                 "remote": {"address": "url", "fixed": {"type": "remote"}, "variable": "{env:%s}"}},
    "zed": {"path": lambda: Path.home() / ".config" / "zed" / "settings.json", "key": "context_servers", "comments": True,
            "entry": lambda command, args: {"command": {"path": command, "args": args}},
            "remote": {"address": "url"}},
}
# In `mcp`, Copilot is the one inside another client, whose entry it shares. Its folder and everything else here belong to the
# command-line program, so looking for clients on a machine leaves this entry out.
SHARED_MCP = {"copilot": "vscode"}
# `mcp --install` lists and prints this name. Changing it would break scripts, and both names work in every command.
MCP_NAMES = {"claude": "claude-code"}


def mcp_name(name):
    """The name that `mcp` uses for a client, from any of its names."""
    name = canonical(name)
    return MCP_NAMES.get(name, name)


def mcp_target(name):
    """The row of a client in MCP, with every field filled in."""
    row = MCP[canonical(name)]
    return {"format": "json", "comments": False, "entry": _plain_entry, "remote": None, "former": lambda: None, **row,
            "path": row["path"]()}


def mcp_installed():
    """The clients of MCP that are on this machine, each entry once."""
    return [name for name in MCP if name not in SHARED_MCP and INSTALLED[name]()]


# ---- The answer with which a stop hook asks the client to go on, and the project files that point it to the bootstrap ----

STOP_DECISIONS = {"antigravity": "continue", "agy": "continue", "gemini-cli": "deny", "claude": "block", "codex": "block"}
# These read AGENTS.md, CLAUDE.md or GEMINI.md, which every full workspace has. The others need a file of their own.
CORE_ADAPTER_CLIENTS = ("claude", "codex", "gemini-cli", "antigravity", "opencode")
EXTRA_ADAPTER_FILES = {"copilot": ".github/copilot-instructions.md", "cursor": ".cursor/rules/wayslate.mdc",
                       "windsurf": ".windsurf/rules/wayslate.md"}

# ---- Hooks ----

# neutral event -> (client event name, default matcher or None)
_GROUPED_EVENTS = {
    "before-tool": ("PreToolUse", None),
    "prompt": ("UserPromptSubmit", None),
    "session-start": ("SessionStart", "startup|resume|clear"),
    "after-compact": ("SessionStart", "compact"),
    "stop": ("Stop", None),
}
# No "after-compact": PreCompress comes before the summary and takes no text for the model. The rules files of this client,
# such as GEMINI.md, go with every request, so a compaction does not lose them.
_GEMINI_EVENTS = {"before-tool": ("BeforeTool", None), "prompt": ("BeforeAgent", None),
                  "session-start": ("SessionStart", None), "stop": ("AfterAgent", None)}


# No "after-compact": Antigravity has no compaction hook event. PreToolUse uses a matcher group; SessionStart, PreInvocation
# and Stop take a flat list of command handlers inside a top-level named hook key in ~/.gemini/config/hooks.json.
_ANTIGRAVITY_EVENTS = {
    "before-tool": ("PreToolUse", "*"),
    "prompt": ("PreInvocation", None),
    "session-start": ("SessionStart", None),
    "stop": ("Stop", None),
}


CLIENTS = {
    "claude": {
        "label": "Claude Code",
        "path": lambda: claude_folder() / "settings.json",
        "events": _GROUPED_EVENTS,
        "timeout_key": "timeout",
        "timeout_scale": 1,
        "decision": "claude",
        "context_limit": 9000,
        "verified": True,
    },
    # Its `apply_patch` tool has the patch in `command`. It also takes one out of a shell command and applies it by itself. No
    # hook hears what it types into a program that already runs (`write_stdin`).
    "codex": {
        "label": "Codex",
        "path": lambda: codex_folder() / "hooks.json",
        "events": _GROUPED_EVENTS,  # not PostCompact: Codex ignores the text that a hook prints there
        "timeout_key": "timeout",
        "timeout_scale": 1,
        "decision": "codex",
        "context_limit": 6000,
        "verified": True,
    },
    "gemini-cli": {
        "label": "Gemini CLI",
        "path": lambda: gemini_folder() / "settings.json",
        "events": _GEMINI_EVENTS,
        "timeout_key": "timeout",
        "timeout_scale": 1000,  # milliseconds
        "decision": "gemini-cli",
        "context_limit": 8000,
        "context_format": "json",  # it shows plain text to the person as a notice, and the model never sees it
        "verified": True,
    },
    # User/workspace PreToolUse hooks fail open on non-zero exit, so denials exit 0 with {"decision": "deny", "reason": ...}
    # and the installed command adds a shell fallback if the launcher fails. Input typed into a running task across several
    # send_input calls can still evade a text check.
    "antigravity": {
        "label": "Antigravity",
        "path": lambda: antigravity_folder() / "config" / "hooks.json",
        "layout": "named",
        "section": "wayslate",
        "flat_events": frozenset({"SessionStart", "PreInvocation", "PostInvocation", "Stop"}),
        "events": _ANTIGRAVITY_EVENTS,
        "timeout_key": "timeout",
        "timeout_scale": 1,
        "decision": "antigravity",
        "context_limit": 9000,
        "context_format": "inject-steps",  # strict protojson: {"injectSteps": [{"systemMessage": {"systemMessage": ...}}]}
        "guard_format": "json-decision",
        "verified": True,
    },
}


def hooks_installed():
    """The clients on this machine that run hooks."""
    return [name for name in CLIENTS if INSTALLED[name]()]


# Which environment variables and workspace files belong to which agent. The guard reads these as data.
MARKERS = {
    "generic": {"env": ("WAYSLATE_AGENT_SESSION",), "settings": (".git", ".mcp.json")},
    "claude": {"env": ("CLAUDECODE",), "env_prefixes": ("CLAUDE_CODE_",), "settings": (".claude",),
               # Documented settings that people export themselves. A session always has CLAUDECODE and others next to them.
               "static_env": tuple(f"CLAUDE_CODE_{name}" for name in (
                   "USE_BEDROCK", "USE_VERTEX", "USE_FOUNDRY", "API_KEY_HELPER_TTL_MS", "DISABLE_NONESSENTIAL_TRAFFIC",
                   "DISABLE_TERMINAL_TITLE", "EFFORT_LEVEL", "ENABLE_TELEMETRY", "GIT_BASH_PATH", "MAX_OUTPUT_TOKENS",
                   "OAUTH_TOKEN", "SHELL", "SUBAGENT_MODEL"))},
    "codex": {"env_prefixes": ("CODEX_",), "settings": (".codex",), "static_env": ("CODEX_HOME",)},
    "gemini-cli": {"env": ("GEMINI_CLI",), "settings": (".gemini",)},
    "antigravity": {"env_prefixes": ("ANTIGRAVITY_",), "settings": (".agents", ".agent"),
                    "static_env": ("ANTIGRAVITY_CLI_ALIAS",)},
    # Seen in commands run by pi 1.7.0 and 1.11.0. Only this exact name marks a session: people export other PI_ settings.
    "pi": {"env": ("PI_CODING_AGENT",), "settings": (".pi",)},
    "t3code": {"env": ("T3CODE_THREAD_ID",), "env_prefixes": ("T3CODE_",)},
    "cursor": {"settings": (".cursor",)},
    "vscode": {"settings": (".vscode",)},
    "windsurf": {"settings": (".windsurf",)},
    "opencode": {"settings": (".opencode", "opencode.json", "opencode.jsonc")},
    "copilot": {"settings": (".github/copilot-instructions.md",)},
}

# Lines that agents add to commit messages and that no project wants: patterns for the footer check, as data.
ATTRIBUTION_SIGNATURES = (r"noreply@anthropic\.com", r"claude\.com/claude-code")
