---
name: workspace-hygiene
description: Classify dirty checkouts and temporary scratch before cleanup, promote durable outputs with readback, inspect and apply exact-file cleanup manifests via wayslate clean, remove ephemeral worktrees safely, and sync canonical local clones. Use when closing a task, cleaning temp or worktree directories, finishing delegated edits, or for "clean up workspace", "prune worktrees", or "sync local clones".
---

# Workspace hygiene

Temporary scratch and ephemeral worktrees are execution state, not canonical memory, and dirty state is active evidence until classified. Promote what must survive before removing exact owned paths.

Core invariants: `EPHEMERAL_WORKSPACE != CANONICAL_CONTEXT`; `CLEANUP_READY != CLEANUP_AUTHORIZED`; `EXACT_PATH_CLEANUP != GLOBAL_TMP_PRUNE`.

## Steps

1. **Inventory operation-owned paths**: inspect the exact-file cleanup plan with `wayslate clean --plan`, list linked worktrees (`git worktree list`), and inspect dirty/untracked files (`git status --short`). Never scan or prune outside paths owned by the current operation.
2. **Classify every artifact before modifying or deleting it**:
   - `RETAIN_ACTIVE` — still needed by an open or interrupted operation; keep intact.
   - `PROMOTE_THEN_DELETE` — sole copy of durable state, evidence, or code; promote first.
   - `DELETE_NOW` — reproducible scratch with no remaining continuity or audit value.
   - `UNKNOWN_DO_NOT_DELETE` — unresolved ownership or downstream need; keep and flag.
3. **Promote with verified readback**: persist only compact validated conclusions, evidence pointers, or accepted diffs to their canonical owner (never dump whole scratch folders), verify exact committed SHA or file readback, and only then reclassify the exact scratch path as `DELETE_NOW`.
4. **Apply exact-file cleanup conservatively**:
   - After promotion and readback pass, review `wayslate clean --plan` again and apply only when authorized with `wayslate clean --apply`.
   - Before deleting a remote feature branch (even if a human says it was merged), inspect the target branch on the remote first so an unmerged PR is never closed accidentally. Confirm all commits are reachable from a named local/remote ref, create and verify a `git bundle --all` backup if anything is unpushed, then run plain `git worktree remove <exact-path>` (no `--force`). Block cleanup on dirty, locked, stale, or unreferenced worktrees.
5. **Reconcile canonical local clones**: after edits made in a temporary worktree, scratch copy, or another host, fast-forward the canonical local clone (`git fetch && git merge --ff-only`) and verify any newly created repository is cloned canonically and registered if a workspace registry check exists.
6. **Close with a bounded record** (`wayslate lang`): state owned paths, what was promoted and verified, what exact authorized paths were deleted, and what remains retained.

## Known traps

- **Drifting canonical clones**: pushing from a temporary worktree or remote client leaves the canonical local clone commits behind `origin`, causing the next session to read stale state.
- **Conflating knowledge GC with deletion**: compacting a doc does not authorize deleting raw scratch, and deleting scratch must not erase the sole evidence behind an active claim.
- **Age-based pruning**: old temporary files from an interrupted session remain `UNKNOWN_DO_NOT_DELETE` until current durable state proves they are obsolete.

## Do not

- Run `git reset --hard`, `git clean -fd`, `git worktree remove --force`, or wildcard deletes over a shared temp root.
- Run `wayslate clean --apply` before verifying `wayslate clean --plan` and readback of promoted material, or assume one host's temp root applies to another seat.
- Persist private workstation scratch paths in shared repositories.
