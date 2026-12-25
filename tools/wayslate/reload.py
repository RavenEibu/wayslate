"""Hand the standing rules back to a model at session start and after compaction, within a byte limit.

Order of claim on the space: the invariant floor (always whole), a line that names AI_BOOTSTRAP.md, the project's rules,
then your own, newest first, and a short state file. Nothing is summarized and the floor is never cut.
"""
from pathlib import Path
import sys

from . import floor, journal, rule_blocks
from .common import home, workspace_entries, workspace_profile
from .standing_rules import advising_workspace, rules_path

EVENTS = {"start": "session start", "compact": "after compaction"}
DEFAULT_LIMIT = 2400
STATE_LIMIT = 2048  # a longer state file is only named, and the model opens it


def _read(path):
    try:
        return path.read_bytes().decode("utf-8-sig").replace("\r\n", "\n").strip()
    except FileNotFoundError:
        return ""


def _fit(label, path, room):
    """Return (block, bytes used) for one rules file, keeping the newest rules that fit."""
    text = "\n".join(line for line in _read(path).splitlines() if not line.startswith("# ")).strip()
    if not text or room <= len(label.encode()) + 8:
        return "", 0
    if rule_blocks.has_secret(text):
        rule_blocks.warn(f"{path.name} may contain a secret value, so it was not reloaded")
        return "", 0
    rules = rule_blocks.split_rules(text)
    kept, count = rule_blocks.newest_rules(rules, room - len(label.encode()) - 8)
    if not count:
        return "", 0
    note = f" (newest {count} of {len(rules)})" if count < len(rules) else ""
    block = f"\n## {label}{note}\n{kept}\n"
    return block, len(block.encode("utf-8"))


def _state_file(workspace):
    try:
        name = workspace_entries(workspace).get("context.md")
    except ValueError as error:  # two spellings of the file. The rules have to arrive all the same
        rule_blocks.warn(error)
        return None
    return workspace / name if name else None


def _first_reads(event, workspace, state=None):
    """Name the files that a session starts from, so that nobody has to ask for them."""
    names = [f"`{path.name}`" for path in (workspace / "AI_BOOTSTRAP.md", state) if path is not None and path.is_file()]
    if not names:
        return ""
    start, end = ("FIRST read", ", unless you already see") if event == "start" else ("Read", " again, unless you still see")
    line = f"{start} {' and '.join(names)} in {workspace}{end} the text. Do it before you answer, without being asked.\n"
    if event == "start" and journal.pending(workspace):
        from .hooks import launcher
        line += ("A turn here has no end in the journal: it was cut off, or another session still works on it. Run "
                 f"`{' '.join(launcher())} journal`, check the files, and ask before you continue that work.\n")
    return line + "\n"


def _state(path, room):
    """The state file, whole or not at all: a part would pass for the whole."""
    try:
        text = _read(path) if path else ""
    except (OSError, ValueError):
        return ""
    if not text or rule_blocks.has_secret(text):
        return ""
    block = f"\n## Where we left off (`{path.name}`)\n{text}\n"
    return block if len(block.encode("utf-8")) <= min(room, STATE_LIMIT) else ""


def build(event, limit, workspace=None, root=None):
    root = root or home()
    profile = (workspace_profile(workspace) or "full") if workspace else "full"
    invariant = floor.render(workspace, root=root, profile=profile)
    header = f"Wayslate standing rules ({EVENTS[event]}). A project's stricter rule wins.\n\n"
    used = len((header + invariant).encode("utf-8"))
    if used > limit:
        raise ValueError(f"The invariant floor needs {used} bytes; raise --limit")
    state = _state_file(workspace) if workspace else None
    first = _first_reads(event, workspace, state) if workspace else ""
    if used + len(first.encode("utf-8")) > limit:
        first, state = "", None
    out, used = header + invariant, used + len(first.encode("utf-8"))
    for label, path in (("Project rules", rules_path(workspace) if workspace else None),
                        ("Your rules", root / "rules" / "user.md")):
        if path is None:
            continue
        block, size = _fit(label, path, limit - used)
        out, used = out + block, used + size
    block = _state(state, limit - used)
    if block:  # it comes along, so the line above it need not name it
        first = _first_reads(event, workspace)
    return first + out + block


def run(args):
    workspace = args.workspace or advising_workspace(Path.cwd())
    try:
        text = build(args.event, args.limit, workspace.resolve() if workspace else None)
    except ValueError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    print(text, end="")
    return 0


def add_arguments(parser):
    parser.add_argument("--event", choices=sorted(EVENTS), default="start")
    parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT, help="most bytes to print (the client's limit)")
    parser.add_argument("--workspace", type=Path, help="workspace to read RULES.md from (default: the nearest one)")
