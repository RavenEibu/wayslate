# Rolling Out Wayslate Releases (`wayslate rollout`)

When a new version of Wayslate is released, `wayslate rollout` propagates framework updates to registered consumer repositories without overwriting consumer-owned context, memory, or decisions.

The rollout mechanism is **tool- and AI-agnostic**:
- Run it via the CLI (`wayslate rollout`), directly with stdlib Python (`python3 tools/rollout_upgrade.py`), or inside the portable zipapp (`python3 wayslate.pyz rollout`).
- Or follow the same protocol manually (or with any AI chat using the [`rollout-upgrade`](../modules/skills-learning/skills/rollout-upgrade/SKILL.md) skill) without running any script.

## 1. Trigger and Safety Model

- **Passive update detection (default for every user):** When opening a consumer workspace, `wayslate check` (or `wayslate rollout --check-update [REPO] [--online]`, and any AI following `core/PROACTIVE_LOOP.md`) compares `framework/upstream.lock.json` (with read fallback to `upstream.lock.json`, offline `upstream.lock`, or `CONTEXT.toml` `[framework]`) against the latest Wayslate version. If a newer release exists, it prints a one-line notice in plain language. If offline, it stays silent and never blocks work. Conflicting duplicate lockfiles fail closed (`LOCK_CONFLICT`, exit 1).
- **Release-triggered rollout, never scheduled:** Run a fleet rollout when a new Wayslate version is published, not on a recurring timer.
- **Strict allowlist:** Only repositories explicitly listed in the adoption registry with `"status": "active"` and `"excluded": false` are eligible. Unlisted repositories are never opened or modified.
- **Defense-in-depth exclusions:** Global `policy.exclude_scopes` (for example `["work", "corporate"]`) and `policy.exclude_patterns` provide a second fail-closed barrier.
- **Framework surfaces only:** The updater touches only the consumer lockfile (`framework/upstream.lock.json`, or legacy `upstream.lock.json` / `upstream.lock`), the `[framework]` table of `CONTEXT.toml`, and kit-managed files whose SHA-256 matches the lockfile. Consumer-owned files (`context.md`, `decisions.md`, `seat/`, `topics/`, local rules) are never overwritten.

## 2. Adoption Registry Schema

Consumer repositories are tracked in a JSON file validated against [`contracts/adoption-registry.schema.json`](../contracts/adoption-registry.schema.json):

```json
{
  "version": 1,
  "framework": "wayslate",
  "updated_at": "2026-12-18",
  "upstream": {
    "repository": "example-org/wayslate",
    "branch": "main",
    "latest_version": "0.14.0",
    "latest_commit": "0123456789abcdef0123456789abcdef01234567",
    "license": "APACHE-2.0"
  },
  "policy": {
    "exclude_scopes": ["work", "corporate"],
    "exclude_patterns": ["^internal-", "corp-"],
    "default_merge_policy": "pr_only"
  },
  "adoptions": [
    {
      "repository_id": "personal-notes",
      "repository": "example-user/personal-notes",
      "provider": "github",
      "default_branch": "main",
      "status": "active",
      "scope": "personal",
      "excluded": false,
      "merge_policy": "auto_merge",
      "adopted_version": "0.14.0"
    },
    {
      "repository_id": "shared-team-context",
      "repository": "partner-org/shared-team-context",
      "provider": "github",
      "default_branch": "main",
      "status": "active",
      "scope": "external-team",
      "excluded": true,
      "merge_policy": "pr_only",
      "adopted_version": "0.12.0",
      "notes": "Excluded until partner team approves rollout."
    }
  ]
}
```

## 3. CLI Usage

Always preview with `--dry-run` first:

```sh
# 1. Preview the rollout plan (read-only)
wayslate rollout \
  --registry /path/to/control-repo/state/wayslate-adoptions.json \
  --projects /path/to/projects.toml \
  --dry-run

# 2. Apply upgrades, open PRs (and auto-merge only where merge_policy == "auto_merge"), and update the registry
wayslate rollout \
  --registry /path/to/control-repo/state/wayslate-adoptions.json \
  --projects /path/to/projects.toml \
  --update-registry
```

Useful flags:
- `--target-version X.Y.Z` / `--target-commit SHA`: override the default target read from Wayslate's `pyproject.toml` and `HEAD`.
- `--workspace-root DIR`: fallback directory for locating local clones by `repository_id`.
- `--no-push`: commit changes on local `wayslate/upgrade-<version>` branches without pushing or opening PRs. Local commits (`COMMITTED_LOCAL`) never advance `adopted_version` in the registry, and `--no-push` cannot be combined with temporary clones and `--update-registry`.
- `--no-clone`: disable temporary cloning for repositories missing on disk (marks them `PENDING_NO_CLONE`).
- `--json`: emit a machine-readable JSON report instead of Markdown.
- **Exit codes:** `wayslate rollout` and `tools/rollout_upgrade.py` return exit code `0` when no repository fails closed, and exit code `1` whenever any repository records a `PENDING_*` failure or a lockfile error/conflict occurs.

## 4. Multi-Version Jumps, Missing Clones, and Conflicts

- **Multi-version jumps:** When a consumer jumps across multiple releases (for example `0.12.0` -> `0.14.0`), the updater reads every intermediate section in Wayslate's `CHANGELOG.md` in ascending SemVer order (`0.13.0`, then `0.14.0`) and lists all upgrade notes in the dry-run plan and PR description.
- **Missing local clones:** If a repository has no `local_path` (and is not found via `--projects` or `--workspace-root`), the updater clones it into a temporary directory, performs the inspection or upgrade there, and deletes the temporary directory on exit. If cloning fails, it records `PENDING_NO_CLONE` and continues with the remaining repositories.
- **Dirty working trees:** If a local checkout has uncommitted changes, the updater skips it (`SKIPPED_DIRTY`) and lists it as pending.
- **Local edits in managed files and missing kit sources (fail closed):** If a non-editable kit-managed file's SHA-256 differs from the recorded hash in the lockfile, or if a declared kit source is missing, the updater fails closed (`PENDING_CONFLICT`), preserves local files and the lockfile untouched, does not create a commit or open a PR, restores the original branch, and exits non-zero so the conflict is resolved explicitly.
- **Prose version mentions:** Mentions of the previous version in consumer-owned prose (`AI_BOOTSTRAP.md`, `README.md`) are not auto-rewritten; they are flagged in the PR checklist for human review.

## 5. Manual Procedure (Zero CLI)

Any person or AI without shell access can run the exact same workflow by following [`modules/skills-learning/skills/rollout-upgrade/SKILL.md`](../modules/skills-learning/skills/rollout-upgrade/SKILL.md):
1. Filter `adoptions[]` to `status == "active"` and `excluded == false` (excluding restricted scopes/patterns).
2. Check each repo's `framework/upstream.lock.json` (with fallback to `upstream.lock.json`, offline `upstream.lock`, or `CONTEXT.toml` `[framework]`).
3. Read intermediate `CHANGELOG.md` upgrade notes in order.
4. On branch `wayslate/upgrade-<version>`, update only framework metadata and unmodified kit-managed files; if a managed surface has local edits or a missing kit source, fail closed (`PENDING_CONFLICT`) without committing or opening a PR.
5. Respect `merge_policy` (`auto_merge` only if explicitly allowed and conflict-free; otherwise leave PR open).
6. Update the adoption registry (`adopted_version` advances only for `MERGED` or `UP_TO_DATE`, never `COMMITTED_LOCAL`) and share the summary table.

## Authority and restricted deployments

Wayslate owns generic development. Observe the Wayslate framework-evolution branch
before proposing a regression. Only an approved and tested import changes the
adopted commit. Keep project policy, evidence and personal state in their stores.

Work deployments can import a reviewed public kit through their own internal
approval process. Nothing flows back from work deployments, including metadata,
examples or lesson candidates. The general rollout excludes work, work-* and
corporate scopes even if the registry omits exclusions. Keep them explicitly
excluded in local registries as well. For other deployments, obtain consent,
rewrite a reusable finding with synthetic examples, check privacy and submit
it for human review. Never copy a private record into a public proposal.
