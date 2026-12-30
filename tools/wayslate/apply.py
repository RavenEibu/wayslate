"""Apply a Git patch as one transaction: verify, confirm, commit, archive, and refresh provider links.

The commit holds the patch, its archived proposal, and the lessons it came from. Any failure before
the commit exists puts all three back.
"""
import hashlib
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from . import rule_blocks, rule_copies
from .common import clean_git_env, commit, git, git_paths, git_root, home, is_link, locked
from .lessons import lesson_path, parse as parse_lesson
from .review import history as review_history
from .sync import refresh

# Patch content lines start with a space, "+", "-", or "\\", so a match at column zero is metadata.
LESSONS_HEADER = re.compile(rb"^X-Wayslate-Lessons:([^\r\n]*)", re.IGNORECASE | re.MULTILINE)
LESSON_ENTRY = re.compile(r"([^\s,:/\\]+\.md):([0-9a-fA-F]{64})")


def register(commands):
    parser = commands.add_parser("apply", help="preview, verify, apply, and commit a proposal patch")
    parser.add_argument("patch")
    parser.add_argument("--yes", "-y", action="store_true", help="apply without interactive confirmation prompt")
    parser.add_argument("--candidate", help="verify that this review candidate SHA-256 has an approved steward decision")
    parser.add_argument("--no-sync", action="store_true", help="skip refreshing provider skill links and copied rules")
    parser.set_defaults(run=run)


def _check_candidate_approval(root: Path, candidate_id: str, data: bytes) -> dict:
    chain = review_history(root / "learning" / "decisions", candidate_id)
    decisions = chain.get("decisions", [])
    if not decisions:
        raise ValueError(f"candidate {candidate_id[:12]} has no steward decision yet; run `wayslate review decide`")
    if decisions[-1].get("patch_sha256") != hashlib.sha256(data).hexdigest():
        raise ValueError("the latest decision does not cover this patch. Use review decide --patch")
    latest = decisions[-1]["decision"]
    if latest not in ("APPROVE_FOR_PROMOTION", "KEEP_LOCAL"):
        raise ValueError(
            f"candidate {candidate_id[:12]} latest decision is {latest!r}, not APPROVE_FOR_PROMOTION or KEEP_LOCAL"
        )
    return chain["candidate"]


def linked_lessons(data: bytes, candidate: dict | None = None) -> dict[str, set[str]]:
    """Return {lesson filename: expected digests} from the patch metadata and the approved candidate."""
    expected: dict[str, set[str]] = {}
    for match in LESSONS_HEADER.finditer(data):
        entries = re.split(r"[,\s]+", match[1].decode("utf-8", errors="replace").strip(", \t"))
        for entry in entries:
            parsed = LESSON_ENTRY.fullmatch(entry)
            if not parsed:
                raise ValueError("X-Wayslate-Lessons requires filename.md:sha256 entries")
            expected.setdefault(parsed[1], set()).add(parsed[2].lower())
    if candidate:
        expected.setdefault(candidate["lesson"], set()).add(candidate["sha256"])
    return expected


def lesson_moves(root: Path, expected: dict[str, set[str]]) -> list[tuple[Path, Path]]:
    """Check every linked lesson against its digest and return the inbox -> applied moves."""
    if expected and (root / "learning").is_symlink():
        raise ValueError("unsafe learning directory: symlink")
    moves = []
    for name, digests in sorted(expected.items()):
        source = lesson_path(root / "learning" / "inbox", name)
        target = lesson_path(root / "learning" / "applied", name)
        if source.is_file() and target.exists():
            raise ValueError(f"linked lesson {name} is already in learning/applied")
        # /improve archives lessons when it writes a proposal, and one lesson can support several patches.
        current = source if source.is_file() else target
        if not current.is_file():
            raise ValueError(f"linked lesson {name} is missing from learning/inbox")
        raw = current.read_bytes()
        lesson = parse_lesson(raw)
        # Accept the lesson digest shown by `review list` or the digest of the whole file.
        actual = {hashlib.sha256(raw).hexdigest()} | ({lesson.sha256} if lesson else set())
        if not digests <= actual:
            raise ValueError(f"linked lesson {name} changed after it was reviewed. Review it and rebuild the patch")
        if current == source:
            moves.append((source, target))
    return moves


def patch_paths(root: Path, data: bytes) -> list[str]:
    """List every path the patch touches, with both ends of a rename, without changing the home."""
    with TemporaryDirectory(prefix="wayslate-index-") as directory:
        env = {**clean_git_env(), "GIT_INDEX_FILE": str(Path(directory) / "index")}
        if git(root, "rev-parse", "-q", "--verify", "HEAD", check=False).returncode == 0:
            git(root, "read-tree", "HEAD", env=env)
        git(root, "apply", "--cached", "-", input=data, env=env)
        names = git(root, "diff", "--cached", "--name-only", "--no-renames", "-z", env=env).stdout
    return [os.fsdecode(name) for name in names.split(b"\0") if name]


def _head(root: Path) -> bytes:
    return git(root, "rev-parse", "-q", "--verify", "HEAD", check=False).stdout


class Transaction:
    """Undo file moves, index entries, and patched files unless the commit was created."""

    def __init__(self, root: Path, changed: list[str]):
        self.root, self.changed = root, changed
        self.head = _head(root)
        self.moved: list[tuple[Path, Path]] = []
        self.staged = list(changed)
        parents = {parent for path in changed for parent in (root / path).parents if parent.is_relative_to(root)}
        self.new_directories = sorted((p for p in parents if not p.exists()), key=lambda p: -len(p.parts))

    def move(self, source: Path, target: Path) -> None:
        """Move a file and stage both ends."""
        relative = [path.relative_to(self.root).as_posix() for path in (target, source)]
        tracked = git(self.root, "ls-files", "--", relative[1]).stdout
        target.parent.mkdir(parents=True, exist_ok=True)
        source.rename(target)
        self.moved.append((source, target))
        stage = relative if tracked else relative[:1]
        self.staged += stage
        git(self.root, "add", "-f", "-A", "--", *stage)

    def __enter__(self):
        return self

    def __exit__(self, kind, error, traceback):
        if kind is not None and _head(self.root) == self.head:
            try:
                self.rollback()
            except (OSError, subprocess.CalledProcessError) as problem:
                print(f"warning: rollback is incomplete ({problem}). Check `git status` in {self.root}", file=sys.stderr)
        return False

    def rollback(self) -> None:
        for source, target in reversed(self.moved):
            target.rename(source)
        # The tracked files matched HEAD and the new paths did not exist before this transaction.
        git_paths(self.root, "reset", "-q", paths=self.staged, check=False)
        indexed = set(git(self.root, "ls-files", "-z").stdout.split(b"\0"))
        known = [path for path in self.changed if os.fsencode(path) in indexed]
        for path in set(self.changed) - set(known):
            (self.root / path).unlink(missing_ok=True)
        if known:
            git(self.root, "checkout-index", "-q", "-f", "-z", "--stdin",
                input=b"".join(os.fsencode(path) + b"\0" for path in known))
        for directory in self.new_directories:
            if directory.is_dir() and not any(directory.iterdir()):
                directory.rmdir()


def _tracked_changes(root: Path) -> bool:
    if git(root, "diff", "--cached", "--name-only", "-z").stdout:
        print("The Wayslate home has unrelated staged changes. Commit or unstage them before applying a proposal.",
              file=sys.stderr)
        return True
    if git(root, "status", "--porcelain", "--untracked-files=no").stdout:
        print("The Wayslate home has tracked changes. Commit them before applying a proposal.", file=sys.stderr)
        return True
    return False


@dataclass(frozen=True)
class Plan:
    """What applying one patch would do. Equal plans mean that nothing relevant changed in between."""
    changed: list[str]
    archive: list[tuple[Path, Path]]
    moves: list[tuple[Path, Path]]


def _plan(root: Path, patch: Path, data: bytes, candidate_id: str | None) -> Plan | None:
    """Check the patch against the home without changing it. Returns None when the home has open changes."""
    candidate = _check_candidate_approval(root, candidate_id, data) if candidate_id else None
    expected = linked_lessons(data, candidate)
    if _tracked_changes(root):
        return None
    moves = lesson_moves(root, expected)

    archive = []
    if patch.is_relative_to(root / "learning" / "proposals"):
        target = root / "learning" / "applied" / patch.name
        if target.exists() or is_link(target):
            raise ValueError("a proposal with this filename has already been archived")
        archive = [(patch, target)]
    git(root, "apply", "--check", "--index", "-", input=data)
    changed = patch_paths(root, data)
    reserved = {path.relative_to(root).as_posix() for move in archive + moves for path in move}
    if reserved.intersection(changed):
        raise ValueError("a proposal patch cannot edit its own source, archive, or linked lesson files")
    return Plan(changed, archive, moves)


def run(args):
    root = home()
    proposals = root / "learning" / "proposals"
    patch = Path(args.patch).expanduser()
    if not patch.is_file():
        patch = proposals / patch
    if not patch.is_file():
        raise ValueError("proposal patch was not found")
    patch = patch.resolve()
    if git_root(root) != root:
        raise ValueError("apply requires the Wayslate home to be the root of a Git worktree")

    lock = root / ".wayslate-state" / "home.lock"
    candidate_id = getattr(args, "candidate", None)
    with locked(lock):
        data = patch.read_bytes()
        plan = _plan(root, patch, data, candidate_id)
    if plan is None:
        return 4
    stat = git(root, "apply", "--stat", "-", input=data, check=False).stdout.decode("utf-8", errors="replace").strip()
    if stat:
        print(stat)
    for source, _ in plan.moves:
        print(f"archives lesson: {source.name}")
    # Ask without the lock: an open question must not hold up every other Wayslate command.
    if not getattr(args, "yes", False):
        if not (sys.stdin.isatty() and sys.stdout.isatty()):
            raise ValueError("non-interactive apply requires --yes")
        print(data.decode("utf-8", errors="replace"))
        try:
            answer = input(f"Apply proposal {patch.name}? [y/N]: ").strip().lower()
        except EOFError:
            answer = ""
        if answer not in ("y", "yes"):
            print("aborted: proposal was not applied", file=sys.stderr)
            return 2

    with locked(lock):
        # Another command may have changed the home while the question was open.
        if is_link(patch) or not patch.is_file() or patch.read_bytes() != data:
            raise ValueError("the proposal changed while it was being confirmed. Nothing was applied")
        current = _plan(root, patch, data, candidate_id)
        if current is None:
            return 4
        if current != plan:
            raise ValueError("the proposal or its lessons changed while it was being confirmed. Nothing was applied")
        changed, archive, moves = plan.changed, plan.archive, plan.moves

        with Transaction(root, changed) as transaction:
            git(root, "apply", "--index", "-", input=data)
            for source, target in archive + moves:
                transaction.move(source, target)
            # Naming the paths keeps anything staged by another process out of this commit.
            commit(root, f"apply: {patch.stem}", *transaction.staged)

        from .index import after_change
        after_change(transaction.staged)

        print(f"applied: {patch.stem}")
        if getattr(args, "no_sync", False):
            return 0
        try:
            if refresh(root):
                print("warning: some provider links were skipped", file=sys.stderr)
            if "rules/user.md" in changed:
                rule_blocks.refresh_recorded(root)
                rule_copies.tell_old(root)
        except (OSError, ValueError, RuntimeError) as error:
            print(f"warning: provider links need a sync ({error})", file=sys.stderr)
    return 0
