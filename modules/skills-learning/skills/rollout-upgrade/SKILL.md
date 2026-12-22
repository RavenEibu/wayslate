---
name: rollout-upgrade
description: Roll out a new Wayslate release across registered consumer repositories using an adoption registry. Enforces allowlist plus scope/pattern exclusions, collects intermediate CHANGELOG upgrade notes, updates only framework-owned surfaces without overwriting consumer memory or decisions, respects each repo's AI_BOOTSTRAP.md and merge policy, and produces a status report. Use whenever the user asks in natural language to update, propagate, or sync consumer repositories to a new Wayslate version (for example, "new Wayslate version is out, update my repos", "roll out Wayslate 0.15 to adopters", or "sync context repos to the latest framework").
---

# Rollout Upgrade

Propagate a Wayslate release to registered consumer repositories without touching unregistered, archived, or excluded repositories, and without overwriting consumer-owned context.

Core invariants:
- `RELEASE_TRIGGERED != SCHEDULED` (run only when a new Wayslate release exists, never on a calendar).
- `ALLOWLIST_ACTIVE_ONLY` (only repositories listed in the adoption registry with `status: "active"` and `excluded: false` are eligible; unregistered repositories are never opened).
- `FRAMEWORK_SURFACE_ONLY` (never overwrite `context.md`, `decisions.md`, memory, seat profiles, topics, or stricter local rules).
- `CONFLICTS_REPORTED_NEVER_GUESSED` (preserve local edits in managed files and fail closed with `PENDING_CONFLICT` without committing or opening a PR).

## Steps (CLI or manual)

1. **Locate the adoption registry and target release**:
   - Read the user's adoption registry JSON (validated against `contracts/adoption-registry.schema.json`) and Wayslate's `pyproject.toml` + `CHANGELOG.md`.
   - Confirm the target version and commit SHA.
2. **Preview with a dry-run first**:
   - With CLI/Python:
     ```sh
     wayslate rollout --registry /path/to/wayslate-adoptions.json \
       --projects /path/to/projects.toml --dry-run
     ```
     (Or directly with zero install: `python3 tools/rollout_upgrade.py --registry ... --dry-run`.)
   - Manually (no script): inspect each entry in `adoptions[]`. Skip any entry where `status != "active"`, `excluded == true`, `scope` is in `policy.exclude_scopes`, or `repository_id`/`repository` matches `policy.exclude_patterns`.
3. **Inspect each eligible repository**:
   - Resolve its local checkout (`local_path`, `projects.toml`, or workspace root). If no local clone exists, clone it into a temporary directory, work there, and delete the temp directory when done. If cloning fails, record `PENDING_NO_CLONE` and continue.
   - Verify `git status --porcelain` is clean. If dirty, record `SKIPPED_DIRTY` and do not modify it.
   - Read the consumer's `AI_BOOTSTRAP.md` and check its installed version from `framework/upstream.lock.json` (with read fallback to `upstream.lock.json`, offline `upstream.lock`, or `CONTEXT.toml` `[framework]`). Conflicting duplicate lockfiles fail closed (`PENDING_LOCK_CONFLICT`). If the default branch is already at the target version and commit, record `UP_TO_DATE`.
4. **Collect multi-version upgrade notes**:
   - If jumping multiple versions (for example `0.12.0` -> `0.14.0`), read every intermediate version in Wayslate's `CHANGELOG.md` in ascending order and include all upgrade notes in the PR body and report.
5. **Apply framework-only updates on a new branch**:
   - Create branch `wayslate/upgrade-<target-version>` from the repo's default branch (dry-run inspects the default branch cleanly and restores the original branch).
   - Update only framework-owned surfaces:
     - `framework/upstream.lock.json` (or existing legacy `upstream.lock.json` / `upstream.lock` with version, ref, commit, license, `updated_on`, verified hashes).
     - Version/ref/commit/license keys inside `[framework]` in `CONTEXT.toml`.
     - Unmodified kit-managed files whose SHA-256 matches the lockfile. If a non-editable managed file has local edits or a missing kit source, fail closed (`PENDING_CONFLICT`), leave local files and lock untouched, and do not commit or open a PR.
   - Never rewrite consumer-owned prose (`AI_BOOTSTRAP.md`, `README.md`, `context.md`, `decisions.md`, `seat/`, `topics/`) automatically; flag stale version mentions in `AI_BOOTSTRAP.md`/`README.md` for human review.
   - Run `wayslate check <repo>` (and any repo-local check) before committing.
6. **Respect per-repo merge policy**:
   - Push the branch and open a pull request with no AI attribution footers.
   - With `--no-push`, commit locally (`COMMITTED_LOCAL`) without pushing; `COMMITTED_LOCAL` never advances `adopted_version`, and `--no-push` cannot be combined with temporary clones and `--update-registry`.
   - Only merge automatically when the registry entry explicitly sets `merge_policy: "auto_merge"`, the repo's `AI_BOOTSTRAP.md` allows assistant merge, and there are zero conflicts or check failures.
   - For all other repositories (`merge_policy: "pr_only"`), leave the PR open for human review.
7. **Update the adoption registry and report**:
   - Update the registry (`--update-registry`, or edit the JSON and commit it on its own branch/PR in the control repository). Advance `adopted_version` only for `MERGED` or `UP_TO_DATE`.
   - Report a table with: **Repo | Previous version | New version | Status / PR (open or merged) | Pending / Conflicts**. The CLI exits non-zero whenever any repository fails closed (`PENDING_*`).

## Do not

- Touch any repository not explicitly listed in the adoption registry with `status: "active"` and `excluded: false`.
- Touch work/corporate or archived repositories.
- Force-push, overwrite dirty working trees, or auto-merge a PR that has conflicts or `merge_policy: "pr_only"`.
- Add AI attribution trailers or footers to commits or pull requests.
