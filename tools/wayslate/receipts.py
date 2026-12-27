"""Single-use approval receipts: how a request is described, stored, checked and spent.

Shared by the approval broker (write_gate) and the agent guard, which only ever reads or spends receipts.
"""
import hashlib
import json
from pathlib import Path
import secrets
import subprocess
import time

from .common import clean_git_env, staged_git_env

OPERATIONS = ("edit", "commit", "push", "merge-request")
LIFETIME = 300


def git(root, *args, env=None):
    """Run Git in the named repository, also from a hook of another one, whose variables would win over `-C`."""
    return subprocess.check_output(["git", "-C", str(root), *args], env=clean_git_env() if env is None else env)


def command_scope(words):
    """Bytes that identify one forge command exactly, for a merge-request receipt."""
    return "\0".join(words).encode("utf-8")


def intent(root, operation, files, refs=b""):
    root = root.resolve(strict=True)
    if Path(git(root, "rev-parse", "--show-toplevel").decode().strip()).resolve() != root:
        raise ValueError("Expected repository root")
    branch = git(root, "symbolic-ref", "--short", "HEAD").decode().strip()
    head = git(root, "rev-parse", "--verify", "HEAD").decode().strip()
    if operation == "edit":
        if not files:
            raise ValueError("Explicit file paths required")
        paths = []
        for name in files:
            target = (root / name).resolve().relative_to(root)
            if not target.parts or ".git" in [part.lower() for part in target.parts]:
                raise ValueError("Protected path")
            paths.append(target.as_posix())
        scope = sorted(set(paths))
    elif operation == "commit":
        scope = git(root, "write-tree", env=staged_git_env(root)).decode().strip()
    elif operation in ("push", "merge-request") and refs.strip():
        scope = hashlib.sha256(refs).hexdigest()
    else:
        raise ValueError("Expected exact push destination and ref updates, or the exact forge command")
    return [str(root), branch, head, operation, scope]


def receipt(state, request):
    key = hashlib.sha256(json.dumps(request).encode()).hexdigest()
    return state / (key + ".json")


def _valid(data, request=None):
    try:
        fresh = 0 < data["expires"] - time.time() <= LIFETIME
        return fresh and (request is None or data["request"] == request)
    except (KeyError, TypeError):
        return False


def peek(state, request):
    """Whether an unspent, unexpired receipt exists for exactly this request. Nothing is spent."""
    try:
        return _valid(json.loads(receipt(state, request).read_bytes()), request)
    except (OSError, ValueError):
        return False


def peek_any(state, root, operation):
    """Whether any unspent receipt for this operation matches the repository's current branch and HEAD."""
    root = root.resolve(strict=True)
    branch = git(root, "symbolic-ref", "--short", "HEAD").decode().strip()
    head = git(root, "rev-parse", "--verify", "HEAD").decode().strip()
    for path in state.glob("*.json"):
        try:
            data = json.loads(path.read_bytes())
            request = data["request"]
            if request[:4] == [str(root), branch, head, operation] and _valid(data):
                return True
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return False


def consume(state, request):
    file = receipt(state, request)
    # Serialize claims before renaming. On Windows two concurrent rename
    # handles can prevent the winner from reopening the claimed file.
    claimed = state / ("used-" + secrets.token_hex(16))
    lock = file.with_suffix(".claim")
    try:
        lock.mkdir()
    except FileExistsError:
        raise FileNotFoundError("Approval already being claimed") from None
    try:
        file.rename(claimed)
        data = json.loads(claimed.read_bytes())
    finally:
        lock.rmdir()
    if not _valid(data, request):
        raise ValueError("Invalid or expired approval")
