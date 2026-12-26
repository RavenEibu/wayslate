# Machines, fleets and upgrades

> See which computer you are on, find problems in a setup, list many repositories at once and upgrade them safely.

- **For:** People who look after several computers or repositories.
- **You get:** Reports that change nothing, and a preview before every upgrade.
- **You need:** The command line. Git for more than one repository.

HTML page: `fleet-rollout.html`

## 1. Host & environment awareness (`wayslate where`)

An agent can run on your laptop, on a server or in a remote container, and it may not know which. Describe your computers in `$WAYSLATE_HOME/config/hosts.toml` (the format is in `contracts/hosts.schema.json`). `wayslate where` then tells which one this is, what it can do and which of the others answer:

```text
wayslate where --no-network
# Include configured peer probes only when appropriate
wayslate where --json
```

## 2. Full-environment diagnostics (`wayslate doctor` & `check`)

`wayslate doctor` looks for problems before they break a session. It only reads. It checks:

- links that lead nowhere (except inside third-party catalogs), repeated IDs and outdated indexes;
- the size of your context files, and whether the first read fits the [window you declared](configuration.md#4-model-controls-and-commit_format) (`PROFILE_FIT`);
- the Wayslate version that a repository is locked to;
- storage connectors, and secrets written inside them;
- team hooks, branches and worktrees, when there is a `.git/wayslate-team.toml`;
- text encoding and line endings (UTF-8 and LF);
- with `--home`, whether [client hooks](client-hooks.md) are connected.

```text
# Diagnose the current repository
wayslate doctor .

# Diagnose both the repository AND $WAYSLATE_HOME (rules, humans.toml, provider symlinks)
wayslate doctor . --home

# Unified read-only gate (manifest + routing + lint + doctor)
wayslate check . --json
```

## 3. Multi-repo fleet & team status (`wayslate fleet`, `team-status`)

- `wayslate fleet`: lists every repository in `projects.toml` with its branch, its uncommitted changes and how far it is ahead or behind. It changes nothing.
- `wayslate team-status --include-remote --remote origin`: compares the branches of each person with the last known remote ones, reports two branches with the same name and different content, and checks each person's activity receipt.

## 4. Release rollouts & upgrades (`wayslate rollout`, `upgrade`)

If several repositories use Wayslate, list them in a registry (`adoption-registry.schema.json`). A rollout then brings a new release to each one and leaves the files that belong to that repository alone:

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

## 5. Onboarding & ephemeral cleanup (`onboard`, `preflight`, `clean`)

- `wayslate onboard`: sets up a project in stages that you can stop and resume. It writes `deployment.json`, the workspace files and three profiles.
- `wayslate preflight`: checks that a setup is ready, for one person (`INDIVIDUAL_WORK`) or for a team (`GIT_REVIEWED_TEAM`).
- `wayslate clean --plan` / `--apply`: removes temporary workspaces, one exact file at a time, after it verified that what you wanted to keep was saved. It never runs a blind `rm -rf` on a folder. It reads the files from `.wayslate-state/ephemeral.json` in your Wayslate home, and nothing writes that list for you.
