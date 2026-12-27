# Local search and citations

> Find passages you can cite and verify. Search runs locally, reads your latest edits first and returns evidence for you or your model.

- **For:** Anyone who wants answers that point to a line in their own files.
- **You get:** Search over the folders you choose, with private ones kept out of shared results.
- **You need:** The command line. No model and no network.

HTML page: `knowledge.html`

Ask a question about your own files and get the exact passages back, each with a citation you can check. Everything runs on your computer unless you configure an outside model. Edit a file and ask right away: Wayslate reads your latest changes first.

New to citations? [Try a complete example](first-answer.md). From a code repository, `ask` also finds its companion `<project>-context` folder. If you used `start`, inspect the existing project root before adding another one. Relative paths below start at the Wayslate home. Replace `seat-a` with the private owner’s OS login.

## 1. Configure source roots (`knowledge.toml`)

Run `wayslate init-home` and edit `$WAYSLATE_HOME/config/knowledge.toml`. Give each repository a stable name for citations and declare its visibility policy (`shared` vs. `private`):

```text
[roots.manual]
path = "../manual"
visibility = "shared"
include = ["*.md", "specs/*.txt"]
exclude = ["drafts/*"]

[roots.notes]
path = "../notes"
visibility = "private"
owner = "seat-a"
```

Wayslate takes identity from the OS login running the CLI (session display names and model prompts cannot grant access). The built-in private root automatically indexes `rules/core.md`, `rules/user.md`, `skills/`, `learning/applied/`, and `library.md` under `$WAYSLATE_HOME`. Rules appear as `standing rule` evidence and lead the pack when they match the question.

Unapproved material never enters the index, whatever the globs say: the learning inbox, proposals and decision records in the home, `proposals/` and `candidates/` folders and a root `PROPOSALS.md` in projects, and every `*.patch` file. A project's own `decisions/` folder stays searchable.

## 2. Build, query, and check answers

```text
# Assemble a byte-budgeted context pack (text or JSON, local by default).
# The index is built on first use and refreshed before every question.
wayslate ask "How are references checked?" --budget 4096
wayslate ask "How are references checked?" --shared --json > pack.json

# Verify that an answer's citations match the latest pack receipt and are not STALE
wayslate ask --shared --check answer.txt

# The same, against the pack you saved above, even after other questions
wayslate ask --shared --check answer.txt --pack pack.json

# Record a retrieval miss into the secret-filtered learning inbox
wayslate ask --feedback miss "Where are the reference rules?"

# Only after you change the roots in knowledge.toml
wayslate index update
wayslate index stats
```

Before checking, write `answer.txt` from the returned passages. Keep both files outside indexed roots. A failed check alone does not capture a lesson. Add `--record-gap` to the check to save the original question on failure, or use `--feedback miss` for an explicit miss.

## Search that keeps itself up to date

Before each answer, `ask` and the MCP tool `wayslate_ask` compare your files with the last build and read only what changed. There is nothing to schedule and no background process. If the refresh cannot finish, you still get an answer from the last complete index, with the notice `Index: STALE`. The same notice appears while a folder with indexed files cannot be opened.

| Setting | Refreshes the index | Writes to disk |
| --- | --- | --- |
| Default | Before every question | The index when files changed, and the receipt that `--check` reads |
| `--no-auto-update`, or `auto_update = false` | Only when you run `wayslate index update` | The receipt only |
| `--read-only` | Never | Nothing in the home or your files |

To check the answer later with `--check`, use `--no-auto-update`: it leaves the index alone and still saves the receipt. `ask --read-only` saves none, so a later `--check` command [has no pack to read](troubleshooting.md#no-saved-evidence-pack). A server started with `mcp --read-only` keeps its packs in memory until it stops.

Each question replaces the receipt of the one before. To check several answers, save each pack with `--json` and name it with `--pack`. The index still decides whether a passage exists, is current and may be seen, so an edited pack cannot make a wrong citation pass.

All three also work on `wayslate mcp`. To turn updates off for good, put this line above the first `[roots.*]` table:

```text
auto_update = false
```

New folders are never searched by surprise. After you change the roots, run `wayslate index update` to confirm them. After you upgrade Wayslate itself, restart a running MCP server so that it loads the new code.

## What leaves your computer?

With `WAYSLATE_EMBED_URL` unset, retrieval uses local ranking. Setting it enables semantic ranking and sends the question and up to 1,000 characters from each of up to 128 eligible chunks to that endpoint, even when the final pack is small. An ordinary question includes your own private passages, such as your personal rules and private roots. Only `--shared` limits them to shared roots. If private text must stay on this computer, use `--shared` or a model server on this computer. Excluded files and passages that look like secrets are never sent. A server on your local network works too, and prints a warning because the text leaves this computer. Review the destination before enabling it. A failed embedding request can fall back to lexical results.

Use `--shared` for exports and inspect the prose. A visibility filter cannot redact a private fact copied into a shared document. Protect the index and receipts like the source files.

Passages that look like a password, token or key never enter the index, including web addresses with a user name and password. The command says how many were left out, without showing them.

## 3. How chunking, ranking, and 1-hop expansion work

- **An index you can throw away:** it is one file, `.wayslate-state/index.sqlite`, and Git ignores it. It only holds copies of your files. `wayslate index build` reads every file again, and `wayslate index rebuild` also replaces an index file that is damaged. After an upgrade that changes the indexing rules, the next `ask` rebuilds it. With `--read-only`, `ask` writes nothing and stops if the index is missing or needs a rebuild.
- **Passages (chunks):** a file is cut at headings and blank lines. Each passage keeps its line numbers, counted from 1, the time of the last change, its Git commit, who may see it and what kind of evidence it is. Hidden paths, symbolic links, binary files and files over 2,000,000 bytes are skipped.
- **The order, and one step further:** results are ranked by their words with SQLite FTS5 BM25, or with the same method in plain Python where FTS5 is missing. A shared search builds a temporary index with only what may be seen, so private words never influence the order. From up to 20 results, Wayslate also follows links one step: Markdown links, file paths and line citations (`relation: EXPLICIT`).
- **The budget:** it counts every UTF-8 byte of a passage with its citation and source data, 1 unit each, so it works the same with any model. The default is 4,096, or 2,048 in a [Lite workspace](quickstart.md#lite-the-smallest-workspace). `--tokens N` overrides `--budget` with an estimate of four bytes per token.

## 4. Citations, staleness, and answer checking

Committed files produce citations like `manual:guide.md:L4-L6@<commit>`. Dirty, untracked, or non-Git files use `@worktree-<sha256>`. If a file changes on disk or its base commit becomes unreachable, the chunk is marked `STALE`. When checking an answer with `--check`, write one claim per sentence with its exact citation in square brackets before the period, or `UNKNOWN` alone when evidence is insufficient. Numbered and bulleted lists work with one claim per item. Tables always fail, because the check reads sentences. Write their rows as a list. When a check fails, `problem` gives the line of the answer, the reason and the citation that did not pass.
