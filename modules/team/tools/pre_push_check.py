#!/usr/bin/env python3
"""Guard pushes and report task and receipt advisories for the pushed commit."""

import sys

from cooperative_branch_guard import authorize_push, verify_live_context
from forge import Forge
from team_common import Blocked, argument_parser, git, load_config, report
from team_receipt import receipt_path, verify_receipt


def collect_coordination_advisories(root, config, login, head):
    tracking = f"refs/remotes/{config.remote}/{config.target_branch}"
    try:
        delta = git(root, "diff", "--no-ext-diff", "--no-renames", "--name-only", "-z", f"{tracking}...{head}", "--")
    except Blocked:
        return ["Task advisories require a locally available target-tracking ref and merge base."]
    changed = set(delta.split("\0"))
    prefix = config.task_root + "/"
    tasks = {path[len(prefix):].split("/", 1)[0] for path in changed
             if path.startswith(prefix) and "/" in path[len(prefix):]}
    messages = [
        f"Check task status for {task} before handing off."
        for task in sorted(tasks)
        if f"{prefix}{task}/{config.task_status_file}" not in changed
    ]
    path = receipt_path(config, login)
    try:
        entries = git(root, "--literal-pathspecs", "ls-tree", "-z", head, "--", path)
        if entries:
            if not entries.startswith(("100644 blob ", "100755 blob ")):
                raise Blocked("Receipt is not stored as a regular file.")
            raw = git(root, "show", f"{head}:{path}")
            record = verify_receipt(raw, config, login, containing_commit=head)
            recorded_tasks = set(record.get("tasks", ()))
            if record.get("active_task"):
                recorded_tasks.add(record["active_task"])
            missing = sorted(tasks - recorded_tasks)
            if missing:
                messages.append(f"Activity receipt omits changed tasks: {', '.join(missing)}.")
        elif tasks:
            messages.append("An optional activity receipt can record the changed tasks.")
    except (OSError, ValueError):
        messages.append("Check the activity receipt in the proposed commit.")
    return messages


def main():
    parser = argument_parser(__doc__)
    parser.add_argument("remote")
    parser.add_argument("url")
    args = parser.parse_args()

    def run():
        config = load_config(args.root, args.config)
        context = verify_live_context(args.root, config, Forge(config))
        lines = sys.stdin.read()
        if not lines.strip():  # Git sends no refs when the remote has everything already, so nothing leaves
            return {**context, "advisories": ["Nothing to push."]}
        head = authorize_push(args.root, config, context, args.remote, args.url, lines)
        context["advisories"] = collect_coordination_advisories(args.root, config, context["login"], head)
        return context

    return report(run)


if __name__ == "__main__":
    raise SystemExit(main())
