"""Local approval broker. Run only from a trusted operator or adapter account."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

from . import agent_guard, commit_format
from .hook_clients import ATTRIBUTION_SIGNATURES
from .agent_guard import in_agent_session


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args])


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
        scope = git(root, "write-tree").decode().strip()
    elif operation == "push" and refs.strip():
        scope = hashlib.sha256(refs).hexdigest()
    else:
        raise ValueError("Expected exact push destination and ref updates")
    return [str(root), branch, head, operation, scope]


def receipt(state, request):
    key = hashlib.sha256(json.dumps(request).encode()).hexdigest()
    return state / (key + ".json")


def consume(state, request):
    file = receipt(state, request)
    # Serialize claims before renaming. On Windows two concurrent rename
    # handles can prevent the winner from reopening the claimed file.
    import secrets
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
    if data["request"] != request or not 0 < data["expires"] - time.time() <= 300:
        raise ValueError("Invalid or expired approval")


_TRAILER = re.compile(
    r"^(?:co-authored-by|generated-by|assisted-by|ai-[\w-]+)\s*:"
    r"|^(?:generated|assisted|co-authored)\s+(?:with|by)\b"
    r"|^(?:authored|written|created|made)\s+with\b",
    re.IGNORECASE,
)
_SIGNATURE = re.compile("|".join(ATTRIBUTION_SIGNATURES), re.IGNORECASE)


def check_message(message, policy=None, branch=None):
    for line in message.splitlines():
        # Ignore decoration before the text: emoji, quote and list markers, brackets.
        text = re.sub(r"^[\W_]+", "", line)
        if _TRAILER.search(text) or _SIGNATURE.search(line):
            raise ValueError("Attribution footer prohibited")
    if policy is not None:
        lines = [line for line in message.splitlines() if line.strip() and not line.startswith("#")]
        commit_format.check_subject(policy, lines[0].rstrip() if lines else "", branch)


def _current_branch():
    try:
        return git(Path("."), "symbolic-ref", "--short", "HEAD").decode().strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def run(args):
    if args.action == "guard":
        return agent_guard.run(args)
    if args.action == "message":
        policy = commit_format.load(args.policy) if args.policy else commit_format.discover()
        check_message(args.message.read_text(encoding="utf-8"), policy, args.branch or _current_branch())
        return 0
    if args.action == "branch":
        policy = commit_format.load(args.policy) if args.policy else commit_format.discover()
        commit_format.check_branch(policy, args.name)
        return 0
    if args.action == "approve" and in_agent_session():
        raise ValueError("Approval is refused inside an agent session")
    root, state = args.root.resolve(), args.state.resolve(strict=True)
    if state.is_relative_to(root):
        raise ValueError("Keep broker state outside the product")
    refs = b""
    if args.operation == "push":
        if not args.destination:
            raise ValueError("Missing push destination")
        if args.action == "approve" and not args.updates:
            raise ValueError("Missing reviewed updates file")
        updates = args.updates.read_bytes() if args.action == "approve" else sys.stdin.buffer.read()
        if not updates.strip():
            raise ValueError("Missing ref updates")
        refs = args.destination.encode() + b"\0" + updates
    request = intent(root, args.operation, args.files, refs)
    if args.action == "approve":
        if not sys.stdin.isatty():
            raise ValueError("Interactive operator terminal required")
        print(json.dumps(request))
        if refs:
            print(json.dumps(refs.decode()))
        if input("Type the branch to confirm scope: ") != request[1] or input(
            "Type the operation to authorize one use: "
        ) != args.operation:
            raise ValueError("Approval cancelled")
        file = receipt(state, request)
        with tempfile.NamedTemporaryFile(mode="w", dir=state, delete=False, encoding="utf-8") as stream:
            json.dump({"request": request, "expires": time.time() + 300}, stream)
        Path(stream.name).replace(file)
    else:
        consume(state, request)
    return 0


def register(commands):
    parser = commands.add_parser("gate", help="authorize one protected product operation")
    actions = parser.add_subparsers(dest="action", required=True)
    for action in ("approve", "consume"):
        child = actions.add_parser(action)
        child.add_argument("--root", type=Path, required=True)
        child.add_argument("--state", type=Path, required=True)
        child.add_argument("operation", choices=("edit", "commit", "push"))
        child.add_argument("files", nargs="*")
        child.add_argument("--destination")
        child.add_argument("--updates", type=Path)
    agent_guard.add_arguments(actions.add_parser("guard", help="deny agent tool calls on the gate surface"))
    message = actions.add_parser("message", help="check attribution footers and the project's commit format")
    message.add_argument("message", type=Path)
    message.add_argument("--policy", type=Path, help="TOML file with [commit_format]; default: CONTEXT.toml of the repository")
    message.add_argument("--branch", help="branch name used to suggest a corrected subject")
    branch = actions.add_parser("branch", help="check a branch name against the project's format")
    branch.add_argument("name")
    branch.add_argument("--policy", type=Path)
    parser.set_defaults(run=run)
