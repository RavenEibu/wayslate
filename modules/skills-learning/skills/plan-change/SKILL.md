---
name: plan-change
description: Plan, refine and review a change before executing it, to double-check how it will be applied. Use before modifying files beyond a trivial edit, and always before changing permissions or owners, bulk deleting or moving, touching system configuration, credentials, shared directories, services, storage/filesystems or other machines.
---

# Plan before changing

Serious mistakes do not come from complex commands but from unverified assumptions: a `cd` that failed and the next command ran somewhere else, a `-R` on `.`, a chain that kept going after a failed step. This skill forces you to say it before doing it and to look twice.

## 1. Classify the change

| Level | Examples | Requires |
|---|---|---|
| **Trivial** | Editing a project file under git; creating a new file in an already verified path | One line of intent, then go |
| **Medium** | Several files; scripts; installing or linking; moving between folders | Written plan + dry run + verification afterwards |
| **High** | Recursive `chmod`/`chown`/`chgrp` or `rm`/`mv`; credentials; system config, ssh, services, storage/filesystems (e.g. ZFS, NFS, btrfs); folders shared with other users; other machines; anything without a way back | Plan + **independent review** + the user's explicit OK before executing |

When in doubt, go one level up.

## 2. Plan (written, before executing)

1. **Goal** in one sentence, and what will NOT be touched.
2. **Verified facts** with command and output, not memory: `pwd`, `ls -ld`, `stat`, `realpath`, `id`, `df`, `git status`. Each target path exists and is the expected one; owner and permissions allow the operation. Before **creating** something (branch, folder, task capsule), confirm it does not already exist remotely: `git fetch` and `git branch -r --list '*<id>*'`, not just the local checkout and `main`.
3. **Exact steps**, in order, with the literal command and its **blast radius**: which files it really touches (`find`/`ls` with the same pattern read-only, or `--dry-run`).
4. **What happens if step N fails**: does step N+1 keep operating on something other than intended? If so, do not chain them.
5. **Way back**: backup, filesystem snapshot (e.g. `zfs snapshot`), `git` or inverse command, and where it lives. If the change can cut access (SSH, firewall, hostname), arm an automatic revert first (`systemd-run --on-active=…`) and cancel it only after **all** checks pass.
6. **Verification**: the observable condition that proves it worked.

## 3. Execution rules

- **Absolute** paths. Never `cd X; destructive-command`: use `cd X || exit 1`, or better `command /absolute/path`.
- Destructive chains only with `&&`. Do not trust `set -e` (it behaves differently in `zsh -c`, `eval` and subshells): check each step.
- Forbidden: `-R`, `-r`, `find ... -exec`, `rm`, `chmod`, `chown`, `mv` on `.`, `~`, `/`, `*` or a variable that could be empty. Expand the target list first and look at it.
- Dry run first (`--dry-run`, `-n`, `echo`, `ls` of the same glob). In bulk: try one item first.
- Back up before overwriting or replacing; move to a backup trash instead of deleting.
- When freeing disk space, measure with `df -h` (and `btrfs filesystem usage` on btrfs) before and after; `du` shows logical size and on btrfs with `compress=` it overstates what is freed. Do not promise `du` numbers for compressible text.
- In zsh: write `${var}` with braces (`$b:r` is a modifier), iterate with `for x in a b c` or `${=VAR}` (unquoted variables are not split), never name a variable `path` (it is tied to `PATH`), and verify copies with `rsync -rln --checksum` (without `-l` it skips symlinks).
- To clone or read with git a repository owned by another OS user, `-c safe.directory=*` does not reach the clone's `upload-pack`: use `GIT_CONFIG_GLOBAL=<file with [safe] directory = *>`.
- Before claiming what a credential or key is for, look only at its structure (names and type, without printing the content) and test the real connection: an API config folder is not an SSH key.
- Before claiming something was migrated, measure the source (existence, lengths and empty fields, without printing values) and compare it with the destination: what the source never had does not migrate.
- `setfacl -R -m u:X:rX` grants execute to whatever already has it for someone and raises the mask (660 becomes 670). Give `rX` only to directories and scripts (`find -type d`, `find -perm /u+x`) and `r` to the rest, restore the mask with `setfacl -m m::rw-` and compare `stat -c %a` before and after.
- In ACLs a named entry (`user:X`) beats group entries: if X is in the group, `u:X:r-x` removes the write access the group gives. Grant access by group and do not add `u:` entries for its members; to remove them, `setfacl -R -n -x u:X` and `find -type d -exec setfacl -n -d -x u:X {} +` (`-n` does not recompute the mask), with `getfacl -R` first.
- In Ansible `--check --diff`, every `-` line is an alarm: what the host has by hand gets canonized in the repo before applying.
- What `--check` skips (`command`, `shell` tasks) is untested: run the assertions for real and with forced values, requiring the expected error message.
- `--check` does not run handlers either, and in a role that creates a user it skips almost everything that depends on it: count that as untested. Put `become` on every handler that needs it (it is not inherited from tasks).
- Before merging, ask whether the merge alone already changes the behavior of roles or playbooks; if it does, put it behind a disabled variable and enable it after applying and verifying.
- A script the user will run is tested the way they will run it: login shell (`bash -lc`), their locale and the real repo. `ssh -t` forwards `LC_*` and `~/.profile` may export variables that non-interactive tests do not see.
- To fake commands, put fake executables in your own `PATH`, run with `bash file` and check the fakes answered: `export -f` is a bash feature and under zsh the real command ends up running.
- When testing permissions, an empty answer is an invalid test, not a denial. For git write access over SSH: `{ sleep 2; printf 0000; } | ssh git@<host> git-receive-pack <repo>`.
- Before committing in a repo, check it has a git identity; if not, copy it from the last commit of origin (`git config --local user.email "$(git log -1 --format=%ae origin/main)"`), never a personal email.
- In GitHub Pages workflows, split `build` (`actions/upload-pages-artifact`) and `deploy` (`needs: build`, `actions/deploy-pages`) into separate jobs so artifact indexing does not race deployment.
- Before pushing or opening a PR/MR on a shared repo, scan the full outgoing diff and commit messages (`git diff base...HEAD`, `git log base..HEAD`) against any declared do-not-mention or boundary list.
- `git am` strips a leading `[...]` tag from commit subjects; use `git am -k` or cherry-pick when the subject must preserve it.
- For tools that copy, sync, or delete files: test dangerous branches in throwaway sandbox repos first, then dry-run on the real target before executing; for live Git trees synced with `rsync`, include checksum checks (`-c`) excluding `.git/objects` and record the last mirrored state per target so unexpected remote edits block instead of being overwritten.
- In zsh agent shells: quote glob arguments (`--include='*.md'`), lowercase with `tr 'A-Z' 'a-z'` (avoid bash-only `${v,,}`), use `command ls` when `ls` is aliased, and put multi-line logic in a script file.
- Run a long job directly as the background task (never with a trailing `&` inside a wrapper), and read the log's final summary before reporting completion.
- Gated operations: before asking the human for confirmations, list every guarded step the task will need and bundle them into one clear request (stating up front how many confirmations to expect) instead of surprising the human one step at a time.
- Respect explicit scope verbs: "apply" means working-tree edits unless commit, branch, or push was explicitly authorized; ticket/issue trackers stay read-only unless policy states otherwise (hand over a draft in chat); commit attribution and history style follow project rules rather than harness defaults.
- One step at a time at high level: execute, verify, only then the next.
- If something does not match the plan, **stop and report**; do not improvise a fix on top.

## 4. Second look (mandatory at high level, recommended at medium)

Reread the plan as an adversary before executing: "in which directory does each step really run?", "what if this variable is empty?", "does this reach files I did not name?", "can I undo it?". Then, at high level, ask for an independent review: another agent in read-only mode (via your environment's delegation or orchestration tool) or the `review-change` skill, with the plan and the verified facts. Ask the reviewer to test adversarial inputs (synthetic secrets, `../` paths, duplicates, legacy callers), not just the happy path; after fixing, re-verify only the fixes. Fix the plan with its findings and present the plan to the user for approval.

## 5. Afterwards

Run the plan's verification, compare with what was expected and report to the user: what was done, what was verified, what turned out different. After merging a site or deploy change, verify both the post-merge deploy workflow run and a live HTTP check against the published URL before reporting it live. If there was a mistake, say so with its cause and what was repaired; record the lesson with the `learn` skill. When closing work that left scratch, worktrees, or edits outside canonical clones, run `workspace-hygiene`.
