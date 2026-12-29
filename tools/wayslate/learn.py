"""Capture a lesson and commit it when Git is available."""
import hashlib
import re
import subprocess
import sys
from datetime import datetime, timezone

from .common import atomic_write, author, commit, failure_reason, git, git_root, home, locked
from .lessons import newlines, parse

from modules.knowledge.secrets import has_secret


def register(commands):
    parser = commands.add_parser("learn", help="save a lesson from standard input or --message")
    parser.add_argument("slug")
    parser.add_argument("-m", "--message", help="inline lesson text (normalized with a trailing newline; standard input is ignored; prefer stdin/heredoc for multi-line or sensitive prose)")
    parser.add_argument("--provider", default="unknown")
    parser.add_argument("--task", default="general")
    parser.set_defaults(run=run)


def run(args):
    message = getattr(args, "message", None)
    if message is not None:
        if not message.strip():
            raise ValueError("provide a nonempty lesson with --message or standard input")
        # Leave stdin alone: agents often inherit an open pipe that never reaches end of file.
        body = message.strip() + "\n"
    else:
        body = sys.stdin.read()
    return capture(args, body)


def capture(args, body, *, out=None, err=None):
    """Save one lesson and return the exit code. ``out`` and ``err`` are streams for the messages (default: the usual ones)."""
    err = sys.stderr if err is None else err
    lines = [str(number) for number, line in enumerate(body.splitlines(), 1) if has_secret(line)]
    if lines or any(has_secret(value) for value in (args.slug, args.provider, args.task)):
        detail = f" on input lines {', '.join(lines)}" if lines else " in lesson metadata"
        print(f"REJECTED: possible secret value{detail}. Remove the value and retry.", file=err)
        return 3
    slug = re.sub(r"[^a-z0-9]+", "-", args.slug.lower())[:48].strip("-")
    if not slug:
        raise ValueError("the slug needs a letter from a to z or a digit, because it becomes part of the file name. "
                         "The lesson itself can be in any language")
    if not body.strip():
        raise ValueError("provide a nonempty lesson with --message or standard input")
    if any(not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", value) for value in (args.provider, args.task)):
        raise ValueError("provider and task must be identifiers")

    root = home()
    learning = root / "learning"
    inbox = learning / "inbox"
    contents = body.encode("utf-8")
    digest = hashlib.sha256(contents).hexdigest()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = inbox / f"{stamp}-{digest}-{slug}.md"
    with locked(root / ".wayslate-state" / "home.lock"):
        for directory in (inbox, learning / "applied"):
            for lesson in directory.glob("*.md"):
                recorded = parse(lesson.read_bytes()) if lesson.is_file() else None
                if recorded and newlines(recorded.body) == newlines(contents):
                    print("NOOP: identical lesson already recorded", file=out)
                    return 0
        header = (
            f"---\nobserved_at: {stamp}\nsha: {digest}\nuser: {author()}\n"
            f"provider: {args.provider}\ntask: {args.task}\n---\n\n"
        )
        atomic_write(path, header.encode("utf-8") + contents)

        relative = path.relative_to(root).as_posix()
        added = False
        try:
            if git_root(root) != root:
                raise ValueError("Wayslate home is outside its own Git worktree")
            git(root, "add", "--", relative)
            added = True
            commit(root, f"lesson({args.provider}): {slug}", relative)
        except (OSError, ValueError, subprocess.CalledProcessError) as error:
            if added:
                # A lesson left staged would make every later `apply` refuse to run.
                git(root, "rm", "-q", "--cached", "--", relative, check=False)
            print(f"warning: lesson saved without a Git commit ({failure_reason(error)})", file=err)
    from .index import after_change
    after_change([relative], say=lambda message: print(message, file=err))
    print(path, file=out)
    return 0
