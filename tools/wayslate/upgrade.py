"""Upgrade kit-managed rules, catalog, and unmodified skills inside WAYSLATE_HOME."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from ._version import __version__
from .common import (atomic_write, commit, git, git_paths, git_root, home, is_link, kit_root, locked,
                     staged_replacement)
from .init_home import SEED
from .sync import refresh

STAMP_FILE = ".wayslate-kit-manifest.json"
JUNK = {".DS_Store", "__pycache__"}  # written by the system or by running a skill, never by the kit


def _file_digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _tree_digest(directory: Path) -> str | None:
    """Hash the files of a tree, or return None when it contains links, which cannot be replaced safely."""
    h = hashlib.sha256()
    for item in sorted(directory.rglob("*")):
        rel = item.relative_to(directory)
        if JUNK.intersection(rel.parts):
            continue
        if is_link(item):
            return None
        if item.is_file():
            h.update(rel.as_posix().encode("utf-8") + b"\0" + item.read_bytes() + b"\0")
    return h.hexdigest()


def _copy_tree(source: Path, destination: Path) -> None:
    shutil.copytree(source, destination, ignore=shutil.ignore_patterns(*JUNK))


def _uncommitted(root: Path, keys: list[str]) -> list[str]:
    """List the changed files under the given kit-managed paths, new and removed ones included."""
    status = git(root, "status", "--porcelain", "-z", "--no-renames", "--untracked-files=all", "--", *keys).stdout
    paths = [os.fsdecode(entry[3:]) for entry in status.split(b"\0") if entry]
    return [path for path in paths if not JUNK.intersection(Path(path).parts)]


def load_manifest(root: Path) -> dict:
    path = root / STAMP_FILE
    if not path.is_file():
        return {"entries": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and data.get("format") == 2 and isinstance(data.get("entries"), dict):
            return data
    except (OSError, json.JSONDecodeError):
        pass
    return {"entries": {}}


def save_manifest(root: Path, version: str, entries: dict[str, str]) -> None:
    payload = {"format": 2, "kit_version": version, "entries": dict(sorted(entries.items()))}
    atomic_write(root / STAMP_FILE, (json.dumps(payload, indent=2) + "\n").encode("utf-8"))


def record_seed_manifest(root: Path, version: str = __version__) -> bool:
    """Record checksums of seeded kit files so future upgrades preserve user edits."""
    kit = kit_root()
    manifest = load_manifest(root)
    entries = dict(manifest["entries"])
    for src_rel, dst_rel in SEED:
        src = kit / src_rel
        if not src.exists():
            continue
        for item in ([src] if src.is_file() else src.iterdir()):
            if item != src and (item.name.startswith(".") or (dst_rel == "skills" and item.name == "README.md")):
                continue
            key = dst_rel if item == src else f"{dst_rel}/{item.name}"
            dst = root / key
            if key in entries or not dst.exists() or dst.resolve() != dst or dst.is_dir() != item.is_dir():
                continue
            digest = _tree_digest if item.is_dir() else _file_digest
            expected = digest(item)
            if expected is not None and digest(dst) == expected:
                entries[key] = expected
    if entries == manifest["entries"] and (root / STAMP_FILE).exists():
        return False
    save_manifest(root, version, entries)
    return True


def register(commands):
    p = commands.add_parser(
        "upgrade",
        help="refresh kit-managed core rules, catalog, and unmodified skills in WAYSLATE_HOME",
    )
    p.add_argument("--dry-run", action="store_true", help="show what would be updated without modifying files")
    p.add_argument("--force", action="store_true", help="overwrite locally modified kit-managed skills (never overwrites rules/user.md)")
    p.add_argument("--no-sync", action="store_true", help="skip refreshing provider skill links")
    p.set_defaults(run=run)


def upgrade_home(root: Path, *, dry_run: bool = False, force: bool = False, kit_version: str = __version__) -> dict:
    kit = kit_root()
    manifest = load_manifest(root)
    recorded: dict[str, str] = dict(manifest.get("entries", {}))
    retired_dir = root / "catalog" / "retired"
    retired = {p.name for p in retired_dir.iterdir() if p.is_dir()} if retired_dir.is_dir() else set()

    updated: list[str] = []
    added: list[str] = []
    skipped_modified: list[str] = []
    skipped_retired: list[str] = []
    current: list[str] = []  # paths that already matched this kit

    for src_rel, dst_rel in SEED:
        src = kit / src_rel
        if not src.exists():
            continue
        if src.is_file():
            dst = root / dst_rel
            if dst.resolve() != dst:
                skipped_modified.append(dst_rel)
                continue
            src_hash = _file_digest(src)
            if not dst.exists():
                added.append(dst_rel)
                if not dry_run:
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src, dst)
                    recorded[dst_rel] = src_hash
            else:
                cur_hash = _file_digest(dst)
                if cur_hash == src_hash:
                    recorded[dst_rel] = src_hash
                    current.append(dst_rel)
                    continue
                prev = recorded.get(dst_rel)
                # rules/core.md is always kit-owned; other files preserve local edits unless --force
                if dst_rel == "rules/core.md" or force or (prev is not None and cur_hash == prev):
                    updated.append(dst_rel)
                    if not dry_run:
                        shutil.copy2(src, dst)
                        recorded[dst_rel] = src_hash
                else:
                    skipped_modified.append(dst_rel)
            continue

        for entry in sorted(src.iterdir()):
            if entry.name.startswith(".") or (entry.name == "README.md" and dst_rel == "skills"):
                continue
            if dst_rel == "skills" and entry.name in retired:
                skipped_retired.append(entry.name)
                continue
            rel_key = f"{dst_rel}/{entry.name}"
            dst = root / rel_key
            if dst.resolve() != dst:
                skipped_modified.append(rel_key)
                continue
            src_hash = _tree_digest(entry) if entry.is_dir() else _file_digest(entry)
            if src_hash is None:
                skipped_modified.append(rel_key)
                continue
            if not dst.exists():
                added.append(rel_key)
                if not dry_run:
                    if entry.is_dir():
                        _copy_tree(entry, dst)
                    else:
                        dst.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(entry, dst)
                    recorded[rel_key] = src_hash
                continue
            cur_hash = _tree_digest(dst) if dst.is_dir() else _file_digest(dst)
            if cur_hash is None:
                # Even --force keeps a linked tree: replacing it would drop links the user made.
                skipped_modified.append(rel_key)
                continue
            if cur_hash == src_hash:
                recorded[rel_key] = src_hash
                current.append(rel_key)
                continue
            prev = recorded.get(rel_key)
            if force or (prev is not None and cur_hash == prev):
                updated.append(rel_key)
                if not dry_run:
                    with staged_replacement(dst) as staged:
                        if entry.is_dir():
                            _copy_tree(entry, staged)
                        else:
                            shutil.copy2(entry, staged)
                    recorded[rel_key] = src_hash
            else:
                skipped_modified.append(rel_key)

    if not dry_run:
        save_manifest(root, kit_version, recorded)
        if git_root(root) == root:
            paths: list[str] = []
            try:
                # Paths that already match can still be uncommitted if an earlier upgrade could not commit.
                paths = _uncommitted(root, [*added, *updated, *current, STAMP_FILE])
                if paths:
                    git_paths(root, "add", "-A", paths=paths)
                    commit(root, f"upgrade: wayslate kit {kit_version}", *paths)
            except (OSError, subprocess.CalledProcessError) as exc:
                if paths:
                    git_paths(root, "reset", "-q", paths=paths, check=False)
                print(f"warning: upgraded files not committed ({exc}). Run `wayslate upgrade` again to retry",
                      file=sys.stderr)

    return {
        "dry_run": dry_run,
        "added": added,
        "updated": updated,
        "skipped_modified": skipped_modified,
        "skipped_retired": skipped_retired,
    }


def run(args):
    root = home()
    if not root.is_dir():
        raise ValueError(f"Wayslate home does not exist yet: {root}. Run `wayslate init-home` or `wayslate start`.")
    with locked(root / ".wayslate-state" / "home.lock"):
        report = upgrade_home(root, dry_run=args.dry_run, force=args.force)
        if not args.dry_run and not args.no_sync and (report["added"] or report["updated"]):
            try:
                refresh(root)
            except (OSError, ValueError, RuntimeError) as exc:
                print(f"warning: provider links need a sync ({exc})", file=sys.stderr)
    if not args.dry_run and (report["added"] or report["updated"]):
        from .index import after_change
        after_change()
    prefix = "would " if args.dry_run else ""
    print(
        f"upgrade: {prefix}add {len(report['added'])}, {prefix}update {len(report['updated'])}, "
        f"kept {len(report['skipped_modified'])} locally modified, skipped {len(report['skipped_retired'])} retired"
    )
    for item in report["skipped_modified"]:
        print(f"  kept modified: {item}")
    return 0
