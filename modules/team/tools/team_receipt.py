#!/usr/bin/env python3
"""Publish optional, self-reported activity for the authenticated contributor.

Uses the unified wayslate-user-receipt/v1 schema with full read compatibility
for historical activity envelopes and Git-history epoch verification before write.
"""

from datetime import datetime, timezone
import json

from cooperative_branch_guard import verify_live_context
from forge import Forge
from receipt_schema import SCHEMA, make_unified_receipt, parse_receipt_record
from team_common import (Blocked, argument_parser, atomic_write, git, git_dir, load_config,
                         local_path, read_json, report, state_lock)


def receipt_path(config, login):
    config.own_branch(login)
    return f"{config.receipt_dir}/{login}.json"


def verify_receipt(raw, config, login, *, containing_commit=None):
    record = read_json(raw)
    try:
        validated, _ = parse_receipt_record(
            record,
            expected_user=login,
            expected_branch=config.own_branch(login),
            containing_commit=containing_commit,
        )
    except ValueError as exc:
        raise Blocked(str(exc)) from exc
    return validated


def _max_committed_receipt(root, config, login, relative):
    shallow = git(root, "rev-parse", "--is-shallow-repository").strip()
    if shallow == "true":
        raise Blocked("Cannot verify monotonic receipt epoch in a shallow repository.")
    head = git(root, "rev-parse", "--verify", "HEAD^{commit}", allowed=(0, 128)).strip()
    if not head:
        return None, []
    commits = git(root, "--literal-pathspecs", "log", "--first-parent",
                  "--format=%H", head, "--", relative).splitlines()
    highest = None
    warnings = []
    for oid in commits:
        commit_id = oid.strip()
        if not commit_id:
            continue
        tree_entry = git(root, "--literal-pathspecs", "ls-tree", "-z", commit_id, "--", relative)
        if not tree_entry:
            continue
        if not tree_entry.startswith(("100644 blob ", "100755 blob ")):
            warnings.append(f"Skipped non-file historical receipt at {commit_id[:12]}.")
            continue
        blob = git(root, "show", f"{commit_id}:{relative}")
        try:
            record = read_json(blob)
            parsed, _ = parse_receipt_record(
                record,
                expected_user=login,
                expected_branch=None,
                containing_commit=commit_id,
            )
        except (Blocked, ValueError, json.JSONDecodeError) as exc:
            warnings.append(f"Skipped unparseable historical receipt at {commit_id[:12]}: {exc}")
            continue
        if highest is None or parsed["epoch"] > highest["epoch"]:
            highest = parsed
    return highest, warnings


def update(root, config, login, *, init=False, tasks=None, blockers=None, next_action=None, active_task=None):
    relative = receipt_path(config, login)
    branch = config.own_branch(login)
    with state_lock(git_dir(root) / "wayslate-team-receipt.lock"):
        path = local_path(root, relative)
        committed_max, history_warnings = _max_committed_receipt(root, config, login, relative)
        local_prev = None
        if path.exists():
            if init:
                raise Blocked("This contributor already has an activity receipt.")
            if not path.is_file():
                raise Blocked("The receipt path must be a regular file.")
            local_prev = verify_receipt(path.read_bytes(), config, login)
            if committed_max is not None:
                if local_prev["epoch"] < committed_max["epoch"]:
                    raise Blocked("Local receipt epoch is stale relative to committed history.")
                if local_prev["epoch"] == committed_max["epoch"] and local_prev != committed_max:
                    raise Blocked("Local receipt conflicts with committed receipt at the same epoch.")

        base = local_prev if local_prev is not None else committed_max
        if base is not None:
            next_epoch = base["epoch"] + 1
            cur_tasks = list(base.get("tasks", []))
            cur_blockers = list(base.get("blockers", []))
            cur_next_action = base.get("next_action", "")
            cur_active_task = base.get("active_task", "")
            cur_learning_scopes = base.get("learning_scopes")
        else:
            next_epoch = 1
            cur_tasks = []
            cur_blockers = []
            cur_next_action = ""
            cur_active_task = ""
            cur_learning_scopes = None

        if tasks is not None:
            cur_tasks = list(tasks)
            if active_task is None:
                cur_active_task = cur_tasks[0][:128] if cur_tasks else ""
        if blockers is not None:
            cur_blockers = list(blockers)
        if next_action is not None:
            cur_next_action = next_action
        if active_task is not None:
            cur_active_task = active_task

        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        try:
            receipt = make_unified_receipt(
                user_id=login,
                epoch=next_epoch,
                updated_at=now,
                active_task=cur_active_task,
                branch=branch,
                learning_scopes=cur_learning_scopes,
                tasks=cur_tasks,
                blockers=cur_blockers,
                next_action=cur_next_action,
                previous=base,
            )
        except ValueError as exc:
            raise Blocked(str(exc)) from exc

        path.parent.mkdir(parents=True, exist_ok=True)
        payload = (json.dumps(receipt, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")
        atomic_write(path, payload)
    result = {
        "decision": "RECORDED",
        "path": relative,
        "schema": SCHEMA,
        "epoch": receipt["epoch"],
        "revision": receipt["epoch"],
        "authority": "self-reported activity",
    }
    if history_warnings:
        result["warnings"] = history_warnings
    return result


def main():
    parser = argument_parser(__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init")
    sub = commands.add_parser("update")
    sub.add_argument("--task", action="append", dest="tasks")
    sub.add_argument("--blocker", action="append", dest="blockers")
    sub.add_argument("--clear-tasks", action="store_true")
    sub.add_argument("--clear-blockers", action="store_true")
    sub.add_argument("--next-action")
    sub.add_argument("--active-task")
    args = parser.parse_args()

    def run():
        config = load_config(args.root, args.config)
        context = verify_live_context(args.root, config, Forge(config))
        if args.command == "init":
            return update(args.root, config, context["login"], init=True)
        if (args.clear_tasks and args.tasks) or (args.clear_blockers and args.blockers):
            raise Blocked("Choose either clearing or replacing each activity field.")
        return update(
            args.root,
            config,
            context["login"],
            tasks=[] if args.clear_tasks else args.tasks,
            blockers=[] if args.clear_blockers else args.blockers,
            next_action=args.next_action,
            active_task=args.active_task,
        )

    return report(run)


if __name__ == "__main__":
    raise SystemExit(main())
