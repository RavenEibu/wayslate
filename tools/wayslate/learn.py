"""Capture a lesson and commit it when Git is available."""
import hashlib
import re
import subprocess
import sys
from datetime import datetime, timezone

from .common import atomic_write, author, commit, git, git_root, home, locked

from modules.knowledge.secrets import SECRET, has_secret


def register(commands):
    parser = commands.add_parser("learn", help="save a lesson from standard input or --message")
    parser.add_argument("slug")
    parser.add_argument("-m", "--message", help="inline lesson text (normalized with a trailing newline; prefer stdin/heredoc for multi-line or sensitive prose)")
    parser.add_argument("--provider", default="unknown")
    parser.add_argument("--task", default="general")
    parser.set_defaults(run=run)


def run(args):
    message = getattr(args, "message", None)
    if message is not None:
        if not message.strip():
            raise ValueError("provide a nonempty lesson with --message or standard input")
        if not sys.stdin.isatty():
            piped = sys.stdin.read()
            if piped.strip():
                raise ValueError("pass lesson text either with --message or on standard input, not both")
        body = message.strip() + "\n"
    else:
        body = sys.stdin.read()
    return capture(args, body)


def capture(args, body):
    lines = [str(number) for number, line in enumerate(body.splitlines(), 1) if SECRET.search(line)]
    if lines or any(SECRET.search(value) for value in (args.slug, args.provider, args.task)):
        detail = f" on input lines {', '.join(lines)}" if lines else " in lesson metadata"
        print(f"REJECTED: possible secret value{detail}. Remove the value and retry.", file=sys.stderr)
        return 3
    slug = re.sub(r"[^a-z0-9]+", "-", args.slug.lower())[:48].strip("-")
    if not slug or not body.strip():
        raise ValueError("provide a slug and a nonempty lesson on standard input")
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
                if lesson.is_file():
                    header, separator, recorded = lesson.read_bytes().partition(b"\n---\n\n")
                    if header.startswith(b"---\n") and separator and recorded == contents:
                        print("NOOP: identical lesson already recorded")
                        return 0
        header = (
            f"---\nobserved_at: {stamp}\nsha: {digest}\nuser: {author()}\n"
            f"provider: {args.provider}\ntask: {args.task}\n---\n\n"
        )
        atomic_write(path, header.encode("utf-8") + contents)

        try:
            if git_root(root) != root:
                raise ValueError("Wayslate home is outside its own Git worktree")
            relative = path.relative_to(root).as_posix()
            git(root, "add", "--", relative)
            commit(root, f"lesson({args.provider}): {slug}", relative)
        except (OSError, ValueError, subprocess.CalledProcessError):
            print("warning: lesson saved without a Git commit", file=sys.stderr)
    from .index import after_change
    after_change([path.relative_to(root).as_posix()])
    print(path)
    return 0
