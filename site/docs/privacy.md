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

## 3. Shared retrieval and secret scanning

- **`wayslate ask --shared`:** Strips private roots and any chunk referencing inaccessible roots, using a temporary visible FTS corpus so private term frequencies never affect shared ranking.
- **`wayslate learn`:** Scans stdin for API keys, tokens, and private markers; fails closed with exit code `3` and line numbers.
- **`wayslate rules scan-output --staged`:** Checks what a commit adds for your forbidden terms, card numbers, private keys, well-known tokens and literal passwords. It runs when you call it. To run it in every commit, add the [product guard's Git hooks](https://github.com/RavenEibu/wayslate/tree/main/modules/product-guard) and set `scan_output = true` in your [controls](configuration.md#4-model-controls-and-commit_format). It is [not a full secret scanner](gates.md).
- **`python3 tools/manifest_check.py`:** Scans every file of the Wayslate repository, not only what changed. Run it from a checkout, as Wayslate's own CI does. `wayslate check` also runs it in a repository that has a `MANIFEST.toml`. No commit starts it for you.

## 4. Files outside your workspace

These commands use other folders. None of them writes to your workspace.

- **`wayslate.pyz`:** The first run extracts its rules, skills and checkers into a private cache folder named after the file's SHA-256 digest (`wayslate-zipapp/` in your user cache). Every later run compares the copy with the archive. This also happens with `--read-only`. You can delete the folder at any time.
- **`wayslate team-status`:** Finds conflicts with `git merge-tree` in a temporary bare Git folder. It can hold merged copies of your files for a moment, and is then deleted.
- **`wayslate selfcheck`:** Creates a home and two sample workspaces in a temporary folder and deletes them at the end.
- **`wayslate hooks install` and `remove`:** Edit the settings file of the AI client you name, such as `~/.claude/settings.json`, and keep a list of those files in `config/hooks-installed.json` in your Wayslate home. Both show the change and ask first. See [Connect your AI client](client-hooks.md).

`wayslate start` and `wayslate sync` also link skills into the folders of your installed clients, and [copy your rules](learning.md#copy-your-rules-into-each-ai-client) there if you accept. `--no-sync` turns both off in `start`.
