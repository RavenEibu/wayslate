"""Rules for an AI that reads no file of yours, and the state of every copy.

`rules export` prints one text for the instructions of a chat, a system prompt or an attachment. Nothing can update a text
that a person pasted somewhere, so `--for NAME` notes which version went there, and `rules copies` says when it is old. The
copies in files are the ones of rule_blocks.
"""
import contextlib
from datetime import date
import io
import json
from pathlib import Path
import re
import sys

from . import floor, rule_blocks
from .common import atomic_write, home, is_link, warn_missing_companion

RECORD = ".wayslate-state/pasted-rules.json"
NAME = re.compile(r"[^\s\x00-\x1f\x7f](?:[^\x00-\x1f\x7f]{0,58}[^\s\x00-\x1f\x7f])?")
BEHIND = ("outdated", "removed", "changed outside Wayslate")


# ---- One text for any AI ----

def _own_rules(path, label):
    """The rules of one file without its title and introduction, or an empty text. A suspected secret stops the export."""
    try:
        text = path.read_bytes().decode("utf-8-sig").replace("\r\n", "\n")
    except FileNotFoundError:
        return []
    if rule_blocks.has_secret(text):
        raise ValueError(f"{label} may contain a secret value, so nothing was exported")
    lines = [line for line in text.splitlines() if not line.startswith("# ")]
    return rule_blocks.split_rules("\n".join(lines))


def _fit(title, rules, room):
    """Return (section, how many rules it shows) within `room` bytes, newest rules first in the claim on the space."""
    if not rules:
        return "", 0
    head = f"\n## {title}\n"
    text, count = rule_blocks.newest_rules(rules, room - len(head.encode("utf-8")) - 1)
    return (f"{head}{text}\n", count) if count else ("", 0)


def project_rules_file(workspace):
    from .standing_rules import project_directory, rules_path

    warn_missing_companion(workspace)
    path = rules_path(project_directory(workspace))
    if is_link(path) or not path.is_file():
        raise ValueError(f"there is no rules file to export at {path}")
    return path


def _stamps(root, project=None):
    found = [rule_blocks.stamp(root)]
    if project is not None:
        found.append(rule_blocks.short_stamp("project", project.read_bytes().decode("utf-8-sig")))
    return found


def text_for(root, *, project=None, limit=None):
    """Return (the text, its stamps, how many rules had no room). `limit` counts characters, and holds for bytes too."""
    stamps = _stamps(root, project)
    # A place with a limit is a chat field or a small model, so it gets the short wording of the same core rules.
    core = floor.render(root=root, profile="full" if limit is None else "lite")
    always = rule_blocks.always_cards(root)
    head = (f"# My standing rules (Wayslate, stamp {' + '.join(stamps)})\n\nFollow them in every reply. This text replaces any earlier "
            "copy. If you can call `wayslate_rules_list`, call it first: when it gives another stamp, follow what it returns and tell "
            f"me that this copy is old.\n\n{core}{always}")
    sections = [("Project rules", _own_rules(project, project.name))] if project is not None else []
    sections.append(("My rules", _own_rules(root / "rules" / "user.md", "rules/user.md")))
    total = sum(len(rules) for _, rules in sections)
    notice = "\n**Not all my rules fit here.** Ask me when one seems to be missing.\n"
    room = sys.maxsize if limit is None else limit - len(head.encode("utf-8"))
    if room < 0:
        raise ValueError(f"the core rules alone need {len(head.encode('utf-8'))} characters. Raise --limit, or attach the text as a "
                         "file instead of pasting it")

    def body(space):
        text, shown = "", 0
        for title, rules in sections:
            section, count = _fit(title, rules, space - len(text.encode("utf-8")))
            text, shown = text + section, shown + count
        return text, shown

    text, shown = body(room)
    if shown < total:
        text, shown = body(room - len(notice.encode("utf-8")))
        text = notice + text if len((head + notice + text).encode("utf-8")) <= (limit or sys.maxsize) else text
    return head + text, stamps, total - shown


# ---- What was pasted where ----

def load_pasted(root):
    """{name of the place: {"stamps", "date", "limit", "workspace"}}"""
    path = root / RECORD
    if is_link(path):
        raise ValueError(f"refusing a linked record: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except ValueError:
        data = None
    places = data.get("places") if isinstance(data, dict) and data.get("version") == 1 else None
    if not isinstance(places, dict) or not all(
            isinstance(item, dict) and isinstance(item.get("stamps"), list) and isinstance(item.get("date"), str)
            and isinstance(item.get("limit"), (int, type(None))) and isinstance(item.get("workspace"), (str, type(None)))
            for item in places.values()):
        raise ValueError(f"invalid record of pasted rules: {path}")
    return places


def _save_pasted(root, places):
    payload = {"version": 1, "places": places}
    atomic_write(root / RECORD, (json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8"))


def export(args):
    from .standing_rules import home_lock

    root, name = home(), args.place
    if name is not None and not NAME.fullmatch(name):
        raise ValueError("--for takes a short name for the place, such as \"ChatGPT on my phone\"")
    before = load_pasted(root).get(name, {}) if name is not None else {}
    limit = args.limit if args.limit is not None else before.get("limit")
    workspace = args.workspace or (Path(before["workspace"]) if before.get("workspace") else None)
    project = project_rules_file(workspace) if workspace is not None else None
    text, stamps, left_out = text_for(root, project=project, limit=limit)
    if args.output is not None:
        output = args.output.expanduser()
        if is_link(output) or output.exists() and not args.force:
            raise ValueError(f"{output} exists already. Pass --force to replace it, or use `wayslate sync --rules --to {output}` "
                             "to keep a copy there that updates itself")
        atomic_write(output, text.encode("utf-8"))
    else:
        print(text, end="")
    say = lambda message: print(message, file=sys.stderr)  # noqa: E731  standard output is only the text
    if left_out:
        say(f"warning: {left_out} of your older rules did not fit in {limit} characters")
    if name is not None:
        with home_lock(root):
            places = load_pasted(root)
            places[name] = {"stamps": stamps, "date": date.today().isoformat(), "limit": limit,
                            "workspace": str(workspace.expanduser().resolve()) if workspace else None}
            _save_pasted(root, places)
        say(f"noted for {name}: {' + '.join(stamps)}. Now paste it there, in place of the earlier copy")
    return 0


# ---- The state of every copy ----

def files(root):
    """[(file, clients, state)] of each copy that `sync --rules` wrote."""
    with contextlib.redirect_stderr(io.StringIO()):  # rules that are too long warn when a copy is written, not here
        return [(name, record["owners"], rule_blocks.state(root, Path(name), record))
                for name, record in sorted(rule_blocks.load_receipt(root).items())]


def pasted(root):
    """[(place, date, whether it is old, the command that prints it again)]"""
    found = []
    for name, item in sorted(load_pasted(root).items()):
        try:
            project = project_rules_file(Path(item["workspace"])) if item["workspace"] else None
            old = item["stamps"] != _stamps(root, project)
        except (OSError, ValueError):
            old = True  # its project is gone, so nobody can say that it is current
        found.append((name, item["date"], old))
    return found


def behind(root):
    """The copies in files that do not hold the current rules. It reads, and never stops the caller."""
    try:
        return [name for name, _, state in files(root) if state in BEHIND]
    except (OSError, ValueError):
        return []


def tell_old(root):
    """After a rule changed: name the pasted copies that only a person can replace."""
    try:
        old = [name for name, _, is_old in pasted(root) if is_old]
    except (OSError, ValueError) as error:
        rule_blocks.warn(error)
        return
    if old:
        print(f"Paste your rules again in: {', '.join(old)}. The text: wayslate rules export --for \"{old[0]}\"")


def show(args):
    from .standing_rules import home_lock

    root = home()
    if args.forget is not None:
        with home_lock(root):
            places = load_pasted(root)
            if args.forget not in places:
                raise ValueError(f"no pasted copy is noted for {args.forget!r}")
            del places[args.forget]
            _save_pasted(root, places)
        print(f"forgotten: {args.forget}. The text itself stays where you pasted it until you delete it there")
        return 0
    in_files, by_hand = files(root), pasted(root)
    late = [name for name, _, state in in_files if state in BEHIND]
    old = [name for name, _, is_old in by_hand if is_old]
    if args.json:
        print(json.dumps({"stamp": rule_blocks.stamp(root),
                          "files": [{"file": name, "clients": owners, "state": state} for name, owners, state in in_files],
                          "pasted": [{"place": name, "date": day, "old": is_old} for name, day, is_old in by_hand]},
                         indent=2, ensure_ascii=False))
        return int(bool(late or old))
    print(f"Your rules now: {rule_blocks.stamp(root)}")
    print("\nIn files, updated by Wayslate" if in_files else "\nNo file has a copy. Add them with `wayslate sync --rules`")
    for name, owners, state in in_files:
        print(f"  {state}: {name} ({', '.join(owners)})")
    if by_hand:
        print("\nPasted by you")
        for name, day, is_old in by_hand:
            print(f"  {'old' if is_old else 'current'}: {name}, pasted {day}")
    print("\nA client with the MCP server asks for the rules in each chat, so it has no copy.")
    if late:
        print("Update the files: wayslate sync --rules" + (" (it explains the ones that somebody changed)" if any(
            state == BEHIND[2] for _, _, state in in_files) else ""))
    for name in old:
        print(f'Paste again: wayslate rules export --for "{name}"')
    return int(bool(late or old))


def add_export_arguments(parser):
    parser.add_argument("--for", dest="place", metavar="NAME", help="note that you paste it there, to learn when that copy is old")
    parser.add_argument("--workspace", type=Path, metavar="DIR", help="add the rules of this project")
    parser.add_argument("--limit", type=int, metavar="CHARS", help="most characters that the place takes. The newest rules stay")
    parser.add_argument("--output", type=Path, metavar="FILE", help="write a file to attach, instead of printing the text")
    parser.add_argument("--force", action="store_true", help="with --output: replace the file")


def add_copies_arguments(parser):
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--forget", metavar="NAME", help="stop following a pasted copy")
