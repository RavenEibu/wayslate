---
name: plan-change
description: Plan, dry-run, and review a non-trivial change before executing it. Use before modifying multiple files, configs, permissions, owners, credentials, shared folders, services, storage/filesystems, or remote systems.
---

# Plan before changing

Serious mistakes come from unverified assumptions: a directory change that failed, a recursive operation on the wrong path, or a command chain that kept running after an error. State the plan, verify the facts, and check the blast radius before mutating anything.

**No tools in this chat?** Say so in one line, work from what the user pasted, and give the exact command for anything that must be run or looked up. Report a result only after you saw its output.

## 1. Classify the change

| Level | Examples | Requires |
|---|---|---|
| **Trivial** | Editing one tracked project file; creating a file in a verified path | One line of intent, then go |
| **Medium** | Multi-file edits; scripts; installs or symlinks; moving files between folders | Written plan + dry run + verification |
| **High** | Recursive delete/move/permission changes; credentials; system config, services, storage/filesystems; shared folders; other machines; irreversible operations | Plan + **independent review** + explicit human OK before executing |

When in doubt, step one level up. (For OS and infrastructure operational checklists, activate optional catalog packs such as `wayslate/linux-ops-safety`.)

## 2. Written plan (before executing)

1. **Goal & non-goals:** one sentence on what changes and what stays untouched.
2. **Verified facts:** real read-only checks (current working directory, resolved paths, permissions, repository/remote state) — never memory. Before creating a branch, folder, or task capsule, confirm it does not already exist remotely.
3. **Exact steps & blast radius:** ordered commands and the exact files/targets each step touches (previewed read-only or with `--dry-run`).
4. **Failure behavior:** what happens if step N fails; never chain step N+1 if a failed step N would operate on the wrong target.
5. **Rollback:** exact backup, snapshot, Git ref, or inverse command, and where it lives.
6. **Verification:** the observable condition proving success after execution.

## 3. Execution rules

- Use explicit, verified paths. Never run `cd X; <destructive-command>` — guard every step (`&&` / explicit error checks) and never rely blindly on shell error flags across subshells.
- Never run recursive delete/move/permission commands against `.`, `~`, `/`, bare globs, or potentially empty variables; expand and inspect the exact target list first.
- Dry-run first (`--dry-run`, preview mode, or a throwaway sandbox copy). In bulk work, prove on one item before scaling.
- Back up before overwriting or replacing; prefer reversible moves over immediate deletion.
- Respect explicit scope verbs: "apply" means local edits unless commit, branch, or push was explicitly authorized; keep issue trackers read-only unless policy permits writes.
- Bundle all gated confirmations up front into one clear request stating how many approvals are needed, rather than surprising the human step by step.
- Scan outgoing diffs and commit messages against declared privacy/boundary lists (`privacy-gate`) before pushing or sharing.
- At high level, execute one step at a time: run, verify, then proceed. If reality diverges from the plan, **stop and report**.

## 4. Second look (mandatory at high level, recommended at medium)

Re-read the plan adversarially: where does each step actually run, what if a variable is empty, could it touch unnamed files, and can it be undone? At high level, request an independent read-only review (another session/agent or `review-change`) testing edge cases, fix findings, and obtain the user's explicit OK before running.

## 5. Verify and close

Run the verification step, compare actual vs. expected state, and report in the user's language. For published deploys, verify both the deploy job and a live check. Record mistakes or reusable findings with `learn`, and clean up scratch/worktrees with `workspace-hygiene`.
