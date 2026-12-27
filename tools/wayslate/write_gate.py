"""Local approval broker. Run only from a trusted operator or adapter account."""
import hashlib
import json
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
import time

from . import agent_guard, commit_format
from .common import clean_git_env
from .hook_clients import ATTRIBUTION_SIGNATURES
from .receipts import OPERATIONS, command_scope, consume, git, intent, receipt  # noqa: F401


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


def _show_merge(root, kind, commit):
    """Before a person approves a merge: require the reviewed commit, and show what it adds to the default branch."""
    if kind in ("person", "tree"):
        why = agent_guard.PERSON if kind == "person" else "a checkout changes the working tree"
        raise ValueError(f"The guard refuses this to agents even with a receipt, so run it yourself: {why}")
    if kind != "merge":
        return
    if commit is None:
        raise ValueError(f"This merge is not tied to a commit. {agent_guard.PIN}")

    def found(*command):
        return subprocess.run(["git", "-C", str(root), *command], capture_output=True, env=clean_git_env()).returncode == 0

    if not found("cat-file", "-e", f"{commit}^{{commit}}"):
        raise ValueError(f"Commit {commit[:12]} is not in this clone. Fetch it and review it first")
    if not found("symbolic-ref", "-q", "refs/remotes/origin/HEAD"):
        raise ValueError("origin/HEAD is not set, so what this merge adds cannot be shown. "
                         "Run `git remote set-head origin --auto`")
    default = git(root, "symbolic-ref", "--short", "refs/remotes/origin/HEAD").decode().strip()
    changes = git(root, "diff", "--stat", "--no-ext-diff", f"{default}...{commit}").decode("utf-8", "replace")
    print(f"What {commit[:12]} adds to {default}, as you last fetched it:")
    print(changes.rstrip() or " nothing: it is already there")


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
    if args.action == "approve" and (sign := agent_guard.session_sign()):
        raise ValueError(f"Approval is refused inside an agent session, and {sign} is set here")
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
            if args.action == "consume":  # Git runs pre-push without updates when the remote has everything already
                return 0
            raise ValueError("Missing ref updates")
        refs = args.destination.encode() + b"\0" + updates
    elif args.operation == "merge-request":
        words = shlex.split(args.command or "")
        if not words:
            raise ValueError("Missing the exact forge command")
        words, kind, commit = agent_guard.request_of(words)
        if args.action == "approve":
            _show_merge(root, kind, commit)
        refs = command_scope(words)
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
        child.add_argument("operation", choices=OPERATIONS)
        child.add_argument("files", nargs="*")
        child.add_argument("--destination")
        child.add_argument("--updates", type=Path)
        child.add_argument("--command", help="merge-request: the exact forge command to authorize, as one string")
    agent_guard.add_arguments(actions.add_parser("guard", help="deny agent tool calls on the gate surface"))
    message = actions.add_parser("message", help="check attribution footers and the project's commit format")
    message.add_argument("message", type=Path)
    message.add_argument("--policy", type=Path, help="TOML file with [commit_format]; default: CONTEXT.toml of the repository")
    message.add_argument("--branch", help="branch name used to suggest a corrected subject")
    branch = actions.add_parser("branch", help="check a branch name against the project's format")
    branch.add_argument("name")
    branch.add_argument("--policy", type=Path)
    parser.set_defaults(run=run)
