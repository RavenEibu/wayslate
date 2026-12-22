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
SETTINGS = (".git", ".claude", ".codex", ".gemini", ".cursor", ".vscode", ".windsurf", ".opencode",
            "opencode.json", "opencode.jsonc", ".mcp.json", ".github/copilot-instructions.md")
READ_ONLY = {"read", "grep", "glob", "ls", "list", "view", "search", "websearch", "webfetch"}
SHELL_HINTS = ("bash", "shell", "exec", "command", "terminal", "run")
# Compared without case or underscores: clients spell the same field as file_path, filePath or TargetFile.
PATH_KEYS = {"filepath", "path", "notebookpath", "paths", "file", "files", "filename", "targetfile",
             "absolutepath", "oldpath", "newpath", "destination"}
# Hook payload fields per client. Only one spelling of each may appear in an event.
NAME_KEYS = ("tool_name", "toolName", "tool", "agent_action_name")
INPUT_KEYS = ("tool_input", "toolInput", "toolArgs", "tool_info", "arguments", "args", "input")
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


def _path_values(value):
    """Yield every string under a path-like key, at any depth (batched edits nest their targets)."""
    if isinstance(value, dict):
        for key, item in value.items():
            if str(key).replace("_", "").lower() in PATH_KEYS:
                yield from _strings(item)
            else:
                yield from _path_values(item)
    elif isinstance(value, list):
        for item in value:
            yield from _path_values(item)


def normalize(event):
    """Return {tool_name, tool_input, cwd} from any supported client shape, or None if ambiguous."""
    if not isinstance(event, dict):
        return None
    names = [event[key] for key in NAME_KEYS if key in event]
    inputs = [event[key] for key in INPUT_KEYS if key in event]
    if len(names) != 1 or len(inputs) > 1:
        return None
    event = {"tool_name": names[0], "tool_input": inputs[0] if inputs else None, "cwd": event.get("cwd")}
    if not (isinstance(event.get("tool_name"), str) and event["tool_name"].strip()):
        return None
    if isinstance(event["tool_input"], str):  # Copilot sends its arguments as JSON text
        try:
            event["tool_input"] = json.loads(event["tool_input"])
        except ValueError:
            return None
    if not inputs and event["tool_name"].strip().lower() in READ_ONLY:
        event["tool_input"] = {}
    if not isinstance(event["tool_input"], dict) or not isinstance(event["cwd"], (str, type(None))):
        return None
    event["tool_name"] = event["tool_name"].strip().lower()
    return event


def decide(event, root, state, extra=()):
    """Return a denial reason, or None when the call may proceed."""
    event = normalize(event)
    if event is None:
        return "Unrecognized tool call"
    name = event["tool_name"]
    if name in READ_ONLY:
        return None
    root, tool_input = Path(root).resolve(), event["tool_input"]
    blocked = protected_paths(root, state, extra)
    # Some clients put the directory inside the tool input. The agent controls that one,
    # so it adds a reading of each relative path and never replaces the event's own.
    bases = [Path(event["cwd"] or root)]
    if isinstance(tool_input.get("cwd"), str):
        bases.append(bases[0] / tool_input["cwd"])
    for raw in _path_values(tool_input):
        if any(_inside((base / raw).resolve(), area) for base in bases for area in blocked):
            return "Protected path"
    texts = list(_strings(tool_input))
    # A shell can change directory first, so match a nested file by its own name.
    names = [re.compile(r"(?<![\w.-])" + re.escape(Path(n).name) + r"(?![\w-])") for n in SETTINGS]
    if any(hint in name for hint in SHELL_HINTS) or not {"command", "command_line"}.isdisjoint(tool_input):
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
    try:
        reason = decide(event, args.root, args.state, args.protect)
    except (OSError, RuntimeError, TypeError, ValueError):
        # A hook that crashes lets the call through, so an unreadable event is a denial.
        reason = "Unrecognized tool call"
    if reason:
        print(reason + ": the gate surface is read-only for agents.", file=sys.stderr)
        return 2
    return 0


def add_arguments(parser):
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--protect", type=Path, action="append", default=[])
