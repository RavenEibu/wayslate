"""Client table for hooks: where each client keeps its hooks and what it calls the events.

Data only. A new client is a new row; hooks.py and the guard never name one. A row marked `verified: False` is
written from the client's documentation and not yet checked against the installed program, so installing it needs
--accept-unverified; read the --dry-run diff first.

All three rows ran inside the real programs on Linux, in their modes without a screen and with a scripted model: Claude Code
2.1.358, Codex 0.179.0 and Gemini CLI 0.74.1. tests/test_live_clients.py repeats that on request. Codex trusts a hook only
after the person approves it in Codex itself.

pi has no row, because it has no JSON hook file: it loads JavaScript or TypeScript extensions. A row would write a table
that pi ignores and report it as connected. clients/pi/ holds an extension that runs the same hooks instead.
"""
import os
from pathlib import Path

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


def _claude_path():
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or "~/.claude").expanduser() / "settings.json"


def _codex_path():
    return Path(os.environ.get("CODEX_HOME") or "~/.codex").expanduser() / "hooks.json"


CLIENTS = {
    "claude": {
        "label": "Claude Code",
        "path": _claude_path,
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
        "path": _codex_path,
        "events": _GROUPED_EVENTS,  # not PostCompact: Codex ignores the text that a hook prints there
        "timeout_key": "timeout",
        "timeout_scale": 1,
        "decision": "codex",
        "context_limit": 6000,
        "verified": True,
    },
    "gemini-cli": {
        "label": "Gemini CLI",
        "path": lambda: Path("~/.gemini/settings.json").expanduser(),
        "events": _GEMINI_EVENTS,
        "timeout_key": "timeout",
        "timeout_scale": 1000,  # milliseconds
        "decision": "gemini-cli",
        "context_limit": 8000,
        "context_format": "json",  # it shows plain text to the person as a notice, and the model never sees it
        "verified": True,
    },
}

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
