# Personal data and privacy

> Keep personal notes apart from shared ones, hide names and paths in what you export, and see which files Wayslate writes outside your workspace.

- **For:** People who share a workspace, export evidence or want to know where data goes.
- **You get:** Commands that hide private details and keep proof of the source.

HTML page: `privacy.html`

**Which part do you need?**

- **Sharing or committing something?** Go to [shared retrieval and secret scanning](privacy.md#3-shared-retrieval-and-secret-scanning).
- **Sending a private document to a cloud AI?** Read [Private documents and a cloud AI](private-documents.md).
- **Wondering what Wayslate writes on your computer?** See [files outside your workspace](privacy.md#4-files-outside-your-workspace).

## 1. Optional private-state adapter (`modules/private-state/`)

Most people can skip this section. The default `INDIVIDUAL_WORK` and `GIT_REVIEWED_TEAM` modes need no server for private state. If you build a tool that keeps each person's working state apart (agenda, references to their computers, notes that are not ready to share), `modules/private-state/` has reference code to start from. No `wayslate` command keeps private state with it.

- `seat-context.schema.json`: the format of one person's private state, a `SeatContext` (JSON Schema, Draft 2020-12).
- `reconcile.py` (`F-021`): merges changes from several writers. If one started from old data (`STALE_BASE`), changes to different fields merge by themselves, and changes to the same field stop with an explicit `STALE_BASE_CONFLICT`.
- `acl_gateway.py` (`F-022`): a reference for deciding who may read what, for any provider. It shows the rule `CROSS_USER_PRIVATE_ISOLATION`: nobody reads another person's private state. No real access goes through it.
- `seat_state.py`: a library for the older layout, which no command creates. It also needs the `jsonschema` package. It is removed in `0.27.0`.

`seat_state.py` writes each change to a log under `seat/wal/` before the state itself, in this order: `validate delta -> append receipt -> fsync -> atomically replace snapshot`. A crash cannot leave a half-written state. If private state is unavailable, you can still read the shared context of the project.

## 2. Provenance-preserving privacy projection (`wayslate privacy-check`)

Sometimes you must show that something happened without showing where. Blacking out a record by hand also destroys the proof. `wayslate privacy-check` (`tools/privacy_project.py`) keeps the parts that prove the source, such as commit SHAs and content digests, and replaces private computer names, local paths and credentials.

```text
wayslate privacy-check evidence.json --registry protected.json --salt-file private-salt.txt --scope atlas
```

Prepare `evidence.json` with a record such as `{"evidence_id":"demo-1","path":"notes.md","text":"draft"}`. Use a JSON array of protected strings such as `["internal-only"]` for the registry. Keep the private, nonempty salt file outside shared storage. You can repeat `--registry` to combine lists.

Inspect the output before sharing. Expect the original ID, a path starting with `loc-`, and `[REDACTED]` for the text. Unknown fields cause rejection. A summary still needs human review.

This works on structured records. For the text of a document, use [the five phases for private documents](private-documents.md).

## 3. Shared retrieval and secret scanning

- **`wayslate ask --shared`:** answers from shared folders only. It leaves out private roots and any passage that mentions a folder the others cannot open. Private words do not even influence the order of the results.
- **`wayslate learn`:** looks for API keys, tokens and private markers before it saves a lesson. If it finds one, it stops with exit code `3` and gives the line numbers.
- **`wayslate rules scan-output --staged`:** Checks what a commit adds for your forbidden terms, card numbers, private keys, well-known tokens, addresses with a password and literal passwords. It runs when you call it. To run it in every commit, add the [product guard's Git hooks](https://github.com/RavenEibu/wayslate/tree/main/modules/product-guard) and set `scan_output = true` in your [controls](configuration.md#4-model-controls-and-commit_format). It is [not a full secret scanner](gates.md).
- **`python3 tools/manifest_check.py`:** Scans every file of the Wayslate repository, not only what changed. Run it from a checkout, as Wayslate's own CI does. `wayslate check` also runs it in a repository that has a `MANIFEST.toml`. No commit starts it for you.

## 4. Files outside your workspace

These commands use other folders. None of them writes to your workspace.

- **`wayslate.pyz`:** The first run extracts its rules, skills and checkers into a private cache folder named after the file's SHA-256 digest (`wayslate-zipapp/` in your user cache). Every later run compares the copy with the archive. This also happens with `--read-only`. You can delete the folder at any time.
- **`wayslate team-status` and `wayslate pr-check --merged`:** Work out a merge with `git merge-tree` in a temporary folder. It can hold merged copies of your files for a moment, and is then deleted.
- **`wayslate journal`:** Off until you turn it on. It then keeps short excerpts of your requests and of the replies in your Wayslate home for 14 days, for your account only. [What it keeps](client-hooks.md#pick-up-work-that-was-cut-off).
- **`wayslate selfcheck`:** Creates a home and two sample workspaces in a temporary folder and deletes them at the end.
- **`wayslate hooks install` and `remove`:** Edit the settings file of the AI client you name, such as `~/.claude/settings.json`, and keep a list of those files in `config/hooks-installed.json` in your Wayslate home. Both show the change and ask first. See [Connect your AI client](client-hooks.md).

`wayslate start` and `wayslate sync` also link skills into the folders of your installed clients, and [copy your rules](learning.md#copy-your-rules-into-each-ai-client) there if you accept. `--no-sync` turns both off in `start`.
