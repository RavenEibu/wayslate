# Personal data and privacy

> Keep personal state isolated from shared roots, enforce OS-login permissions, record receipts, and redact sensitive locators while preserving hashes.

HTML page: `privacy.html`

## 1. Optional private-state adapter (`modules/private-state/`)

Default `INDIVIDUAL_WORK` and `GIT_REVIEWED_TEAM` modes do not require a private-state server. When you want isolated per-user working state (personal agenda pointers, local host references, private promotion candidates), `modules/private-state/` provides three optional building blocks:

- `seat-context.schema.json`: JSON Schema (Draft 2020-12) for a user's private `SeatContext` snapshot.
- `reconcile.py` (`F-021`): Optimistic multi-writer reconciliation (`STALE_BASE` -> disjoint auto-reconcile or explicit `STALE_BASE_CONFLICT`).
- `acl_gateway.py` (`F-022`): Provider-neutral Identity/ACL/Gateway interface enforcing `CROSS_USER_PRIVATE_ISOLATION`.

Every material transition in private seat state follows a strict write-ahead log (WAL) order under `seat/wal/`: `validate delta -> append receipt -> fsync -> atomically replace snapshot`. Unavailability of private state never blocks reading shared project context.

## 2. Provenance-preserving privacy projection (`wayslate privacy-check`)

When exporting evidence from private environments to shared or public repositories, blind redaction destroys auditability. `wayslate privacy-check` (powered by `tools/privacy_project.py`) keeps immutable commit SHAs and content digests intact while aliasing private hostnames, local paths, and credentials:

```text
wayslate privacy-check evidence.json --registry protected.json --salt-file private-salt.txt --scope atlas
```

Prepare `evidence.json` with a record such as `{"evidence_id":"demo-1","path":"notes.md","text":"draft"}`. Use a JSON array of protected strings such as `["internal-only"]` for the registry. Keep the private, nonempty salt file outside shared storage. You can repeat `--registry` to combine lists.

Inspect the output before sharing. Expect the original ID, a path starting with `loc-`, and `[REDACTED]` for the text. Unknown fields cause rejection. A summary still needs human review.

## 3. Shared retrieval & commit-time secret scanning

- **`wayslate ask --shared`:** Strips private roots and any chunk referencing inaccessible roots, using a temporary visible FTS corpus so private term frequencies never affect shared ranking.
- **`wayslate learn`:** Scans stdin for API keys, tokens, and private markers; fails closed with exit code `3` and line numbers.
- **`python3 tools/manifest_check.py`:** Scans the entire repository tree for secrets or private markers before every commit.

## 4. Files outside your workspace

Two commands use folders of their own. Neither one writes to your workspace.

- **`wayslate.pyz`:** The first run extracts its rules, skills and checkers into a private cache folder named after the file's SHA-256 digest (`wayslate-zipapp/` in your user cache). Every later run compares the copy with the archive. This also happens with `--read-only`. You can delete the folder at any time.
- **`wayslate team-status`:** Finds conflicts with `git merge-tree` in a temporary bare Git folder. It can hold merged copies of your files for a moment, and is then deleted.
