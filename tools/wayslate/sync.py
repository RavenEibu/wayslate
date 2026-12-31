"""Link (or copy on restricted Windows filesystems) active skills, prune dangling entries, and unsync.

With --rules, also manage the opt-in copy of the approved user rules (see rule_blocks).
"""
import errno
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

from . import rule_blocks
from .common import disabled_providers, home, is_link, locked, provider_disabled, providers, staged_replacement
from .hook_clients import LEGACY_ALIASES, antigravity_legacy_skills, canonical

MANAGED_MARKER = ".wayslate-managed"


def register(commands):
    parser = commands.add_parser("sync", help="refresh or remove provider skill links")
    parser.add_argument("--only", metavar="PROVIDER")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--unsync", action="store_true", help="remove all Wayslate-managed skill links/copies from providers")
    parser.add_argument("--rules", action="store_true",
                        help="also copy your approved rules/user.md into each client's global rules file "
                             "(opt-in; with --unsync, remove those copies)")
    parser.add_argument("--to", type=Path, metavar="FILE",
                        help="with --rules: keep the copy in this file, for a program that Wayslate does not know (with --unsync, "
                             "remove it from there)")
    parser.add_argument("--follow-links", action="store_true",
                        help="with --rules: when a client's rules file is a symbolic link, write into the real file it names")
    parser.set_defaults(run=run)


def select(configured, only, known=()):
    """Resolve --only to client names, accepting every name that a client has."""
    if only is None:
        return set(configured)
    names = {only} if only in configured else set(LEGACY_ALIASES.get(only, (canonical(only),)))
    names &= {*configured, *known}
    if not names:
        raise ValueError(f"unknown or disabled provider: {only}. If it is not installed, "
                         f"add [providers.{only}] to config/providers.toml to configure it")
    return names


def link_target(link: Path) -> Path | None:
    try:
        return link.resolve()
    except (OSError, RuntimeError):
        return None


def _passes_through(link: Path, source: Path) -> bool:
    """Whether a symbolic link, or any link it leads to, points at an entry of ``source``.

    An active skill can itself be a link to a checkout, so the final target alone is not enough.
    """
    for _ in range(40):
        try:
            if not link.is_symlink():
                return False
            # Windows returns extended-length paths, which never compare equal to plain ones.
            raw = os.readlink(link)
            raw = "\\\\" + raw[8:] if raw.startswith("\\\\?\\UNC\\") else raw.removeprefix("\\\\?\\")
            target = link.parent / raw
            link = target.parent.resolve() / target.name
        except (OSError, RuntimeError):
            return False
        if link.parent == source:
            return True
    return False


def dangling(link: Path) -> bool:
    """Whether a symbolic link leads nowhere. A target that merely cannot be read is not dangling."""
    if not link.is_symlink():
        return False
    try:
        link.stat()
    except OSError as error:
        return (error.errno in (errno.ENOENT, errno.ENOTDIR, errno.ELOOP)
                or getattr(error, "winerror", None) in (2, 3, 1921, 4392, 4393))
    except RuntimeError:  # Python 3.12 and older can report a link loop this way.
        return True
    return False


def _copy_digest(directory):
    digest = hashlib.sha256()
    for path in sorted(directory.rglob("*")):
        if path.is_symlink() or getattr(path, "is_junction", lambda: False)():
            raise ValueError(f"cannot copy symbolic link: {path}")
        if path == directory / MANAGED_MARKER:
            continue
        digest.update(path.relative_to(directory).as_posix().encode() + b"\0")
        if path.is_file():
            digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def _managed_copy_target(entry: Path) -> Path | None:
    marker = entry / MANAGED_MARKER
    if entry.is_symlink() or marker.is_symlink() or not marker.is_file() or entry.resolve() != entry:
        return None
    try:
        data = json.loads(marker.read_text(encoding="utf-8"))
        target = Path(data["source"])
        if (target.is_absolute() and target.name == entry.name and target.resolve() == target
                and data["sha256"] == _copy_digest(entry)):
            return target
    except (OSError, RuntimeError, ValueError, TypeError, KeyError):
        pass
    return None


def _install_skill(skill: Path, dest: Path, *, force_copy: bool = False) -> str:
    if not force_copy:
        try:
            dest.symlink_to(skill, target_is_directory=True)
            return "linked"
        except (OSError, NotImplementedError):
            pass
    # Fallback for Windows environments without symlink privileges / Developer Mode.
    if skill.is_symlink() or (skill / MANAGED_MARKER).exists():
        raise ValueError(f"invalid skill source: {skill}")
    metadata = {"source": str(skill.resolve()), "sha256": _copy_digest(skill)}
    shutil.copytree(skill, dest, symlinks=True)
    (dest / MANAGED_MARKER).write_text(json.dumps(metadata) + "\n", encoding="utf-8")
    return "copied"


def legacy_directory(configured, selected, only):
    """Return Antigravity's previous skill directory when this run may clean it up."""
    if only is not None and "antigravity" not in selected:
        return None
    if "antigravity" not in configured and provider_disabled("antigravity"):
        return None
    legacy = antigravity_legacy_skills()
    if is_link(legacy) or not legacy.is_dir():
        return None
    # Another client can point at the same directory. Its links are not leftovers.
    if legacy.resolve() in {provider.skills_dir.resolve() for provider in configured.values() if provider.skills_dir}:
        return None
    return legacy


def migrate_legacy(root, configured, selected, only, dry_run, say=print):
    """Remove links left in Antigravity's previous directory once the current one has them."""
    legacy = legacy_directory(configured, selected, only)
    if legacy is None:
        return
    source = (root / "skills").resolve()
    current = configured.get("antigravity")
    for entry in sorted(legacy.iterdir()):
        target = link_target(entry) if entry.is_symlink() else _managed_copy_target(entry)
        if target is None or target.parent != source:
            continue
        if current is not None and (target / "SKILL.md").is_file() and not dry_run:
            replacement = current.skills_dir / entry.name
            if link_target(replacement) != target and _managed_copy_target(replacement.resolve()) != target:
                continue
        if not dry_run:
            _remove(entry)
        say(f"antigravity/{entry.name}: {'would prune' if dry_run else 'pruned'} link in the previous directory")


def _remove(entry):
    if entry.is_symlink():
        entry.unlink()
    else:
        shutil.rmtree(entry)


def linked_entries(root: Path, only=None, say=print):
    """Yield (client, entry) for each skill link or copy of Wayslate that leaves with these clients."""
    # Turning a client off leaves its links behind, so they must stay removable.
    enabled = providers()
    configured = {**enabled, **disabled_providers()}
    selected = select(configured, only, rule_blocks.recorded_owners(root))
    source = (root / "skills").resolve()
    directories = {name: provider.skills_dir.resolve() for name, provider in configured.items() if provider.skills_dir}
    legacy = legacy_directory(configured, selected, only)
    leaving = [(name, directories[name]) for name in directories if name in selected]
    if legacy is not None:
        leaving.append(("antigravity", legacy.resolve()))
    done = set()
    for name, destination in leaving:
        if destination in done or not destination.exists():
            continue
        done.add(destination)
        staying = [other for other in enabled if other not in selected and directories[other] == destination]
        if staying:
            say(f"{name}: skills kept in {destination}, still used by {', '.join(staying)}")
            continue
        for entry in sorted(destination.iterdir()):
            if entry.is_symlink():
                target = link_target(entry)
                owned = (target is not None and target.parent == source) or _passes_through(entry, source)
            else:
                target = _managed_copy_target(entry)
                owned = target is not None and target.parent == source
            if owned:
                yield name, entry


def unsync(root: Path, only=None, dry_run: bool = False) -> int:
    removed = 0
    for name, entry in linked_entries(root, only):
        if not dry_run:
            _remove(entry)
        removed += 1
        print(f"{name}/{entry.name}: {'would remove' if dry_run else 'removed'}")
    print(f"unsync: {'would remove' if dry_run else 'removed'} {removed} Wayslate-managed entries")
    return 0


def refresh(root, only=None, dry_run=False, force_copy=False, say=print):
    """Link the active skills into the clients. ``say`` gets each change, and with ``file`` each name that is taken."""
    configured = providers()
    selected = select(configured, only)
    if only is not None and all(configured[name].skills_dir is None for name in selected):
        say(f"{only}: Wayslate links no skills into it. Add --rules to copy your rules")
    if not configured:
        say("No installed AI clients were found. Add [providers.<name>] to config/providers.toml to configure one.")
    source = (root / "skills").resolve()
    active = sorted(path for path in source.glob("*") if (path / "SKILL.md").is_file())
    active_names = {p.name for p in active}
    skipped = False
    done = set()
    for name, provider in configured.items():
        if name not in selected or provider.skills_dir is None:
            continue
        destination = provider.skills_dir.resolve()
        if destination in done:
            continue
        done.add(destination)
        if destination == root or destination.is_relative_to(source):
            raise ValueError(f"{name} skills_dir overlaps the Wayslate home or its active skills")
        pruned = set()
        if destination.exists():
            for link in sorted(destination.iterdir()):
                if link.is_symlink():
                    if link.exists():
                        continue
                    target = link_target(link)
                    if target is None or target.parent != source:
                        continue
                    if not dry_run:
                        link.unlink()
                    pruned.add(link)
                    say(f"{name}/{link.name}: {'would prune' if dry_run else 'pruned'} dangling link")
                else:
                    target = _managed_copy_target(link)
                    if target is not None and target.parent == source and link.name not in active_names:
                        if not dry_run:
                            shutil.rmtree(link)
                        pruned.add(link)
                        say(f"{name}/{link.name}: {'would prune' if dry_run else 'pruned'} retired copy")
        elif active and not dry_run:
            destination.mkdir(parents=True, exist_ok=True)

        for skill in active:
            link = destination / skill.name
            if link.is_symlink() and link_target(link) == skill.resolve():
                continue
            managed_target = _managed_copy_target(link)
            if managed_target is not None and managed_target == skill.resolve():
                if _copy_digest(link) == _copy_digest(skill):
                    continue
                if not dry_run:
                    with staged_replacement(link) as staged:
                        _install_skill(skill, staged, force_copy=True)
                say(f"{name}/{skill.name}: {'would refresh copy' if dry_run else 'refreshed copy'}")
                continue
            if link not in pruned and dangling(link):
                # An active skill needs this name and the old target is gone, so no working link is lost.
                stale = os.readlink(link)
                mode = "would link"
                if not dry_run:
                    link.unlink()
                    mode = _install_skill(skill, link, force_copy=force_copy)
                say(f"{name}/{skill.name}: {mode}, replacing a broken link to {stale}")
                continue
            if link not in pruned and (link.exists() or link.is_symlink()):
                say(f"{name}/{skill.name}: destination already exists, skipped", file=sys.stderr)
                skipped = True
                continue
            mode = "would link"
            if not dry_run:
                mode = _install_skill(skill, link, force_copy=force_copy)
            say(f"{name}/{skill.name}: {mode}")
    migrate_legacy(root, configured, selected, only, dry_run, say)
    return 1 if skipped else 0


def _one_file(root, args):
    """`sync --rules --to FILE`: the same managed copy, in a file that the person chose."""
    if not args.rules or args.only is not None:
        raise ValueError("--to goes with --rules, and names the only place, so it does not go with --only")
    configured = rule_blocks.file_target(args.to)
    if args.unsync:
        target = configured[rule_blocks.FILE].rules_file
        if rule_blocks.FILE not in rule_blocks.load_receipt(root).get(str(target), {}).get("owners", ()):
            raise ValueError(f"{target} has no copy that `--to` added")
        return rule_blocks.unsync(root, {rule_blocks.FILE}, dry_run=args.dry_run, only_file=target)
    rule_blocks.check_file_target(root, configured[rule_blocks.FILE].rules_file)
    return rule_blocks.sync(root, configured, set(configured), dry_run=args.dry_run, follow=args.follow_links)


def _named_files(root, configured, dry_run):
    """The files that `--to` added get the same update as the clients."""
    code = 0
    for target in rule_blocks.named_files(root):
        if target in {provider.rules_file for provider in configured.values()}:
            continue  # a client reads it too, and has just had its turn
        if not target.parent.is_dir():
            rule_blocks.warn(f"the folder of {target} is gone. To stop following that copy, run "
                             f"`wayslate sync --rules --unsync --to {target}`")
            code = 1
            continue
        code = max(code, rule_blocks.sync(root, rule_blocks.file_target(target), {rule_blocks.FILE}, dry_run=dry_run))
    return code


def run(args):
    root = home()
    if args.dry_run:
        return _run(root, args)
    with locked(root / ".wayslate-state" / "home.lock"):
        return _run(root, args)


def _run(root, args):
    rules = getattr(args, "rules", False)
    if getattr(args, "to", None) is not None:
        return _one_file(root, args)
    if getattr(args, "unsync", False):
        owners = rule_blocks.recorded_owners(root)
        code = unsync(root, args.only, dry_run=args.dry_run)
        selected = None if args.only is None else select({}, args.only, {*providers(), *disabled_providers(), *owners})
        if rules:
            return max(code, rule_blocks.unsync(root, selected, dry_run=args.dry_run))
        if owners if selected is None else owners & selected:
            print("The copied rules stay in the clients' global files. Add --rules to remove them too.")
        return code
    code = refresh(root, args.only, dry_run=args.dry_run)
    if rules:
        configured = providers()
        code = max(code, rule_blocks.sync(root, configured, select(configured, args.only), dry_run=args.dry_run,
                                                 follow=getattr(args, "follow_links", False)))
        if args.only is None:
            code = max(code, _named_files(root, configured, args.dry_run))
    return code
