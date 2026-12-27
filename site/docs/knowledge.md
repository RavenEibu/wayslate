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
exclude_tags = ["private", "draft"]
```

Wayslate takes identity from the OS login running the CLI (session display names and model prompts cannot grant access). The built-in private root automatically indexes `rules/core.md`, `rules/user.md`, `skills/`, `learning/applied/`, `handoffs/` and `library.md` under `$WAYSLATE_HOME`. It is private, so none of it appears in a `--shared` answer. Rules appear as `standing rule` evidence and lead the pack when they match the question.

Unapproved material never enters the index, whatever the globs say: the learning inbox, proposals and decision records in the home, `proposals/` and `candidates/` folders and a root `PROPOSALS.md` in projects, and every `*.patch` file. A project's own `decisions/` folder stays searchable.

`exclude_tags` leaves out each note whose frontmatter has one of these tags. `private` also covers `private/diary`, and a `#private` in the text of a note does not count. A server that runs with `--shared-only` does not read such a file directly either. A note whose frontmatter cannot be read in full, for example without its closing `---`, stays out too, and the command names it. After you change the list, run `wayslate index update`. Wayslate `0.25.0` and older ignore this key and show those notes, so upgrade every copy that uses the same home first.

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

# Only files changed in the last seven days, and always your standing rules
wayslate ask "What did we decide about the retries?" --since 7d

# Only after you change the roots in knowledge.toml
wayslate index update
wayslate index stats
```

Before checking, write `answer.txt` from the returned passages. Keep both files outside indexed roots. A failed check alone does not capture a lesson. Add `--record-gap` to the check to save the original question on failure, or use `--feedback miss` for an explicit miss.

`--since` takes a date (`2026-12-01`), a date and time (`2026-12-01T09:30`) or a time back from now (`24h`, `7d`, `4w`, or `3m` for three months of 30 days). It reads the time of the file, so every file of a fresh clone looks new.

## Search that keeps itself up to date

Before each answer, `ask` and the MCP tool `wayslate_ask` compare your files with the last build and read only what changed. There is nothing to schedule and no background process. If the refresh cannot finish, you still get an answer from the last complete index, with the notice `Index: STALE`. The same notice appears while a folder with indexed files cannot be opened.

| Setting | Refreshes the index | Writes to disk |
| --- | --- | --- |
| Default | Before every question | The index when files changed, and the receipt that `--check` reads |
| `--no-auto-update`, or `auto_update = false` | Only when you run `wayslate index update` | The receipt only |
| `--read-only` | Never | Nothing in the home or your files |

To check the answer later with `--check`, use `--no-auto-update`: it leaves the index alone and still saves the receipt. `ask --read-only` saves none, so a later `--check` command [has no pack to read](troubleshooting.md#no-saved-evidence-pack). A server started with `mcp --read-only` keeps its packs in memory until it stops.

Each question replaces the receipt of the one before. An answer also shows a `Pack-ID`, and `--pack-id` names one of the last 32 packs. When several clients share one MCP server, pass that ID as `pack_id`. To check older answers, save each pack with `--json` and name it with `--pack`. The index still decides whether a passage exists, is current and may be seen, so an edited pack cannot make a wrong citation pass.

All three also work on `wayslate mcp`. To turn updates off for good, put this line above the first line in square brackets:

```text
auto_update = false
```

New folders are never searched by surprise. After you change the roots, run `wayslate index update` to confirm them. After you upgrade Wayslate itself, restart a running MCP server so that it loads the new code.

The step to `0.26.0` rebuilds the index once, by itself, with your next question. The file grows by about 40 to 50 percent. A server that you start with `--read-only` never writes, so run `wayslate index update` before you start it again.

## Links, aliases and tags of your notes

Wayslate reads the links that Obsidian and other note apps write. When a passage matches, the notes it links to come along.

- **By name:** `[[Suppliers]]` finds the note with that file name in any folder, `[[garden/Suppliers]]` the one at the end of that path, `[[../garden/Suppliers]]` the one at that path from the folder of your note, and `[[Suppliers#Seeds]]` the passage below that heading. Letter case does not matter.
- **By alias:** `aliases: [Spring plan]` in the frontmatter makes `[[Spring plan]]` lead to that note.
- **Backlinks:** up to two notes that link to a hit come along, marked `BACKLINK`, when the budget has room.
- **Only inside one root, and only when it is clear.** When two notes fit, Wayslate follows neither. For another root write `manual:guide.md`.
- **From a companion folder:** a question also covers each folder that `[[sources]]` in its `CONTEXT.toml` names, once you registered that folder as a root. Of your handoffs, it sees only those of that project.

[Set up an Obsidian vault](storage-local.md#search-an-obsidian-vault) in three steps.

## Optional: rank by meaning too

Without this, search compares words and stays on your computer. To find passages that say the same in other words, name an embedding endpoint, such as Ollama on this computer:

```text
[embeddings]
url = "http://127.0.0.1:11434"
model = "nomic-embed-text"
```

```text
wayslate index embed
wayslate index stats
```

- **Every passage with a vector is ranked.** A question also embeds up to 64 passages that have none yet (`max_uncached`), within 5 seconds (`timeout`). When the time is up, it ranks what it has and says so.
- **`index embed` prepares all of them,** or one root with `--root NAME`. You can go on asking meanwhile. If passages are left, it ends with 1, and the next run goes on from there.
- **A key never goes into this file.** Write the name of an environment variable in `api_key_env`. A key in `api_key` or a misspelled name stops `ask`, and `wayslate doctor . --home` reports `HOME_EMBEDDINGS_INVALID`.
- **Variables win over the file:** `WAYSLATE_EMBED_URL`, `WAYSLATE_EMBED_MODEL`, `WAYSLATE_EMBED_TIMEOUT`, `WAYSLATE_EMBED_MAX_UNCACHED` and `WAYSLATE_EMBED_API_KEY`.

## What leaves your computer?

Without an embedding endpoint, nothing does. With one, it gets the question and the first 1,000 characters of each passage that has no vector yet, even when the final pack is small. An ordinary question includes your own private passages, such as your personal rules and private roots. Only `--shared` limits it to shared roots. `wayslate index embed` sends every passage that you may see, or those of the root you name. If private text must stay on this computer, use a model server on this computer. Excluded files and passages that look like secrets are never sent. A server on your local network works too, and prints a warning because the text leaves this computer. Review the destination before enabling it. A failed embedding request can fall back to lexical results.

Use `--shared` for exports and inspect the prose. A visibility filter cannot redact a private fact copied into a shared document. Protect the index and receipts like the source files.

Passages that look like a password, token or key never enter the index, including addresses with a user name and password. The command says how many were left out, without showing them. The index reads the same list as [the scan of a commit](gates.md#before-something-leaves-your-computer) and is a little stricter: it also withholds placeholders, test keys such as `sk_test_...` and the `postgres:postgres@` address of a test database, which a commit may hold.

## 3. How chunking, ranking, and 1-hop expansion work

- **An index you can throw away:** it is one file, `.wayslate-state/index.sqlite`, and Git ignores it. It only holds copies of your files. `wayslate index build` reads every file again, and `wayslate index rebuild` also replaces an index file that is damaged. After an upgrade that changes the indexing rules, the next `ask` rebuilds it. With `--read-only`, `ask` writes nothing and stops if the index is missing or needs a rebuild.
- **Passages (chunks):** a file is cut at headings and blank lines. Each passage keeps its line numbers, counted from 1, the time of the last change, its Git commit, who may see it and what kind of evidence it is. Hidden paths, symbolic links, binary files and files over 2,000,000 bytes are skipped.
- **The order, and one step further:** results are ranked by their words with SQLite FTS5 BM25, or with the same method in plain Python where FTS5 is missing. A second table compares the stems of English words, so "commits" finds "commit". Whole words count twice as much. Archived notes, generated files and handoffs weigh less than a live document that says the same. A shared search builds a temporary index with only what may be seen, so private words never influence the order. From up to 20 results, Wayslate also follows links one step: Markdown links, [`[[wikilinks]]`](knowledge.md#links-aliases-and-tags-of-your-notes), file paths and line citations (`relation: EXPLICIT`).
- **The budget:** it counts every UTF-8 byte of a passage with its citation and source data, 1 unit each, so it works the same with any model. The default is 4,096, or 2,048 in a [Lite workspace](quickstart.md#lite-the-smallest-workspace). `--tokens N` overrides `--budget` with an estimate of four bytes per token.

## 4. Citations, staleness, and answer checking

Committed files produce citations like `manual:guide.md:L4-L6@<commit>`. Dirty, untracked, or non-Git files use `@worktree-<sha256>`. If a file changes on disk or its base commit becomes unreachable, the chunk is marked `STALE`. When checking an answer with `--check`, write one claim per sentence with its exact citation in square brackets before the period, or `UNKNOWN` alone when evidence is insufficient. Numbered and bulleted lists work with one claim per item. Tables always fail, because the check reads sentences. Write their rows as a list. When a check fails, `problem` gives the line of the answer, the reason and the citation that did not pass.
