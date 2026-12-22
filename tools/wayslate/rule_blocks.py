"""Managed copies of the approved user rules inside each client's own global rules file.

Writing is opt-in. The receipt records every block, the clients that share it, and its digest,
so later runs change only text that Wayslate wrote.
"""
import hashlib
import json
from pathlib import Path
import sys

from .common import atomic_write, is_link, provider_disabled, replace_text_file

from modules.knowledge.secrets import has_secret

BEGIN = b"<!-- wayslate:rules:begin -->"
END = b"<!-- wayslate:rules:end -->"
BOM = b"\xef\xbb\xbf"
# Codex reads at most 32 KiB of instructions in total. Windsurf reads 6,000 characters per global file.
RULES_CAP = 16_000
CLIENT_CAPS = {"windsurf": 4_000}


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


def render(root, cap):
    """Return the managed block with LF line endings and the approved rules embedded in it."""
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
    encoded = text.encode("utf-8")
    notice = ""
    if len(encoded) > cap:
        kept = encoded[:cap]
        if b"\n" in kept:
            kept = kept[:kept.rindex(b"\n")]
        text = kept.decode("utf-8", errors="ignore").rstrip()
        if sum(line.lstrip().startswith("```") for line in text.splitlines()) % 2:
            text += "\n```"
        notice = (f"**Truncated:** this copy holds the first {len(kept)} of {len(encoded)} bytes. "
                  f"Read `{source.as_posix()}` for the remaining rules.\n\n")
        warn(f"rules/user.md is {len(encoded)} bytes. Copies are capped at {cap} bytes and say so")
    return (f"{BEGIN.decode()}\n"
            f"Approved user rules, copied by `wayslate sync --rules`. Edit `{source.as_posix()}`, not this block.\n"
            f"Also read the baseline in `{(root / 'rules' / 'core.md').as_posix()}` when you can access it. "
            "A project's stricter rule wins.\n\n"
            f"{notice}{text}\n{END.decode()}").encode("utf-8")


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
            raise Refused("its managed block was changed outside Wayslate")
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


def uninstall(target, record, *, dry_run):
    data = read_target(target)
    span = locate(data) if data is not None else None
    if span is None:
        return "already gone"
    start, end = span
    if digest(data[start:end]) != record["sha256"]:
        raise Refused("its managed block was changed outside Wayslate")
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


def sync(root, configured, selected, *, dry_run=False):
    """Install or refresh the block for the selected clients."""
    records = load_receipt(root)
    groups = {}
    for name in configured:
        if name not in selected:
            continue
        rules = getattr(configured[name], "rules_file", None)
        if rules is None:
            print(f"{name}: no user-level rules file, skipped")
            continue
        # Clients can share one file, directly or through a linked directory.
        groups.setdefault(rules.parent.resolve() / rules.name, []).append(name)
    failed = False
    for target, names in groups.items():
        label = ", ".join(names)
        if skip_link(target, label):
            continue
        if "codex" in names and (target.parent / "AGENTS.override.md").exists():
            warn(f"codex: {target.parent / 'AGENTS.override.md'} overrides AGENTS.md, so Codex may not load these rules")
        if "opencode" in names and not target.exists() and (Path.home() / ".claude" / "CLAUDE.md").exists():
            warn(f"opencode: it stops reading ~/.claude/CLAUDE.md once {target} exists")
        record = records.get(str(target))
        owners = sorted({*(record["owners"] if record else ()), *names})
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


def unsync(root, selected=None, *, dry_run=False):
    """Drop the selected clients (default: all) and remove blocks that no client uses any more."""
    records = load_receipt(root)
    failed = False
    for name, record in list(records.items()):
        target = Path(name)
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
