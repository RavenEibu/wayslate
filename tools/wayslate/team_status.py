"""CLI adapter for Git branch coordination and committed receipts."""
from datetime import datetime, timezone
import json
from pathlib import Path

from .common import atomic_write
from modules.team.git_coordination import (
    branch_receipt,
    classify_drift,
    local_git,
    make_receipt,
    max_history_receipt,
    parse_historical_receipt,
    user_branches,
)


def register(commands):
    parser = commands.add_parser("team-status", help="compare local (and optionally remote) user branches against main")
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--main", default="main", help="local base branch")
    parser.add_argument("--branch", action="append", help="user/* branch (repeatable)")
    parser.add_argument("--remote", default="origin", help="remote to inspect with --include-remote")
    parser.add_argument("--include-remote", action="store_true", help="also include remote user/* remote-tracking branches")
    parser.add_argument("--no-fail-on-conflict", action="store_true", help="exit 0 even when CONFLICT branches are present")
    parser.add_argument("--receipt", help="read a committed receipt at this repository-relative path (supports {user} placeholder)")
    parser.add_argument("--write-receipt", type=Path, help="write a schema-validated receipt JSON file for the current branch")
    parser.add_argument("--user", help="user_id for --write-receipt")
    parser.add_argument("--task", help="active_task summary for --write-receipt (default: keep the previous one)")
    parser.add_argument("--tasks", action="append", help="optional task identifier for --write-receipt (repeatable)")
    parser.add_argument("--blocker", action="append", dest="blockers", help="optional blocker for --write-receipt (repeatable)")
    parser.add_argument("--next-action", help="optional next_action summary for --write-receipt")
    parser.add_argument("--epoch", type=int, default=1, help="monotonic receipt epoch for --write-receipt")
    parser.add_argument("--json", action="store_true")
    parser.set_defaults(run=run)


def _write_branch_receipt(repo: Path, args, out=None) -> int:
    user_id = args.user
    if not user_id:
        raise ValueError("--write-receipt requires --user <user_id>")
    branch_out = local_git(repo, "rev-parse", "--abbrev-ref", "HEAD")
    branch = branch_out.stdout.decode("utf-8").strip() if branch_out.returncode == 0 else ""
    if branch != f"user/{user_id}" and not branch.startswith(f"user/{user_id}/"):
        raise ValueError("receipt requires the matching user branch")
    target = repo / args.write_receipt.expanduser()
    if (target.resolve() != target or not target.is_relative_to(repo)
            or ".git" in target.relative_to(repo).parts):
        raise ValueError("receipt must be inside the worktree")
    rel_path = target.relative_to(repo).as_posix()
    previous = None
    if target.is_file():
        previous, _ = parse_historical_receipt(json.loads(target.read_bytes()))
    prior = max_history_receipt(repo, "HEAD", rel_path)
    if prior is not None:
        if previous is None or prior["epoch"] > previous["epoch"]:
            previous = prior
    active_task = args.task
    if active_task is None:
        active_task = previous["active_task"] if previous is not None else "active-work"
    tasks = getattr(args, "tasks", None)
    if tasks is None and previous is not None and "tasks" in previous:
        tasks = previous["tasks"]
    blockers = getattr(args, "blockers", None)
    if blockers is None and previous is not None and "blockers" in previous:
        blockers = previous["blockers"]
    next_action = getattr(args, "next_action", None)
    if next_action is None and previous is not None and "next_action" in previous:
        next_action = previous["next_action"]
    learning_scopes = previous.get("learning_scopes") if previous is not None else None
    payload = make_receipt(
        previous=previous,
        user_id=user_id,
        branch=branch,
        updated_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        epoch=args.epoch,
        active_task=active_task,
        learning_scopes=learning_scopes,
        tasks=tasks,
        blockers=blockers,
        next_action=next_action,
    )
    atomic_write(target, (json.dumps(payload, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
    print(json.dumps(payload, indent=2, ensure_ascii=False) if args.json else f"receipt: wrote {target}", file=out)
    return 0


def run(args, out=None):
    repo = args.repo.expanduser().resolve()
    if getattr(args, "write_receipt", None):
        return _write_branch_receipt(repo, args, out)
    include_remote = getattr(args, "include_remote", False)
    branches = args.branch if args.branch is not None else user_branches(
        repo, include_remote=include_remote, remote=getattr(args, "remote", "origin"))
    rows = [classify_drift(repo, branch, main=args.main) for branch in sorted(set(branches))]
    had_invalid_receipt = False
    had_conflict = any(row["classification"] == "CONFLICT" for row in rows)
    if args.receipt:
        for row in rows:
            branch_name = row["branch"]
            logical = branch_name.split("/", 1)[1] if "/" in branch_name and not branch_name.startswith("user/") else branch_name
            # user/<id>/<topic> branches belong to <id>, as in --write-receipt.
            user_slug = logical.removeprefix("user/").split("/", 1)[0]
            receipt_path = args.receipt.replace("{user}", user_slug)
            row["receipt_path"] = receipt_path
            try:
                found = branch_receipt(repo, row["user_head"], receipt_path, expected_branch=logical)
                if found["receipt"]["user_id"] != user_slug:
                    raise ValueError(
                        f"receipt user_id {found['receipt']['user_id']!r} does not match branch owner {user_slug!r}")
                row.update(found)
                row["receipt_status"] = "OK"
            except ValueError as exc:
                msg = str(exc)
                if "is missing" in msg:
                    row["receipt_status"] = "MISSING"
                else:
                    row["receipt_status"] = "INVALID"
                    had_invalid_receipt = True
                row["receipt_error"] = msg
    if args.json:
        print(json.dumps({"branches": rows}, ensure_ascii=False, indent=2), file=out)
    elif not rows:
        print("No local user branches.", file=out)
    else:
        for row in rows:
            print(f"{row['branch']} vs {row['main']}: {row['classification']}", file=out)
            for path in row["overlap"]:
                print(f"  {path}", file=out)
            if "receipt" in row:
                print("  " + json.dumps(row["receipt"], ensure_ascii=False, sort_keys=True), file=out)
            elif "receipt_status" in row:
                print(f"  receipt {row['receipt_status']}: {row.get('receipt_error', '')}", file=out)
    if had_invalid_receipt:
        return 1
    if had_conflict and not getattr(args, "no_fail_on_conflict", False):
        return 2
    return 0
