# Machines, fleets and upgrades

> Inspect which machine you are running on, diagnose full environments, inventory multi-repo fleets, and roll out Wayslate upgrades safely.

HTML page: `fleet-rollout.html`

## 1. Host & Environment Awareness (`wayslate where`)

When working across laptops, dev servers, GPU boxes, or remote containers, never assume which machine an agent is running on. Configure `$WAYSLATE_HOME/config/hosts.toml` (validated by `contracts/hosts.schema.json`) and run `wayslate where` to inspect local probes, OS identity, capabilities, and peer reachability:

```text
wayslate where --no-network
# Include configured peer probes only when appropriate
wayslate where --json
```

## 2. Full-Environment Diagnostics (`wayslate doctor` & `check`)

`wayslate doctor` is a read-only semantic analyzer that catches drift before it breaks a session. It checks dangling links (excluding vendored third-party catalogs), duplicate IDs, stale indexes, capsule byte budgets, upstream locks, whether the first read fits the [window you declared](configuration.md#4-model-controls-and-commit_format) (`PROFILE_FIT`), whether [client hooks](client-hooks.md) are connected (with `--home`), BYO-Storage connector manifests (and inline secrets), multi-user `.git/wayslate-team.toml` hooks/branches/worktrees, and UTF-8/LF hygiene.

```text
# Diagnose the current repository
wayslate doctor .

# Diagnose both the repository AND $WAYSLATE_HOME (rules, humans.toml, provider symlinks)
wayslate doctor . --home

# Unified read-only gate (manifest + routing + lint + doctor)
wayslate check . --json
```

## 3. Multi-Repo Fleet & Team Status (`wayslate fleet`, `team-status`)

- `wayslate fleet`: Generates a read-only local Git inventory across every repository registered in `projects.toml` (branch, dirty state, ahead/behind counts).
- `wayslate team-status --include-remote --remote origin`: Compares local and remote-tracking user branches, flags divergent namesakes, and verifies per-user continuity receipts.

## 4. Release Rollouts & Upgrades (`wayslate rollout`, `upgrade`)

When maintaining multiple consumer repositories on Wayslate, use an `adoption-registry.schema.json` allowlist to propagate new Wayslate releases safely without overwriting consumer-owned files:

```text
# Inspect a workspace and preview a home upgrade
wayslate rollout --check-update .
wayslate upgrade --dry-run

# Preview a fleet rollout with your registry and local checkouts
wayslate rollout --registry adoption-registry.json --dry-run --no-clone
```

`wayslate upgrade` refreshes kit-managed files in your personal home. Restart your AI apps afterward, because a running MCP server keeps the old code. Use `--no-sync` to defer provider changes. Avoid `--force` if you need to keep local changes to managed skills.

For a fleet, review each planned branch and merge policy. The preview reads a disposable copy of the default branch and never touches your checkout. A real run switches branches there, and stops instead of replacing a local file that Git ignores. Removing `--dry-run` can commit, push and open pull requests. Use `--no-push` for local commits only, and `--update-registry` only when you intend to write the registry.

### Only published releases reach your repositories

The preview works with any registry. A real run, even with `--no-push`, stops unless the registry records a published release that matches the Wayslate you are running: `published_tag`, `published_at`, `latest_version` and the full `latest_commit`. Fill them in after you verify the GitHub Release. A branch, a draft or a prerelease is not enough.

If you maintain Wayslate itself, check that a checkout declares the same version everywhere, and that its changelog matches the version step. It works offline:

```text
wayslate rollout --audit-release .
```

The [release policy (in Spanish)](https://github.com/RavenEibu/wayslate/blob/main/docs/releasing.md) explains how each version number is chosen and who approves a release.

`wayslate rollout` collects intermediate `CHANGELOG.md` upgrade notes, preserves consumer-owned files, flags merge conflicts, respects per-repo `merge_policy`, and falls back to temporary clones when a local checkout is missing.

### What each status means

| Status | Meaning | What to do |
| --- | --- | --- |
| `WOULD_OPEN_PR`, `WOULD_AUTO_MERGE` | Dry run: what a real run would do. | Review the plan. |
| `UP_TO_DATE`, `MERGED` | The default branch has the target version. | Nothing. |
| `PR_OPEN` | A pull request is waiting, from this run or an earlier one. | Review and merge it. |
| `COMMITTED_LOCAL` | Committed on a local branch with `--no-push`. | Push it when ready. |
| `BRANCH_PUSHED_NO_PR_CLI` | The branch is on origin, but `gh` cannot open the pull request. | Open it yourself. |
| `SKIPPED_*` | Inactive, excluded or with uncommitted changes. | Commit your work if the repository should be included. |
| `PENDING_BASE_BEHIND` | Your local default branch lacks commits from origin. | Pull it and run again. |
| `PENDING_DOWNGRADE` | The repository already has a newer version. | Run the rollout from a newer Wayslate. |
| `PENDING_UNSUPPORTED_METADATA` | The version is written in a form the tool cannot edit. | Update it by hand. |
| `PENDING_CONFLICT` | A managed file has local edits, or a kit file is missing. | Resolve it by hand. |
| Other `PENDING_*` | The lockfile, Git, a clone, a push or a pull request failed. | Read the reason in the report, fix it and run again. |

Any `PENDING_*` status makes the command exit 1, and the other repositories continue. The [rollout guide](https://github.com/RavenEibu/wayslate/blob/main/docs/rollout.md#what-each-status-means) lists every status.

## 5. Onboarding & Ephemeral Cleanup (`onboard`, `preflight`, `clean`)

- `wayslate onboard`: Resumable multi-stage project onboarding emitting `deployment-v2` and deterministic `L0-L4` blueprints.
- `wayslate preflight`: Topology-aware readiness check for `INDIVIDUAL_WORK` and `GIT_REVIEWED_TEAM`.
- `wayslate clean --plan` / `--apply`: Explicit exact-file cleanup of ephemeral workspaces with promote-readback verification (never runs blind `rm -rf` on directory trees).
