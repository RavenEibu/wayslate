"""Hand the standing rules back to a model at session start and after compaction, within a byte limit.

Order of claim on the space: the invariant floor (always whole), then the project's rules, then your own,
newest first. Nothing is summarized and the floor is never cut.
"""
from pathlib import Path
import sys

from . import floor, rule_blocks
from .common import home, workspace_profile
from .standing_rules import nearest_workspace, rules_path

EVENTS = {"start": "session start", "compact": "after compaction"}
DEFAULT_LIMIT = 2400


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


def build(event, limit, workspace=None, root=None):
    root = root or home()
    profile = (workspace_profile(workspace) or "full") if workspace else "full"
    invariant = floor.render(workspace, root=root, profile=profile)
    header = f"Wayslate standing rules ({EVENTS[event]}). A project's stricter rule wins.\n\n"
    used = len((header + invariant).encode("utf-8"))
    if used > limit:
        raise ValueError(f"The invariant floor needs {used} bytes; raise --limit")
    out = header + invariant
    for label, path in (("Project rules", rules_path(workspace) if workspace else None),
                        ("Your rules", root / "rules" / "user.md")):
        if path is None:
            continue
        block, size = _fit(label, path, limit - used)
        out, used = out + block, used + size
    return out


def run(args):
    workspace = args.workspace or nearest_workspace(Path.cwd())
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
