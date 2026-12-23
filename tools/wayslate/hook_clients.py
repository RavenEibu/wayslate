"""Client table for hooks: where each client keeps its hooks and what it calls the events.

Data only. A new client is a new row; hooks.py never names one. Verify a row against the
installed client with `wayslate hooks install --dry-run` before relying on it.
"""
from pathlib import Path

# neutral event -> (client event name, default matcher or None)
_GROUPED_EVENTS = {
    "before-tool": ("PreToolUse", None),
    "prompt": ("UserPromptSubmit", None),
    "session-start": ("SessionStart", "startup|resume|clear"),
    "after-compact": ("SessionStart", "compact"),
    "stop": ("Stop", None),
}

CLIENTS = {
    "claude": {
        "label": "Claude Code",
        "path": Path("~/.claude/settings.json"),
        "events": _GROUPED_EVENTS,
        "timeout_key": "timeout",
    },
}
