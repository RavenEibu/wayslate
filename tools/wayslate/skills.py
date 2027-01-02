"""List skills, estimate usage, and propose catalog changes."""
import json
import re
import shutil
import time
from collections import Counter
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from .common import atomic_write, git, home, locked, positive_int, providers

SKILL_NAME = re.compile(r"[\w:.-]+")
COMMAND_NAME = re.compile(r"<command-name>/?([\w:.-]+)</command-name>")
SKILL_PATH = re.compile(r"skills[/\\]+([\w.-]+)[/\\]+SKILL\.md")
# Shell commands that load a file. Others, such as git, grep, or ls, only name the path.
READ_COMMAND = re.compile(r"""(?:^|[\s'"(])(?:cat|bat|head|tail|less|nl|type|gc|get-content|sed\s+-n)\s""", re.I)
CALL_KEYS = {"input", "arguments", "action"}
COMMAND_KEYS = {"command", "cmd", "script"}
PATH_KEYS = {"file_path", "filepath", "path"}
WRITING_TOOL = re.compile(r"write|edit|patch|create|delete|replace", re.I)


def register(commands):
    parser = commands.add_parser("skills", help="manage the skill catalog")
    subcommands = parser.add_subparsers(required=True)
    listing = subcommands.add_parser("list")
    listing.add_argument("--catalog", action="store_true")
    listing.set_defaults(run=list_skills)
    usage = subcommands.add_parser("usage")
    usage.add_argument("--days", type=positive_int, default=60)
    usage.set_defaults(run=count_usage)
    activate = subcommands.add_parser("activate")
    activate.add_argument("path")
    activate.add_argument("--name")
    activate.set_defaults(run=propose, activate=True)
    retire = subcommands.add_parser("retire")
    retire.add_argument("name")
    retire.set_defaults(run=propose, activate=False)
    install = subcommands.add_parser("install", help="import a third-party skill directory into a reviewable proposal")
    install.add_argument("source", type=Path, help="local directory containing SKILL.md")
    install.add_argument("--name", help="override installed skill slug")
    install.set_defaults(run=install_external)


def description(file):
    """Return the whole description. Its last clause usually says when to use the skill."""
    match = re.search(r"^description:[ \t]*(.+)$", file.read_text(encoding="utf-8", errors="replace"), re.M)
    text = match[1].strip() if match else ""
    return text[1:-1] if len(text) > 1 and text[0] == text[-1] and text[0] in "\"'" else text


def active_skills(root):
    return sorted(path for path in (root / "skills").glob("*/SKILL.md") if path.is_file())


def list_skills(args):
    root = home()
    print("Active skills")
    for file in active_skills(root):
        print(f"  {file.parent.name:<22} {description(file)}")
    if args.catalog:
        catalog = root / "catalog"
        print("\nCatalog")
        for file in sorted(catalog.rglob("SKILL.md")):
            if file.is_file():
                print(f"  {file.parent.relative_to(catalog).as_posix():<36} {description(file)}")


def _loaded_in_command(command):
    """Skills whose SKILL.md this shell command prints."""
    found = set()
    for part in re.split(r"[|;&\n]+", command):
        verb = READ_COMMAND.search(part)
        if verb:
            found.update(SKILL_PATH.findall(part, verb.end()))
    return found


def session_events(record):
    """Yield (skill, invoked) for one session log record.

    An invocation is a skill call, a slash command, or a tool call that reads SKILL.md. Any other
    path, such as one in a skill listing, a diff, or a search result, is only a mention.
    """
    def walk(node, key="", tool="", call=False):
        if isinstance(node, dict):
            name = node.get("name")
            tool = name if isinstance(name, str) and CALL_KEYS & node.keys() else tool
            for child, value in node.items():
                field = str(child).lower()
                if field == "skill" and isinstance(value, str) and SKILL_NAME.fullmatch(value):
                    yield value, True
                else:
                    yield from walk(value, field, tool, call or field in CALL_KEYS)
        elif isinstance(node, list):
            if key in COMMAND_KEYS and all(isinstance(item, str) for item in node):
                yield from walk(" ".join(node), key, tool, call)
            else:
                for item in node:
                    yield from walk(item, key, tool, call)
        elif isinstance(node, str):
            if key == "arguments":
                try:
                    decoded = json.loads(node)
                except ValueError:
                    decoded = None
                if isinstance(decoded, (dict, list)):
                    yield from walk(decoded, "", tool, True)
                    return
            typed = node.lstrip().startswith("<command-")
            for name in COMMAND_NAME.findall(node):
                yield name, typed
            loaded = set()
            if call and not WRITING_TOOL.search(tool):
                if key in PATH_KEYS:
                    loaded = set(SKILL_PATH.findall(node))
                elif key in COMMAND_KEYS or key in CALL_KEYS:
                    loaded = _loaded_in_command(node)
            for name in dict.fromkeys(SKILL_PATH.findall(node)):
                yield name, name in loaded

    yield from walk(record)


@dataclass
class Usage:
    counts: Counter = field(default_factory=Counter)
    mentions: Counter = field(default_factory=Counter)
    logs: set = field(default_factory=set)
    gaps: list = field(default_factory=list)  # the clients whose use nobody can see
    skipped: int = 0  # logs beyond the limit of the caller


def _newest_first(root):
    found = []
    for file in root.rglob("*.jsonl"):
        with suppress(OSError):
            found.append((-file.stat().st_mtime_ns, str(file), file))
    return [file for _, _, file in sorted(found)]


def usage(since, max_bytes=None):
    """Count the skills that sessions used since a moment, in seconds. It reads their logs, newest first and at most
    ``max_bytes`` of them, and prints nothing."""
    result, read = Usage(), 0
    counts, mentions, scanned = result.counts, result.mentions, result.logs
    for provider_name, provider in providers().items():
        if provider.skills_dir is None:
            continue
        if not provider.session_log_dirs:
            result.gaps.append(f"not instrumented for {provider_name}")
        elif not any(root.is_dir() for root in provider.session_log_dirs):
            result.gaps.append(f"no session logs found for {provider_name}")
        for root in provider.session_log_dirs:
            for file in _newest_first(root):
                try:
                    real, state = file.resolve(), file.stat()
                    if real in scanned or state.st_mtime < since:
                        continue
                    if max_bytes is not None and read + state.st_size > max_bytes:
                        result.skipped += 1
                        continue
                    read += state.st_size
                    with file.open(encoding="utf-8", errors="replace") as stream:
                        scanned.add(real)
                        for line in stream:
                            if "skill" not in line.lower() and "<command-name>" not in line:
                                continue
                            try:
                                record = json.loads(line)
                            except ValueError:
                                continue  # A line cut off while the client was writing it.
                            for name, invoked in session_events(record):
                                (counts if invoked else mentions)[name] += 1
                except (OSError, RuntimeError):  # RecursionError is a RuntimeError.
                    continue
    return result


def count_usage(args):
    found = usage(time.time() - args.days * 86400)
    counts, mentions, scanned, uncovered = found.counts, found.mentions, found.logs, found.gaps
    print(f"Approximate skill use over {args.days} days ({len(scanned)} session logs scanned).")
    print("  Counts skill calls, slash commands, and reads of SKILL.md. Mentions of a skill are listed apart.")
    for gap in uncovered:
        print(f"  {gap}")
    if uncovered:
        print("  These counts miss that use, so a zero here is not a reason to retire a skill.")
    active = {file.parent.name for file in active_skills(home())}
    for name in sorted(active, key=lambda name: (-counts[name], name)):
        mentioned = f"  ({mentions[name]} mentions, not counted)" if mentions[name] else ""
        print(f"  {name:<30} {counts.pop(name, 0):>5}{mentioned}")
    if counts:
        print("\nOther skills")
        for name, count in counts.most_common(15):
            print(f"  {name:<30} {count:>5}")


def proposal_paths(root, args):
    if args.activate:
        catalog = root / "catalog"
        source = (catalog / args.path).resolve()
        if not source.is_relative_to(catalog) or source == catalog:
            raise ValueError("the source must be a skill inside the catalog")
        name = args.name or source.name
        destination = root / "skills" / name
        move = source.relative_to(catalog).parts[0] == "retired"
    else:
        name = args.name
        source = root / "skills" / name
        destination = root / "catalog" / "retired" / name
        move = True

    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", name):
        raise ValueError("skill names must be 1–64 lowercase letters, digits, or hyphens and start with a letter or digit")
    if not (source / "SKILL.md").is_file() or source.resolve() != source:
        raise ValueError("the source must be a skill directory containing SKILL.md")
    if destination.resolve() != destination or destination.exists() or destination.is_symlink():
        raise ValueError("the destination already exists or crosses a symbolic link")
    return source, destination, move


def build_patch(root, source, destination, move, rename):
    with TemporaryDirectory(prefix="wayslate-proposal-") as directory:
        scratch = Path(directory)
        git(scratch, "init", "-q")
        copy = scratch / destination.relative_to(root)
        if move:
            previous = scratch / source.relative_to(root)
            shutil.copytree(source, previous, symlinks=True)
            git(scratch, "add", "-f", "-A", "--", ".")
        baseline = git(scratch, "write-tree").stdout.decode("ascii").strip()
        if move:
            copy.parent.mkdir(parents=True, exist_ok=True)
            previous.rename(copy)
        else:
            shutil.copytree(source, copy, symlinks=True)
        if rename:
            file = copy / "SKILL.md"
            if file.is_symlink():
                raise ValueError("cannot rename a skill whose SKILL.md is a symlink")
            body = file.read_bytes()
            frontmatter = re.match(rb"---\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|$)", body, re.S)
            if frontmatter:
                name = b"name: " + destination.name.encode("ascii")
                updated = re.sub(rb"^name:[^\r\n]*", name, frontmatter[1], count=1, flags=re.M)
                file.write_bytes(body[:frontmatter.start(1)] + updated + body[frontmatter.end(1):])
        git(scratch, "add", "-f", "-A", "--", ".")
        return git(scratch, "diff", "--cached", "--binary", "--no-color", "--no-ext-diff",
                   "--src-prefix=a/", "--dst-prefix=b/", "-M", baseline).stdout


def propose(args):
    root = home()
    with locked(root / ".wayslate-state" / "home.lock"):
        source, destination, move = proposal_paths(root, args)
        patch = build_patch(root, source, destination, move, args.activate and args.name)
        if not patch:
            raise ValueError("the proposal has no changes")
        git(root, "apply", "--check", "-", input=patch)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        action = "activate" if args.activate else "retire"
        path = root / "learning" / "proposals" / f"{stamp}-{action}-{destination.name}-{uuid4().hex[:8]}.patch"
        atomic_write(path, patch)
    print(f"proposal: {path}")
    print(f"Apply with: wayslate apply {path.name}")


def install_external(args):
    """Validate and stage an external skill directory into a reviewable Git proposal."""
    from .learn import has_secret

    src = args.source.expanduser().resolve()
    if not src.is_dir() or not (src / "SKILL.md").is_file():
        raise ValueError("source must be a directory containing SKILL.md")
    name = (args.name or src.name).strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", name):
        raise ValueError("skill names must be 1-64 lowercase letters, digits, or hyphens and start with a letter or digit")

    # Secret scan across all text files in the external skill before staging
    for item in sorted(src.rglob("*")):
        if item.is_symlink() or getattr(item, "is_junction", lambda: False)():
            raise ValueError(f"external skills cannot contain links: {item.relative_to(src)}")
        if not item.is_file():
            continue
        try:
            text = item.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        if has_secret(text):
            raise ValueError(f"rejected external skill: possible secret detected in {item.relative_to(src)}")

    root = home()
    with locked(root / ".wayslate-state" / "home.lock"):
        destination = root / "skills" / name
        if destination.exists() or destination.is_symlink():
            raise ValueError(f"skill {name!r} already exists in {root / 'skills'}")
        patch = build_patch(root, src, destination, move=False, rename=bool(args.name))
        if not patch:
            raise ValueError("external skill produced an empty proposal")
        git(root, "apply", "--check", "-", input=patch)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        path = root / "learning" / "proposals" / f"{stamp}-install-{name}-{uuid4().hex[:8]}.patch"
        atomic_write(path, patch)
    print(f"proposal: {path}")
    print(f"Apply with: wayslate apply {path.name}")
    return 0
