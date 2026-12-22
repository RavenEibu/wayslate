# Working with a team

> Multi-user, multi-task coordination without central servers: separated authority surfaces, one persistent branch per person, self-contained task capsules, and human-approved merges.

HTML page: `team-mode.html`

**In plain words**

Everyone can use the AI they like. The team shares one set of rules and one record per task. Each person works in their own space, and a person approves anything that changes for everybody. Your own style and notes stay private.

## Four separated authority surfaces

| Surface | Layout | Rule |
| --- | --- | --- |
| **Shared accepted truth** | `system/` + `general/` (or shared `RULES` + `CONTEXT`) | Team rules and accepted reusable knowledge; updated only via human review (PR/MR or steward gate). |
| **Shared task continuity** | `tasks/<id>/` (`current.md`, `evidence/`, `history/`, `candidates/`) | Self-contained per-task capsule with one named owner. Generated indexes are navigation only, never authority. |
| **Bounded shared evidence** | `reference/` | Catalogs, snapshots, and backlogs. Never overrides live source or deployed runtime. |
| **Owner-private state** | Separate private repo or folder (`modules/private-state/`) | Personal agenda, device setup, and private receipts. Never required to read shared context and never a competing technical authority. |

```text
TASK FINDING != GENERAL KNOWLEDGE
PRIVATE NOTE != SHARED TECHNICAL AUTHORITY
REFERENCE != CANONICAL TRUTH
GIT / STORAGE ACCESS != RUNTIME AUTHORIZATION
```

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

`modules/team/` coordinates shared work using native Git or connector identities (no central seat server required):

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

**SECURITY REALITY CHECK**

A protected branch or green CI alone does not prove cross-user isolation. Verify provider ACLs and branch permissions using a second non-owner identity before enabling shared multi-user writes, and keep runtime/production credentials independent of context storage permissions.

## Steward review, diagnostics, and handoffs

`wayslate doctor .` automatically detects `.git/wayslate-team.toml` and verifies installed cooperative hooks, contributor branch prefix, and stray extra Git worktrees. `wayslate review` triages nominated learning candidates with recorded steward decisions, and `wayslate handoff-check` verifies four-part blocker handoff manifests (`F-036`) before delegating work to another machine or contributor.

Try the runnable multi-task example under `examples/team/` (`tasks/invoice-idempotency/` and `tasks/webhook-backoff/`):

```text
wayslate route --root examples/team --query "invoice-idempotency"
wayslate doctor examples/team
```
