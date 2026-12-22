---
name: linux-ops-safety
description: Operational safety checklist for Linux, zsh/bash shells, POSIX ACLs (setfacl), btrfs/ZFS storage, Ansible check mode, SSH/systemd revert guards, rsync mirrors, and GitHub Pages deploys. Activate when administering Linux hosts, storage, or automation infrastructure alongside plan-change.
license: Apache-2.0
---

# Linux & Ops Safety Checklist

Supplemental recipes for `plan-change` when operating on Linux hosts, shells, ACLs, filesystems, Ansible, or deployment pipelines.

## Access & Rollback Guards

- If a change can cut remote access (SSH, firewall, networking, hostname), arm an automatic revert timer first (`systemd-run --on-active=<window> ...`) and cancel it only after all live checks pass.
- Snapshot storage before risky mutations (`zfs snapshot`, `btrfs subvolume snapshot`) and verify the snapshot exists before proceeding.

## Shell & Filesystem Rules (zsh / bash / btrfs / rsync)

- **Disk space on CoW filesystems:** measure with `df -h` (and `btrfs filesystem usage` on btrfs) before and after. `du` reports logical size and overstates freed space on compressed btrfs volumes.
- **zsh pitfalls:** quote glob arguments (`--include='*.md'`), wrap variables in braces (`${var}` because `$b:r` is a modifier), iterate explicitly with `for x in a b c` or `${=VAR}` (unquoted variables are not word-split), never name a variable `path` (tied to `PATH`), lowercase with `tr 'A-Z' 'a-z'` (avoid bash-only `${v,,}`), use `command ls` when `ls` is aliased, and put multi-line logic in a script file.
- **Testing scripts as the real user:** run under a login shell (`bash -lc`) with the user's locale and real repository (`ssh -t` forwards `LC_*` and `~/.profile` can export variables absent in non-interactive shells).
- **Faking commands in tests:** place fake executables early in `PATH` and verify the fake ran (`export -f` is bash-only and falls through to real commands under `zsh`).
- **rsync verification:** verify copies with `rsync -rln --checksum` (omitting `-l` skips symlinks). When mirroring live Git trees with `rsync`, use checksums (`-c`) excluding `.git/objects`, test dangerous branches in throwaway sandboxes first, and record the last mirrored state per target so unexpected remote edits block instead of being overwritten.

## POSIX ACLs (`setfacl` / `getfacl`)

- `setfacl -R -m u:X:rX` grants execute to any file that already has execute for someone and raises the ACL mask (`660` -> `670`). Apply `rX` only to directories and scripts (`find -type d`, `find -perm /u+x`) and `r` to regular files, restore the mask (`setfacl -m m::rw-`), and compare `stat -c %a` before and after.
- Named user entries (`user:X`) override group entries: if `X` is in a writable group, `u:X:r-x` strips group write access. Grant access by group instead of per-member `u:` entries; to remove stale entries, capture `getfacl -R` first, then run `setfacl -R -n -x u:X` and `find -type d -exec setfacl -n -d -x u:X {} +` (`-n` prevents mask recalculation).

## Ansible Safety

- In `ansible-playbook --check --diff`, treat every `-` line as an alarm: capture manual host drift in the repository before applying.
- Tasks skipped by `--check` (`command`, `shell`) are untested; exercise assertions for real and with forced bad values, confirming the expected failure message.
- `--check` skips handlers and downstream tasks depending on newly created users/resources: count them as untested. Add `become` explicitly to every handler that needs privilege (handlers do not inherit `become` from tasks).
- Before merging a role/playbook change, check whether merging alone changes live behavior; if so, gate it behind a disabled feature flag and enable it only after applying and verifying.

## Credentials, SSH, Git & Deployments

- Before claiming what a credential or key is for, inspect only its structure (names and file type, never printing secret contents) and test the real connection.
- Before claiming data migrated, measure source existence, counts, and empty fields (without printing secret values) and compare with destination.
- When testing permissions, an empty response is an invalid test, not a denial. For Git write access over SSH: `{ sleep 2; printf 0000; } | ssh git@<host> git-receive-pack <repo>`.
- To read or clone a Git repository owned by another OS user, `-c safe.directory=*` does not reach `upload-pack`: pass `GIT_CONFIG_GLOBAL=<temp file with [safe] directory = *>`.
- `git am` strips a leading `[...]` tag from commit subjects; use `git am -k` or `git cherry-pick` when the subject must preserve it.
- Before committing in an unconfigured repo, check `git config user.email` and align with project policy rather than leaking a personal email.
- In GitHub Pages workflows, split `build` (`actions/upload-pages-artifact`) and `deploy` (`needs: build`, `actions/deploy-pages`) into separate jobs so artifact indexing does not race deployment.
- Run long jobs directly as the background task (never with a trailing `&` inside a wrapper), and read the final summary before reporting completion.
