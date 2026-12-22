"""Tool-call guard for agent sessions: keep the gate's own surface read-only.

Best-effort layer. The operating system must still deny the agent write access
to the approval state, Git hooks and workspace settings.
"""
import json
import os
from pathlib import Path
import re
import sys

AGENT_ENV = {"CLAUDECODE", "T3CODE_THREAD_ID", "GEMINI_CLI", "WAYSLATE_AGENT_SESSION"}
AGENT_ENV_PREFIXES = ("CODEX_", "CLAUDE_CODE_", "T3CODE_")
# Settings people export in their own shell profile. They say nothing about a running session.
# Match exact names only: an unknown prefixed variable still counts as a session.
STATIC_CONFIG_ENV = {"CODEX_HOME", "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY"}
# Directories and files that configure agents or hooks inside a workspace.
SETTINGS = (".git", ".claude", ".codex", ".gemini", ".cursor", ".vscode", ".mcp.json")
READ_ONLY = {"read", "grep", "glob", "ls", "list", "view", "search", "websearch", "webfetch"}
SHELL_HINTS = ("bash", "shell", "exec", "command", "terminal", "run")
PATH_KEYS = ("file_path", "path", "notebook_path", "paths", "file", "files")
DANGEROUS_COMMAND = re.compile(
    r"\bgate\s+approve\b|hookspath|--no-verify|\.git/hooks|core\.hooks", re.IGNORECASE
)


def in_agent_session(environ=None):
    environ = os.environ if environ is None else environ
    return any(k in AGENT_ENV or (k.startswith(AGENT_ENV_PREFIXES) and k not in STATIC_CONFIG_ENV)
               for k in environ)


def _inside(path, base):
    return path == base or base in path.parents


def protected_paths(root, state, extra=()):
    root = Path(root).resolve()
    paths = [Path(state).resolve(), *(Path(p).resolve() for p in extra)]
    paths += [(root / name).resolve() for name in SETTINGS]
    return paths


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


def decide(event, root, state, extra=()):
    """Return a denial reason, or None when the call may proceed."""
    if not isinstance(event, dict) or not isinstance(event.get("tool_input", {}), dict):
        return "Unrecognized tool call"
    name = str(event.get("tool_name", "")).lower()
    if name in READ_ONLY:
        return None
    root, tool_input = Path(root).resolve(), event.get("tool_input", {})
    blocked = protected_paths(root, state, extra)
    base = Path(event.get("cwd") or root)
    for key in PATH_KEYS:
        for raw in _strings(tool_input.get(key)):
            target = (base / raw).resolve()
            if any(_inside(target, area) for area in blocked):
                return "Protected path"
    texts = list(_strings(tool_input))
    names = [re.compile(r"(?<![\w.-])" + re.escape(n) + r"(?![\w-])") for n in SETTINGS]
    if any(hint in name for hint in SHELL_HINTS) or "command" in tool_input:
        for text in texts:
            if DANGEROUS_COMMAND.search(text):
                return "Protected command"
            if any(n.search(text) for n in names):
                return "Protected path"
    for text in texts:
        if any(str(area) in text for area in blocked):
            return "Protected path"
    return None


def run(args):
    try:
        event = json.load(sys.stdin)
    except ValueError:
        event = None
    reason = decide(event, args.root, args.state, args.protect)
    if reason:
        print(reason + ": the gate surface is read-only for agents.", file=sys.stderr)
        return 2
    return 0


def add_arguments(parser):
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--protect", type=Path, action="append", default=[])
