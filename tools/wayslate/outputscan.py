"""Scan what is about to leave (a diff, file names, a commit message) for the terms you must not publish.

The terms are your personal and project deny terms. A hit is reported by kind, line and fingerprint, never by its
text, and a file name that holds a term is not printed either. Nothing here uses a model or the network.
"""
import subprocess
import sys

from . import controls, drafts


def _git(args, root):
    return subprocess.run(["git", "-C", str(root), "--no-optional-locks", *args], capture_output=True).stdout


def _added_lines(diff):
    """Yield (path, new line number, text) for each added line of a unified diff with no context."""
    path, number = None, 0
    for line in diff.decode("utf-8", errors="replace").splitlines():
        if line.startswith("+++ "):
            path = None if line[4:].strip() == "/dev/null" else line[4:].strip().removeprefix("b/")
        elif line.startswith("@@"):
            try:
                number = int(line.split("+", 1)[1].split()[0].split(",")[0]) - 1
            except (IndexError, ValueError):
                number = 0
        elif line.startswith("+") and not line.startswith("+++"):
            number += 1
            yield path, number, line[1:]


def scan(terms, *, names=(), diff=b"", message=""):
    """Return [(kind, where, fingerprint)] where `where` never contains a term."""
    found = []
    for index, name in enumerate(names, 1):
        found += [("name", f"file {index}", fp) for fp, _ in drafts.hits(name, terms)]
    for path, number, text in _added_lines(diff):
        for fp, _ in drafts.hits(text, terms):
            clean = path if path and not drafts.hits(path, terms) else "(file name withheld)"
            found.append(("diff", f"{clean}:{number}", fp))
    if message:
        found += [("message", f"line {n}", fp) for fp, n in drafts.hits(message, terms)]
    return found


def run(args):
    from .common import home
    from .standing_rules import nearest_workspace
    from pathlib import Path
    project = args.project
    if project is None and (workspace := nearest_workspace(Path.cwd())):
        project = workspace / "CONTEXT.toml"
    try:
        merged = controls.effective(project)
        if args.if_enabled and not merged["scan_output"]:
            return 0
        terms = drafts.terms_for(project, args.audience)
        names, diff, message = [], b"", ""
        root = Path(args.repo or ".").resolve()
        if args.staged:
            names = _git(["diff", "--cached", "--name-only", "-z"], root).decode("utf-8", "replace").split("\0")
            diff = _git(["diff", "--cached", "-U0", "--no-color", "--no-ext-diff"], root)
        elif args.range:
            names = _git(["diff", "--name-only", "-z", args.range], root).decode("utf-8", "replace").split("\0")
            diff = _git(["diff", "-U0", "--no-color", "--no-ext-diff", args.range], root)
        if args.message:
            message = args.message.read_text(encoding="utf-8", errors="replace")
        if args.text:
            message += args.text.read_text(encoding="utf-8", errors="replace") if str(args.text) != "-" else sys.stdin.read()
        found = scan(terms, names=[n for n in names if n], diff=diff, message=message) if terms else []
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    if not found:
        return 0
    print(f"{len(found)} forbidden term(s) found; none is shown:", file=sys.stderr)
    for kind, where, fingerprint in found[:25]:
        print(f"  {kind} {where} [{fingerprint}]", file=sys.stderr)
    return 1


def add_arguments(parser):
    from pathlib import Path
    parser.add_argument("--staged", action="store_true", help="scan the staged changes: file names and added lines")
    parser.add_argument("--range", metavar="REV..REV", help="scan the changes between two revisions")
    parser.add_argument("--message", type=Path, help="scan a commit message file")
    parser.add_argument("--text", type=Path, help="scan a text file")
    parser.add_argument("--repo", type=Path, help="repository to read (default: the current directory)")
    parser.add_argument("--audience", help="also refuse the terms listed for this audience")
    parser.add_argument("--project", type=Path, help="CONTEXT.toml with [controls] (default: the workspace's)")
    parser.add_argument("--if-enabled", action="store_true", help="do nothing unless scan_output is on in your controls")
