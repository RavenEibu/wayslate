# Working with a team

> Work with other people and their AIs without a central server: one branch per person, one folder per task, and a person who approves every merge.

- **For:** Two or more people who share a project and use different AI tools.
- **You get:** Shared rules, separate work areas and a review step.
- **You need:** Git, Python 3.11 or newer, and someone who reviews.

HTML page: `team-mode.html`

**In plain words**

Everyone can use the AI they like. The team shares one set of rules and one record per task. Each person works in their own space, and a person approves anything that changes for everybody. Your own style and notes stay private.

## Four separated authority surfaces

A team keeps four kinds of text in four places. That way a draft, a fact and a rule never look the same.

| What | Where | How it is used |
| --- | --- | --- |
| **Shared accepted truth** | `system/` + `general/` (or shared `RULES` + `CONTEXT`) | Team rules, and knowledge that everybody accepted. It changes only after a person reviews it, in a PR or MR or through the steward, the person who looks after the rules. |
| **Shared task continuity** | `tasks/<id>/` (`current.md`, `evidence/`, `history/`, `candidates/`) | One folder per task, with everything about it and one named owner. A generated index helps you find a task. It decides nothing. |
| **Bounded shared evidence** | `reference/` | Catalogs, snapshots and backlogs. They never win over the live source or over what is really running. |
| **Owner-private state** | Separate private repo or folder (`modules/private-state/`) | Your agenda, your devices and private receipts. Nobody needs them to read the shared context, and they never count as a technical source. |

```text
TASK FINDING != GENERAL KNOWLEDGE
PRIVATE NOTE != SHARED TECHNICAL AUTHORITY
REFERENCE != CANONICAL TRUTH
GIT / STORAGE ACCESS != RUNTIME AUTHORIZATION
```

## What stops whom

Everyone runs their AI under their own account. So GitHub or GitLab can tell two people apart, and cannot tell a person from their own AI.

| Between | What stops them | How strong it is |
| --- | --- | --- |
| Two teammates | The forge: separate accounts, protected branches and required checks | The server refuses, even when an AI ignores every rule. This does not hold for an administrator, or for anyone who may bypass the rule. |
| You and your AI, with your full login | Written rules, [hooks](client-hooks.md) and the [guard](gates.md#protected-repositories) on your computer | They catch mistakes. The AI can press every button that you can. |
| You and your AI, with a smaller token of your account | The forge refuses what the token lacks | The server refuses, as long as the AI cannot reach your full login. |

The [authority guide](https://github.com/RavenEibu/wayslate/blob/main/core/AUTHORITY.md#what-stops-whom-with-one-account-per-person) says which rights a smaller token needs. The startup check below names the role of your account, and warns when an AI session runs with the account of a maintainer. To have a person read every change to the shared rules, use [a check in the pull request](gates.md#rule-changes-in-a-pull-request).

## Prepare a team checkout

`wayslate start --mode team` records the intended workflow in the standard deployment file. Hook installation and remote branch protections are separate steps. Use a primary Git checkout with the team module committed, Python 3.11+, POSIX shell hooks and a filesystem that supports hard links.

1. Copy [the configuration example](https://github.com/RavenEibu/wayslate/blob/main/modules/team/config.example.toml) into `.git/wayslate-team.toml`. Set the repository, exact fetch and push URLs, integration branch, reviewers and policy paths. Keep the credential in the configured environment variable.
1. Check whether your contributor branch already exists on the remote. Use the branch matching your authenticated login. For a new contributor, start from the current integration tip.
1. From the root, check identity and preview the hooks. The guard contacts the provider. If it reports another account or an unexpected remote, resolve that mismatch first.

```text
python3 modules/team/tools/cooperative_branch_guard.py --action startup
python3 modules/team/tools/install_cooperative_hooks.py --dry-run
```

Review any existing hooks or custom hooks path with the maintainer. After approval, run `python3 modules/team/tools/install_cooperative_hooks.py --install`. The hooks use a snapshot of committed tools. Run `wayslate doctor .` and check the provider rules separately.

## Cooperative workflow

The tools in `modules/team/` use the accounts that your Git provider or connector already knows. There is no central server.

- Each contributor works on their persistent `user/<login>` branch, enforced by `cooperative_branch_guard.py`. Their agents act inside that contributor’s branch and task scope.
- `single_checkout.py` checks for one registered primary checkout. Coordinate concurrent edits separately.
- `modules/team/tools/pre_push_check.py` verifies the proposed push and reports task and receipt advisories. Use `team_receipt.py` separately for optional activity records.
- In a team workspace, `wayslate rules add "RULE" --workspace DIR` writes a proposal under `learning/proposals/`. The shared `RULES.md` changes only after review.
- Reusable task findings land in `tasks/<id>/candidates/` (or `learning/inbox/`) and promote to shared guidance only after human review.
- Designated maintainers integrate changes through draft PRs or MRs after verifying exact head and base SHAs. Agents never merge protected branches.

## Hand off a draft for review

After publishing your contributor branch, run `python3 modules/team/tools/cooperative_mr.py preview --title "Handle duplicate invoices" --description "Replay matching requests."` Inspect the source and target revisions. Submit with the same title and description using `submit --head HEAD_SHA --base BASE_SHA` and the actual preview values. If either branch moved, preview again. If submission times out, look for an existing draft before retrying.

The designated reviewer checks the diff and CI, then posts the generated approval text as a top-level comment. For request 42 and comment 81, run `python3 modules/team/tools/cooperative_mr.py review 42 --comment 81`. Verify the current head and base immediately before human integration. See the [team setup and review procedure](https://github.com/RavenEibu/wayslate/blob/main/modules/team/README.md).

## Verify real cross-user isolation

**Test the isolation with a second account**

A protected branch or green CI alone does not prove cross-user isolation. Before several people write in the same place, sign in with a second account that is not the owner and try what it should not be able to do. Keep the credentials of your running systems apart from the access to these files.

## Steward review, diagnostics, and handoffs

- `wayslate doctor .` finds `.git/wayslate-team.toml` by itself. It checks that the hooks are installed, that your branch has the right prefix and that no extra Git worktree was left behind.
- `wayslate review` goes through the lessons that people nominated and records each decision of the steward.
- `wayslate handoff-check` verifies the four parts of a handoff (`F-036`) before blocked work moves to another computer or person.

Try the runnable multi-task example under `examples/team/` (`tasks/invoice-idempotency/` and `tasks/webhook-backoff/`):

```text
wayslate route --root examples/team --query "invoice-idempotency"
wayslate doctor examples/team
```
