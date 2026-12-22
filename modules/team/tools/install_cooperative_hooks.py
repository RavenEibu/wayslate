#!/usr/bin/env python3
"""Install clone-local hooks that run a committed tool snapshot."""

import hashlib
import os
from pathlib import Path
import shlex
import sys
import tempfile

from cooperative_branch_guard import verify_live_context
from forge import Forge
from team_common import Blocked, argument_parser, git, git_dir, load_config, report, state_lock


SCRIPTS = ("cooperative_branch_guard.py", "forge.py", "pre_push_check.py",
           "receipt_schema.py", "single_checkout.py", "team_common.py", "team_receipt.py")
ENTRY_POINTS = {
    "pre-commit": ("cooperative_branch_guard.py", "--action", "commit"),
    "pre-push": ("pre_push_check.py",),
    "post-checkout": ("cooperative_branch_guard.py", "--action", "startup"),
}


def read_snapshot(root):
    try:
        directory = Path(__file__).resolve().parent.relative_to(root).as_posix()
    except ValueError as exc:
        raise Blocked("Install from the team's committed tools inside this checkout.") from exc
    head = git(root, "rev-parse", "--verify", "HEAD").strip()
    scripts = {}
    for name in SCRIPTS:
        path = directory + "/" + name
        entry = git(root, "--literal-pathspecs", "ls-tree", head, "--", path)
        if not entry.startswith(("100644 blob ", "100755 blob ")):
            raise Blocked(f"Commit the regular hook dependency {name} before installing.")
        scripts[name] = git(root, "cat-file", "blob", f"{head}:{path}").encode("utf-8", "surrogateescape")
    return scripts


def verify_file(path, data, executable=False):
    if path.is_symlink() or (path.exists() and (
            not path.is_file() or path.read_bytes() != data
            or (executable and not os.access(path, os.X_OK)))):
        raise Blocked(f"Preserve or reconcile the existing file {path.name} before installing.")


def publish(path, data, mode):
    if path.exists():
        return
    fd, temporary = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as output:
            output.write(data)
        os.chmod(temporary, mode)
        # Publish without replacing a file created after the initial inspection.
        os.link(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def install(root, config_path, *, dry_run):
    root = root.resolve()
    config = load_config(root, config_path)
    verify_live_context(root, config, Forge(config))
    gitmeta = git_dir(root)
    if git(root, "config", "--get-all", "core.hooksPath", allowed=(0, 1)):
        raise Blocked("Reconcile the existing core.hooksPath before installing.")
    hooks = gitmeta / "hooks"
    if hooks.is_symlink() or (hooks.exists() and not hooks.is_dir()):
        raise Blocked("The default hooks directory is unsafe.")
    scripts = read_snapshot(root)
    digest = hashlib.sha256()
    for name, data in scripts.items():
        digest.update(name.encode() + b"\0" + hashlib.sha256(data).digest())
    snapshot = hooks / ("wayslate-team-" + digest.hexdigest())
    if snapshot.is_symlink() or (snapshot.exists() and not snapshot.is_dir()):
        raise Blocked("The committed tool snapshot directory is unsafe.")
    wrappers = {}
    for hook, (script, *arguments) in ENTRY_POINTS.items():
        argv = [sys.executable, "-E", "-s", "-B", str(snapshot / script), "--root", str(root)]
        if config_path is not None:
            argv.extend(("--config", str(config_path.resolve())))
        argv.extend(arguments)
        suffix = ' "$@"' if hook == "pre-push" else ""
        wrappers[hook] = ("#!/bin/sh\n# Wayslate team guard\nexec " + shlex.join(argv) + suffix + "\n").encode()
    for name, data in wrappers.items():
        verify_file(hooks / name, data, executable=True)
    for name, data in scripts.items():
        verify_file(snapshot / name, data)
    if not dry_run:
        with state_lock(gitmeta / "wayslate-team-install.lock"):
            snapshot.mkdir(mode=0o700, parents=True, exist_ok=True)
            for name, data in scripts.items():
                publish(snapshot / name, data, 0o600)
                verify_file(snapshot / name, data)
            for name, data in wrappers.items():
                publish(hooks / name, data, 0o700)
                verify_file(hooks / name, data, executable=True)
    return {"decision": "PREVIEW" if dry_run else "INSTALLED", "hooks": list(wrappers)}


def main():
    parser = argument_parser(__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--install", action="store_true")
    args = parser.parse_args()
    return report(lambda: install(args.root, args.config, dry_run=args.dry_run))


if __name__ == "__main__":
    raise SystemExit(main())
