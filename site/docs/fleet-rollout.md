# Host Awareness, Fleet & Rollout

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

`wayslate doctor` is a read-only semantic analyzer that catches drift before it breaks a session. It checks dangling links (excluding vendored third-party catalogs), duplicate IDs, stale indexes, capsule byte budgets, upstream locks, BYO-Storage connector manifests (and inline secrets), multi-user `.git/wayslate-team.toml` hooks/branches/worktrees, and UTF-8/LF hygiene.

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

`wayslate upgrade` refreshes kit-managed files in your personal home. Use `--no-sync` to defer provider changes. Avoid `--force` if you need to keep local changes to managed skills.

For a fleet, review each planned branch and merge policy. Removing `--dry-run` can commit, push and open pull requests. Use `--no-push` for local commits only, and `--update-registry` only when you intend to write the registry.

`wayslate rollout` collects intermediate `CHANGELOG.md` upgrade notes, preserves consumer-owned files, flags merge conflicts, respects per-repo `merge_policy`, and falls back to temporary clones when a local checkout is missing.

## 5. Onboarding & Ephemeral Cleanup (`onboard`, `preflight`, `clean`)

- `wayslate onboard`: Resumable multi-stage project onboarding emitting `deployment-v2` and deterministic `L0-L4` blueprints.
- `wayslate preflight`: Topology-aware readiness check for `INDIVIDUAL_WORK` and `GIT_REVIEWED_TEAM`.
- `wayslate clean --plan` / `--apply`: Explicit exact-file cleanup of ephemeral workspaces with promote-readback verification (never runs blind `rm -rf` on directory trees).
