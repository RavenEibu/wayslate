"""Managed copies of the approved user rules inside each client's own global rules file.

Only `sync --rules` and a confirmed step of `start` add a block. The receipt records every block, the clients that share it, and its digest,
so later runs change only text that Wayslate wrote.
"""
import hashlib
import json
from pathlib import Path
import re
import sys

from . import floor
from .common import Provider, atomic_write, is_link, provider_disabled, replace_text_file

from modules.knowledge.secrets import has_secret

BEGIN = b"<!-- wayslate:rules:begin -->"
END = b"<!-- wayslate:rules:end -->"
BOM = b"\xef\xbb\xbf"
CRLF, LF = "\r\n", "\n"
# Codex reads at most 32 KiB of instructions in total. Windsurf reads 6,000 characters per global file.
# Each cap covers the invariant floor plus the user rules. The few lines around them stay outside it.
RULES_CAP = 16_000
CLIENT_CAPS = {"windsurf": 5_000}
FILE = "file"  # the owner of a copy in a file that the person named, and that belongs to no client in the table
RULE_START = re.compile(r"(?:[-*+]|\d+[.)])\s+\S")
FENCE = re.compile(r"\s*(`{3,}|~{3,})")
# `init-home` writes these introduction lines. They are not rules.
INTRODUCTION = ("Personal standing rules approved by you", "Add only short, durable preferences")


# A client's settings are data. The block is text, and would break them.
SETTINGS = frozenset({".json", ".jsonc", ".json5", ".toml", ".yaml", ".yml", ".ini"})
EDITED = (f"its managed block was changed outside Wayslate, so it may still hold a rule that you retired. Save what you need from it, "
          f"and delete everything from `{BEGIN.decode()}` to `{END.decode()}`, with both lines. Then `wayslate sync --rules` adds the "
          "current rules, or `wayslate sync --rules --unsync` forgets the copy")


class Refused(ValueError):
    """The file is not in a state Wayslate may edit."""


def receipt_path(root):
    return root / ".wayslate-state" / "sync-receipt.json"


def load_receipt(root):
    path = receipt_path(root)
    if is_link(path):
        raise ValueError(f"refusing a linked sync receipt: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except ValueError:
        data = None
    records = data.get("rules") if isinstance(data, dict) and data.get("version") == 1 else None
    if not isinstance(records, dict) or not all(
            isinstance(item, dict) and isinstance(item.get("sha256"), str) and isinstance(item.get("owners"), list)
            and all(isinstance(owner, str) for owner in item["owners"]) for item in records.values()):
        raise ValueError(f"invalid sync receipt: {path}")
    return records


def save_receipt(root, records):
    payload = {"version": 1, "rules": records}
    atomic_write(receipt_path(root), (json.dumps(payload, indent=2, sort_keys=True) + "\n").encode("utf-8"))


def warn(message):
    print(f"warning: {message}", file=sys.stderr)


def rule_spans(lines):
    """Return (heading, first line, line after the last, text) for each rule of rules/user.md, in file order.

    A rule is a top-level list item with its continuation lines, or a paragraph. Code fences stay whole. Copying, showing and
    removing a rule all start here, so a rule that goes takes every line that arrived with it.
    """
    spans, heading, current, start, fence, blank = [], "", [], 0, None, True

    def close():
        while current and not current[-1]:
            current.pop()
        if current:
            spans.append((heading, start, start + len(current), "\n".join(current)))
        current.clear()

    for number, line in enumerate(lines):
        line = line.rstrip("\r\n")
        marker = FENCE.match(line)
        if fence:
            current.append(line)
            blank = False
            if marker and marker[1][0] == fence[0] and len(marker[1]) >= len(fence) and not line.strip().strip(fence[0]):
                fence = None
            continue
        if line.startswith(INTRODUCTION):
            close()
            blank = True
            continue
        if re.match(r"#{1,6}\s", line):
            close()
            heading = line.rstrip()
        elif line.strip():
            # After a blank line, unindented text starts a new rule. Indented text continues the item.
            if RULE_START.match(line) or (blank and not line[0].isspace()):
                close()
            start = start if current else number
            current.append(line.rstrip())
            if marker:
                fence = marker[1]
        elif current:
            current.append("")
        blank = not line.strip()
    close()
    return spans


def split_rules(text):
    """Split rules/user.md into (heading, rule) pairs in file order."""
    return [(heading, rule) for heading, _, _, rule in rule_spans(text.splitlines())]


def newest_rules(rules, limit):
    """Keep the newest rules, whole and under their headings, within `limit` bytes. Return (text, count)."""
    kept, used = [], 0
    for heading, rule in reversed(rules):
        size = len(rule.encode("utf-8")) + (1 if RULE_START.match(rule) else 3)
        # A heading is written once for the neighbouring rules that share it.
        extra = len(heading.encode("utf-8")) + 3 if heading and (not kept or kept[-1][0] != heading) else 0
        if size + extra > limit:
            continue  # It would not fit even alone, so it must not hide every older rule.
        if used + size + extra > limit:
            break
        kept.append((heading, rule))
        used += size + extra
    lines, previous = [], ""
    for heading, rule in reversed(kept):
        if heading and heading != previous:
            lines += [*([""] if lines else []), heading, ""]
        previous = heading
        # Paragraphs need blank lines around them, or Markdown would join them.
        lines += [rule] if RULE_START.match(rule) else ["", rule, ""]
    return "\n".join(lines).strip("\n"), len(kept)


def always_cards(root):
    """Cards marked `always` in rules/cards.toml, for clients that cannot run a hook."""
    from . import cards
    try:
        text = cards.always_text(root / "rules" / "cards.toml")
    except ValueError as error:
        warn(f"rules/cards.toml was not copied: {error}")
        return ""
    if has_secret(text):
        warn("rules/cards.toml may contain a secret value, so its always-on cards were not copied")
        return ""
    return f"## Cards (always on)\n{text}\n" if text else ""


def short_stamp(kind, text):
    """A short name for one version of some rules, the same whatever an editor does to line endings and outer space."""
    return f"{kind}-{hashlib.sha256(text.replace(CRLF, LF).strip().encode('utf-8')).hexdigest()[:8]}"


def stamp(root):
    """The version of everything that a copy can hold. A person or an AI compares it to tell an old copy from a current one."""
    try:
        text = (root / "rules" / "user.md").read_bytes().decode("utf-8-sig")
    except FileNotFoundError:
        text = ""
    return short_stamp("rules", "\n".join((floor.render(root=root), always_cards(root), text.replace("\r\n", "\n").strip())))


def render(root, cap):
    """Return the managed block with LF line endings: the invariant floor, then the approved rules."""
    source = root / "rules" / "user.md"
    try:
        text = source.read_bytes().decode("utf-8-sig")
    except FileNotFoundError:
        raise ValueError(f"{source} does not exist. Run `wayslate init-home`") from None
    if has_secret(text):
        raise ValueError("rules/user.md may contain a secret value, so it was not copied")
    if "wayslate:rules:" in text:
        raise ValueError("rules/user.md contains a managed block marker")
    text = text.replace("\r\n", "\n").strip()
    invariant = floor.render(root=root)
    always = always_cards(root)
    limit = cap - len(invariant.encode("utf-8")) - len(always.encode("utf-8"))
    notice = ""
    if len(text.encode("utf-8")) > limit:
        rules = split_rules(text)
        text, count = newest_rules(rules, limit)
        showing = f"Showing {count} of {len(rules)} user rules (newest kept)"
        notice = f"**Truncated:** {showing}. Read `{source.as_posix()}` for the rest.\n\n"
        warn(f"rules/user.md is too long to copy whole. Copies are capped at {cap} bytes. {showing}")
    return (f"{BEGIN.decode()}\n"
            f"Approved user rules ({stamp(root)}), copied by `wayslate sync --rules`. Edit `{source.as_posix()}`, not this block.\n"
            f"Also read the baseline in `{(root / 'rules' / 'core.md').as_posix()}` when you can access it. "
            "A project's stricter rule wins.\n"
            "In a folder with `AI_BOOTSTRAP.md`, read that file before your first answer and again after compaction, without "
            "being asked.\n\n"
            f"{invariant}\n{always}{notice}{text}\n{END.decode()}").encode("utf-8")


def digest(block):
    return hashlib.sha256(block.replace(b"\r\n", b"\n")).hexdigest()


def locate(data):
    """Return the (start, end) offsets of the block, or None when there is none."""
    begins, ends = data.count(BEGIN), data.count(END)
    if not begins and not ends:
        return None
    if begins != 1 or ends != 1 or data.index(BEGIN) > data.index(END):
        raise Refused("it has duplicate or unbalanced Wayslate markers")
    return data.index(BEGIN), data.index(END) + len(END)


def read_target(target):
    """Return the file's bytes, or None when it does not exist."""
    if not target.exists():
        return None
    if not target.is_file():
        raise Refused("it is not a regular file")
    if target.stat().st_nlink > 1:
        raise Refused("it is a hard link, and replacing it would detach the other copy")
    data = target.read_bytes()
    try:
        data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise Refused("it is not UTF-8 text") from None
    return data


def newline_of(data):
    return b"\r\n" if data.count(b"\r\n") * 2 > data.count(b"\n") else b"\n"


def install(target, block, record, *, dry_run, restore):
    """Write one block. Return (updated record or None, what happened)."""
    data = read_target(target)
    span = locate(data) if data is not None else None
    fresh = digest(block)
    if span:
        start, end = span
        current = digest(data[start:end])
        if current == fresh:
            return {**(record or {"before": 0, "created": False}), "sha256": fresh}, "current"
        if not record or current != record["sha256"]:
            raise Refused(EDITED)
        updated = data[:start] + block.replace(b"\n", newline_of(data)) + data[end:]
        kept = {"before": record.get("before", 0), "created": bool(record.get("created"))}
    else:
        if record and not restore:
            raise Refused("its managed block was removed. Run `wayslate sync --rules` to add it again")
        data = data or b""
        newline = newline_of(data)
        has_text = bool(data.removeprefix(BOM))
        before = (0 if not has_text else 1 if data.endswith(b"\n") else 2)
        updated = data + newline * before + block.replace(b"\n", newline) + newline
        kept = {"before": before, "created": not target.exists()}
    if not dry_run:
        target.parent.mkdir(parents=True, exist_ok=True)
        replace_text_file(target, updated)
    return {**kept, "sha256": fresh}, "would write" if dry_run else "wrote"


def state(root, target, record):
    """Whether a recorded copy holds the current rules: current, outdated, removed or changed outside Wayslate."""
    if is_link(target):
        return "a symbolic link now, so it is left alone"
    try:
        data = read_target(target)
        span = locate(data) if data is not None else None
        if span is None:
            return "removed"
        found = digest(data[span[0]:span[1]])
        if found == digest(render(root, cap_for(record["owners"]))):
            return "current"
    except Refused:
        return "changed outside Wayslate"
    return "outdated" if found == record["sha256"] else "changed outside Wayslate"


def uninstall(target, record, *, dry_run):
    data = read_target(target)
    span = locate(data) if data is not None else None
    if span is None:
        return "already gone"
    start, end = span
    if digest(data[start:end]) != record["sha256"]:
        raise Refused(EDITED)
    newline = newline_of(data)
    prefix, suffix = data[:start], data[end:].removeprefix(newline)
    if not suffix:
        # Nothing was added after the block, so the original ending can be restored exactly.
        prefix = prefix.removesuffix(newline * int(record.get("before", 0)))
    remaining = prefix + suffix
    if not dry_run:
        if record.get("created") and not remaining.strip():
            target.unlink()
        else:
            replace_text_file(target, remaining)
    return "would remove" if dry_run else "removed"


def skip_link(target, names):
    if not is_link(target):
        return False
    warn(f"{names}: {target} is a symbolic link, skipped. Add the block to its source yourself")
    return True


def follow_link(target, label, follow, dry_run):
    """Return the file to write for a rules file that is a symbolic link, or None to skip it.

    The real file is always named. It is written only when the person asked (--follow-links) or confirms at a
    terminal; a preview never writes and never asks.
    """
    if not is_link(target):
        return target
    real = target.resolve()
    if not real.is_file() or real.is_symlink():
        warn(f"{label}: {target} is a symbolic link that does not lead to a regular file, skipped")
        return None
    print(f"{label}: {target} is a symbolic link to {real}")
    if dry_run:
        print(f"{label}: the block would be written into {real} with --follow-links")
        return None
    if follow or (sys.stdin.isatty() and input(f"Write the rules block into {real}? Type yes to continue: ").strip().lower() == "yes"):
        return real
    warn(f"{label}: {target} is a symbolic link, skipped. Add the block to {real} yourself, or run again with --follow-links")
    return None


def _files(configured, selected):
    """The global rules file of each selected client -> the clients that read it, directly or through a linked directory."""
    groups = {}
    for name, provider in configured.items():
        rules = getattr(provider, "rules_file", None)
        if name in selected and rules is not None:
            groups.setdefault(rules.parent.resolve() / rules.name, []).append(name)
    return groups


def _owners(record, names):
    return sorted({*(record["owners"] if record else ()), *names})


def preview(root, configured, selected):
    """What `sync` would do, as [(clients, file, whether it would write, why it would not)]. It writes and asks nothing."""
    records, found = load_receipt(root), []
    for target, names in _files(configured, selected).items():
        if is_link(target):
            found.append((names, target, False, "it is a symbolic link. Use `wayslate sync --rules --follow-links`"))
            continue
        record = records.get(str(target))
        try:
            state = install(target, render(root, cap_for(_owners(record, names))), record, dry_run=True, restore=True)[1]
            found.append((names, target, state != "current", ""))
        except (Refused, OSError) as error:
            found.append((names, target, False, str(error)))
    return found


def sync(root, configured, selected, *, dry_run=False, follow=False):
    """Install or refresh the block for the selected clients."""
    records = load_receipt(root)
    for name in configured:
        if name in selected and getattr(configured[name], "rules_file", None) is None:
            print(f"{name}: no user-level rules file, skipped")
    failed = False
    for target, names in _files(configured, selected).items():
        label = ", ".join(names)
        target = follow_link(target, label, follow, dry_run)
        if target is None:
            continue
        if "codex" in names and (target.parent / "AGENTS.override.md").exists():
            warn(f"codex: {target.parent / 'AGENTS.override.md'} overrides AGENTS.md, so Codex may not load these rules")
        if "opencode" in names and not target.exists() and (Path.home() / ".claude" / "CLAUDE.md").exists():
            warn(f"opencode: it stops reading ~/.claude/CLAUDE.md once {target} exists")
        if "devin" in names and not target.exists() and (Path.home() / ".windsurf" / "global_rules.md").exists():
            warn(f"devin: it stops reading ~/.windsurf/global_rules.md once {target} exists")
        record = records.get(str(target))
        owners = _owners(record, names)
        try:
            block = render(root, cap_for(owners))
            updated, state = install(target, block, record, dry_run=dry_run, restore=True)
        except Refused as error:
            warn(f"{label}: {target} was left unchanged because {error}")
            failed = True
            continue
        print(f"{label}: rules {state} in {target}")
        if not dry_run:
            records[str(target)] = {**updated, "owners": owners}
            save_receipt(root, records)
    return int(failed)


def cap_for(owners):
    return min(CLIENT_CAPS.get(owner, RULES_CAP) for owner in owners)


def refresh_recorded(root):
    """Update the blocks people already opted into. Never adds a block or a file."""
    records = load_receipt(root)
    failed = False
    for name, record in list(records.items()):
        target, label = Path(name), ", ".join(record["owners"])
        if all(provider_disabled(owner) for owner in record["owners"]):
            print(f"{label}: disabled, so the rules in {target} were not refreshed")
            continue
        if skip_link(target, label):
            continue
        try:
            updated, state = install(target, render(root, cap_for(record["owners"])), record,
                                     dry_run=False, restore=False)
        except Refused as error:
            warn(f"{label}: {target} was left unchanged because {error}")
            failed = True
            continue
        records[name] = {**updated, "owners": record["owners"]}
        save_receipt(root, records)
        if state != "current":
            print(f"{label}: rules refreshed in {target}")
    return int(failed)


def recorded_owners(root):
    return {owner for record in load_receipt(root).values() for owner in record["owners"]}


def named_files(root):
    """The files that the person named with --to, in the receipt."""
    return [Path(name) for name, record in load_receipt(root).items() if FILE in record["owners"]]


def file_target(path):
    """A file that the person named with --to, as the only entry of a table of clients."""
    target = path.expanduser()
    return {FILE: Provider(None, (), target.parent.resolve() / target.name)}


def check_file_target(root, target):
    """Refuse a file that a copy would break: the source of the rules and its neighbours, and settings of any program."""
    if not target.parent.is_dir():
        raise ValueError(f"the folder {target.parent} does not exist")
    for place in (target, target.resolve()):  # also behind a symbolic link
        if place.is_relative_to(root.resolve()):
            raise ValueError(f"{target} is inside your Wayslate home, where the rules come from. Name a file that the other program "
                             "reads")
        if place.suffix.casefold() in SETTINGS:
            raise ValueError(f"{target} holds settings, and the rules are text. Name a text file such as rules.md, and point to it "
                             "from the settings")


def unsync(root, selected=None, *, dry_run=False, only_file=None):
    """Drop the selected clients (default: all) and remove blocks that no client uses any more."""
    records = load_receipt(root)
    failed = False
    for name, record in list(records.items()):
        target = Path(name)
        if only_file is not None and target != only_file:
            continue
        leaving = [owner for owner in record["owners"] if selected is None or owner in selected]
        staying = [owner for owner in record["owners"] if owner not in leaving]
        if not leaving:
            continue
        label = ", ".join(leaving)
        if staying:
            verb = "would be kept" if dry_run else "kept"
            print(f"{label}: rules {verb} in {target}, still used by {', '.join(staying)}")
            records[name] = {**record, "owners": staying}
        else:
            if skip_link(target, label):
                failed = True
                continue
            try:
                state = uninstall(target, record, dry_run=dry_run)
            except Refused as error:
                warn(f"{label}: {target} was left unchanged because {error}")
                failed = True
                continue
            print(f"{label}: rules {state} in {target}")
            del records[name]
        if not dry_run:
            save_receipt(root, records)
    return int(failed)
