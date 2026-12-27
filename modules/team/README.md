# Cooperative team workflow

Each human works from one primary checkout on one persistent `user/<provider-login>` branch. Their agents share that branch and act within that human's task scope. Use the configured integration branch as the common target for draft pull requests on GitHub or draft merge requests on GitLab. Create an additional branch only for a separately approved delivery with a named owner and retirement condition.

The task owner owns the objective, next authorized action, acceptance criteria, decisions, and evidence. Keep that state current in the task records. Place reusable findings in the configured learning candidate area so teammates can inspect them. Promote a candidate to accepted guidance through the governance write gate and human review. Publish per-user activity receipts when they help teammates coordinate.

## Install in a repository

1. You need a source checkout of Wayslate, because the packages do not carry `tools/` or `config.example.toml`. From it, copy this module into the repository and commit its tools. Use Python 3.11 or newer and Git with support for `git worktree list --porcelain -z`. The installer uses POSIX shell hooks and requires a filesystem that supports hard links.
2. From the primary checkout root, copy `modules/team/config.example.toml` to `.git/wayslate-team.toml`. Set the provider API root, full repository path, remote name, exact fetch and push URLs, integration branch, contributor prefix, reviewer logins, and local policy paths. Use the clone URLs returned by the provider. Keep the local policy and its approval files under trusted human control.
3. Make a human provider credential available in the configured environment variable through your credential manager. Use a credential for the intended repository with permission to read the account, repository, branches, review records, and GitLab membership. Draft creation also needs permission to create a request. Keep credentials out of Git and receipts.
4. Check out your existing contributor branch. For a newly enrolled contributor, branch from the current integration tip after checking whether your contributor branch already exists on the remote. The API login must match the branch suffix.
5. Preview and install the hooks from the checkout root.

```sh
python3 modules/team/tools/cooperative_branch_guard.py --action startup
python3 modules/team/tools/install_cooperative_hooks.py --dry-run
python3 modules/team/tools/install_cooperative_hooks.py --install
```

Pass `--root` and `--config` before the subcommand when using a different checkout root or trusted config location. The hooks use a snapshot of the committed tools and read the clone's live local configuration. An installation with the same snapshot is repeatable. Review and reconcile existing hooks or a configured `core.hooksPath` before installing. To upgrade the installed snapshot, inspect and remove the three previous Wayslate wrappers, then install from the newly committed version.

Startup, commit, and push checks require one registered primary checkout, live provider identity and repository access, and the authenticated contributor's branch. Their result names the `role` of the account, `developer` or `maintainer`, and the provider's own name for it in `provider_role`. When an AI session runs with a maintainer account, it adds a warning: that session can do everything you can. [What stops whom](../../core/AUTHORITY.md#what-stops-whom-with-one-account-per-person) explains the options. The role is the one of the account. A smaller token has fewer rights, and the provider does not say so there. A push can publish that branch for the first time or advance it by fast-forward. The post-checkout hook reports a failed check after Git changes the checkout. Task and receipt advisories inspect the proposed commit against the locally available target-tracking ref.

Enforce per-user pushes and reviewer-only integration through provider rules. Local hooks are advisory at the server boundary, and API identity and Git transport identity can differ. Verify the actual rules and credentials with two contributors before relying on per-user isolation. If shared-branch permissions are too broad, record the limitation or use individually permissioned forks and a separately verified proposal workflow. Keep runtime authorization independent of Git access.

## Draft and review

Publish the contributor branch and preview the draft. Pass the returned commit IDs to submit. A moved ref requires a new preview.

```sh
python3 modules/team/tools/cooperative_mr.py preview --title "Improve the parser" --description "Handle empty input."
python3 modules/team/tools/cooperative_mr.py submit --title "Improve the parser" --description "Handle empty input." --head "$head_sha" --base "$base_sha"
```

The helper creates a same-repository draft. If creation returns an ambiguous result, inspect the provider before retrying. The designated human reviewer inspects the exact head and current target tip, checks the proposed changes and required CI, and posts the generated approval text as a top-level comment on the request.

```sh
python3 modules/team/tools/cooperative_mr.py review 42
python3 modules/team/tools/cooperative_mr.py review 42 --comment 81
```

The second command verifies the provider-recorded comment author, request, head, and target base. A changed head or base requires a fresh review. The designated reviewer checks the gate immediately before integrating through the provider. Use provider rules or a merge queue to enforce the reviewed state through integration. The helper reports evidence observed during its check and exposes only preview, draft creation, and review operations.

Provider API references for [GitHub pull requests](https://docs.github.com/en/rest/pulls/pulls), [GitHub comments](https://docs.github.com/en/rest/issues/comments), [GitLab merge requests](https://docs.gitlab.com/api/merge_requests/), and [GitLab notes](https://docs.gitlab.com/api/notes/).

## Write intent and goals

Pass a JSON intent to `write_authorization_check.py` before a durable file operation. Write intents identify a purpose and list explicit operations.

```json
{
  "schema": 1,
  "mode": "apply",
  "purpose": "Record empty-input behavior",
  "operations": [{"action": "update", "target": "docs/parser.md"}]
}
```

Run the checker to obtain the intent digest. The authorizing human reviews those exact bytes and supplies a trusted approval file containing `intent_sha256`, `reviewer`, and `kind`. Use `write` for ordinary writes and `governance` with a configured reviewer for governance paths. Pass the approval with `--approval`. Perform the batch only on `ALLOW`. A forbidden or unapproved operation denies the batch. Protected paths take precedence over all approvals.

Each operation in the report carries a class: `write`, `governance`, or `own-task`. List your own task folders in `own_task_paths` (inside `writable_paths`, outside protected and governance paths) and creating or updating files there needs no per-intent approval; deleting, drafts and every other path still do, and a batch that mixes classes is denied unless every operation is allowed.

The checker evaluates the supplied intent and approval and reports reasons. It trusts the caller to establish the approval file's provenance and apply only the evaluated operations. The write checker is a preflight for the caller. The Git hooks enforce the checkout and branch workflow.

Use `goal_check.py` for bounded local evidence checks. It accepts `exists`, `contains`, or `sha256` on a repository-relative file. Checks read the selected file directly. Goal state in Git metadata holds the condition, predicate, attempt count, and result.

```sh
python3 modules/team/tools/goal_check.py set --condition "Parser evidence exists" --max-attempts 3 exists docs/parser.md
python3 modules/team/tools/goal_check.py check
python3 modules/team/tools/goal_check.py status
python3 modules/team/tools/goal_check.py clear
```

`check` exits 0 when met, 1 when unmet, or 2 on a blocked check. Run trusted project test suites separately.

## Receipts and blockers

Use `team_receipt.py init` to start a receipt. Use `team_receipt.py update --task sample-task --next-action "Review the parser evidence"` to create or refresh one. The tool derives the destination from the authenticated contributor and writes an atomic, checksummed JSON record. A receipt records claimed activity at a revision. Task ownership, acceptance, and any execution evidence remain with the task owner.

When a guard blocks work, record the affected operation, the exact failed prerequisite, what you verified, and the smallest authorized next action. The responsible human or administrator can resolve access, configuration, checkout state, or an exhausted goal budget. Preserve linked checkout data before manually reconciling unexpected worktrees. For an abandoned local state lock, confirm the writer has stopped before removing that lock. Recheck the guard before resuming. Teammates observing a branch may fetch only declared remote-tracking refs and inspect them without switching the checkout.

## Skill

- [`skills/cooperative-sync/SKILL.md`](skills/cooperative-sync/SKILL.md) guides agents through read-only peer drift checks, single-checkout hygiene, receipt inspection, and exact-head PR/MR verification using the wrappers in `modules/team/tools/`. `wayslate init-home` seeds it into `$WAYSLATE_HOME/skills/` automatically.

## Tests

Run the synthetic tests from the repository root.

```sh
python3 -m unittest discover -s modules/team/tests -v
```
