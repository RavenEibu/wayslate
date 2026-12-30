"""Hand the standing rules back to a model at session start and after compaction, within a byte limit.

Order of claim on the space: the invariant floor (always whole), a line that names AI_BOOTSTRAP.md, a line about rules that
changed since the last session, the project's rules, then your own, newest first, and a short state file. Nothing is
summarized and the floor is never cut.
"""
import hashlib
import json
from pathlib import Path
import sys

from . import floor, journal, rule_blocks, rule_copies
from .cards import for_model, inject_steps, read_event
from .common import (atomic_write, event_folder, git_root, home, warn_missing_companion, workspace_entries,
                     workspace_profile)
from .standing_rules import advising_workspace, project_directory, rules_path

EVENTS = {"start": "session start", "compact": "after compaction"}
DEFAULT_LIMIT = 2400
STATE_LIMIT = 2048  # a longer state file is only named, and the model opens it
# What decides how a session works, in a project and in the Wayslate home.
WATCHED, WATCHED_HOME = ("AI_BOOTSTRAP.md", "RULES.md", "CONTEXT.toml"), ("rules/core.md", "rules/user.md")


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
    if workspace is None:
        return ""
    names = [f"`{path.name}`" for path in (workspace / "AI_BOOTSTRAP.md", state) if path is not None and path.is_file()]
    start, end = ("FIRST read", ", unless you already see") if event == "start" else ("Read", " again, unless you still see")
    return (f"{start} {' and '.join(names)} in {workspace}{end} the text. Do it before you answer, without being asked.\n"
            if names else "")


def _cut_off(event, workspace, folder):
    """Tell a new session about a turn without an end, also in a folder that has no context."""
    if event != "start" or not (workspace or folder) or not journal.enabled() or not journal.pending(
            workspace or git_root(folder) or folder.resolve()):
        return ""
    from .hooks import launcher, subprocess_quote
    return ("A turn here has no end in the journal: it was cut off, or another session still works on it. Run "
            f"`{subprocess_quote([*launcher(), 'journal'])}`, check the files, and ask before you continue that work.\n")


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


def _short_hash(data):
    return hashlib.sha256(data).hexdigest()[:16]


def _fingerprint(path):
    """Of a text, whatever a checkout does to it: a byte order mark, line endings and space around it do not count."""
    try:
        spelled = next((entry for entry in sorted(path.parent.iterdir()) if entry.name.casefold() == path.name.casefold()), path)
        return _short_hash(spelled.read_bytes().removeprefix(b"\xef\xbb\xbf").replace(b"\r\n", b"\n").strip())
    except (FileNotFoundError, NotADirectoryError):
        return ""


def changes(workspace, root):
    """Return (the rule files that changed since the last session, what to write down once this session was told).

    A project is compared with the last session in that project, and the home with the last session anywhere. The first
    session has nothing to compare with. A home that does not exist is not created.
    """
    changed, records = [], {}
    for folder, names, place in ((workspace, WATCHED, ""), (root, WATCHED_HOME, " in your Wayslate home")):
        if folder is None or not root.is_dir():
            continue
        now = {name: _fingerprint(folder / name) for name in names}
        record = root / ".wayslate-state" / "rules-seen" / f"{_short_hash(str(folder).encode('utf-8', 'replace'))}.json"
        try:
            before = json.loads(record.read_text(encoding="utf-8"))["files"]
        except (OSError, ValueError, KeyError, TypeError):
            before = None
        if before != now:
            records[record] = {"folder": str(folder), "files": now}
        if isinstance(before, dict):
            changed += [f"`{name}`{place}{'' if now[name] else ' (gone)'}"
                        for name in names if before.get(name) != now[name]]
    return changed, records


def build(event, limit, workspace=None, root=None, changed=(), folder=None, behind=0):
    root = root or home()
    profile = (workspace_profile(workspace) or "full") if workspace else "full"
    invariant = floor.render(workspace, root=root, profile=profile)
    header = f"Wayslate standing rules ({EVENTS[event]}). A project's stricter rule wins.\n\n"
    used = len((header + invariant).encode("utf-8"))
    if used > limit:
        raise ValueError(f"The invariant floor needs {used} bytes; raise --limit")
    state = _state_file(workspace) if workspace else None
    first, cut_off = _first_reads(event, workspace, state), _cut_off(event, workspace, folder)
    if used + len(first.encode("utf-8")) + 1 > limit:
        first, state = "", None
    if used + len((first + cut_off).encode("utf-8")) + 1 > limit:
        cut_off = ""
    used += len((first + cut_off).encode("utf-8")) + bool(first + cut_off)
    notice = (f"Changed since the last session: {', '.join(changed)}. Tell the person which, in one line.\n\n"
              if changed else "")
    if behind:
        notice += (f"{behind} {'copy' if behind == 1 else 'copies'} of the person's rules for other AI clients {'is' if behind == 1 else 'are'} "
                   "behind. Tell them to run `wayslate rules copies`.\n\n")
    if used + len(notice.encode("utf-8")) > limit:
        notice = ""
    out, used = notice + header + invariant, used + len(notice.encode("utf-8"))
    for label, path in (("Project rules", rules_path(workspace) if workspace else None),
                        ("Your rules", root / "rules" / "user.md")):
        if path is None:
            continue
        block, size = _fit(label, path, limit - used)
        out, used = out + block, used + size
    block = _state(state, limit - used)
    if block:  # it comes along, so the line above it need not name it
        first = _first_reads(event, workspace)
    return first + cut_off + "\n" * bool(first + cut_off) + out + block


def run(args, payload=None):
    """Print the rules. `payload` is the event of a client that runs this as a hook."""
    try:
        if args.workspace:
            warn_missing_companion(args.workspace)
        folder = args.workspace or event_folder(payload or {}) or Path.cwd()
        workspace = project_directory(args.workspace) if args.workspace else advising_workspace(folder)
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        if args.format == "inject-steps":
            print("{}")
        return 2
    workspace = workspace.resolve() if workspace else None
    try:
        changed, records = changes(workspace, home()) if args.event == "start" else ((), {})
    except OSError:  # a file that cannot be read now. The rules matter more than this comparison
        changed, records = (), {}
    try:
        behind = len(rule_copies.behind(home())) if args.event == "start" else 0
        text = build(args.event, args.limit, workspace, changed=changed, folder=folder, behind=behind)
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        if args.format == "inject-steps":
            print("{}")
        return 2
    if args.format == "json":
        payload = payload if payload is not None else {} if sys.stdin.isatty() else read_event(sys.stdin)
        text = json.dumps(for_model(payload, text, "SessionStart")) + "\n"
    elif args.format == "inject-steps":
        text = json.dumps(inject_steps(text)) + "\n"
    print(text, end="")
    for path, record in records.items():
        try:
            atomic_write(path, json.dumps(record, ensure_ascii=False).encode("utf-8", "replace"))
        except OSError:
            pass  # a home that cannot be written: the next session compares with the older record
    return 0


def add_arguments(parser):
    parser.add_argument("--event", choices=sorted(EVENTS), default="start")
    parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT, help="most bytes to print (the client's limit)")
    parser.add_argument("--workspace", type=Path,
                        help="folder whose workspace to read, or a code repository with a companion (default: the current one)")
    parser.add_argument("--format", choices=("text", "json", "inject-steps"), default="text",
                        help="json or inject-steps wraps the text for a client whose hooks expect JSON")
