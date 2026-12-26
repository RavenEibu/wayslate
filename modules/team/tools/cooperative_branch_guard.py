#!/usr/bin/env python3
"""Check single-checkout, provider identity and contributor branch ownership."""

import sys

from forge import Forge, commit_id
from single_checkout import require_single_checkout
from team_common import Blocked, argument_parser, git, in_agent_session, load_config, report

MAINTAINER_AI = ("This AI session runs with a maintainer account, so the rules that stop a developer do not stop it. Give it "
                 "a fine-grained token of the same account {}. core/AUTHORITY.md in Wayslate explains how.")
# On GitHub, the right to push is also the right to merge, so a token alone does not stop a merge there.
SMALLER_TOKEN = {
    True: "without Administration, Workflows and Deployments. It can still merge, so the default branch also needs a ruleset "
          "with no bypass and a check that waits for you",
    False: "without the rights to merge, to approve and to run jobs"}


def verify_live_context(root, config, forge):
    require_single_checkout(root)
    fetch = git(root, "remote", "get-url", "--all", config.remote).splitlines()
    push = git(root, "remote", "get-url", "--push", "--all", config.remote).splitlines()
    if fetch != [config.fetch_url] or push != [config.push_url]:
        raise Blocked("Effective Git fetch or push URL does not match the configured remote.")
    account = forge.contributor()
    own_branch = config.own_branch(account["login"])
    if git(root, "symbolic-ref", "HEAD").strip() != "refs/heads/" + own_branch:
        raise Blocked(f"Check out the authenticated user's branch {own_branch}.")
    warned = account["role"] == "maintainer" and in_agent_session()
    warnings = {"warnings": [MAINTAINER_AI.format(SMALLER_TOKEN[bool(forge.github)])]} if warned else {}
    return {"decision": "ALLOW", "branch": own_branch, **account, **warnings}


def authorize_push(root, config, context, name, url, lines):
    if name != config.remote or url != config.push_url:
        raise Blocked("Push must use the configured remote and its verified push URL.")
    rows = lines.splitlines()
    if len(rows) != 1 or len(rows[0].split()) != 4:
        raise Blocked("Push must update exactly one ref using Git's pre-push input.")
    local_ref, new, remote_ref, old = rows[0].split()
    own_ref = "refs/heads/" + context["branch"]
    if local_ref != own_ref or remote_ref != own_ref:
        raise Blocked("Push must update the authenticated user's branch.")
    if not commit_id(new) or len(old) != len(new) or not (commit_id(old) or set(old) == {"0"}):
        raise Blocked("Push contains an invalid commit or attempts to delete a branch.")
    if git(root, "rev-parse", "--verify", own_ref).strip() != new:
        raise Blocked("The local branch moved. Recheck before pushing.")
    if old.strip("0"):
        try:
            git(root, "merge-base", "--is-ancestor", old, new)
        except Blocked as exc:
            raise Blocked("Push must advance the remote branch by fast-forward. Verify the old tip locally.") from exc
    return new


def main():
    parser = argument_parser(__doc__)
    parser.add_argument("--action", choices=("startup", "commit", "push"), required=True)
    parser.add_argument("--remote-name")
    parser.add_argument("--remote-url")
    args = parser.parse_args()

    def run():
        config = load_config(args.root, args.config)
        context = verify_live_context(args.root, config, Forge(config))
        if args.action == "push":
            lines = sys.stdin.read()
            if lines.strip():  # Git sends no refs when the remote has everything already, so nothing leaves
                authorize_push(args.root, config, context, args.remote_name, args.remote_url, lines)
        return context

    return report(run)


if __name__ == "__main__":
    raise SystemExit(main())
