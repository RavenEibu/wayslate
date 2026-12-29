# Ask a repository question

Ask a question and get the passages that answer it, each with a citation you can check. Search runs on your machine by default, and it always starts from your current files: new and edited text is picked up before each question. Your standing rules are indexed too and lead the answer when they match. Drafts and proposals stay out.

If you used `wayslate start`, your project is already registered: private to your login in solo mode, shared with `--mode team`. From a code repository, `ask` finds its companion `<project>-context` folder. To add other sources, run `wayslate init-home` and edit `$WAYSLATE_HOME/config/knowledge.toml`. Give each repository a stable name for citations. Paths are relative to the home or absolute. Each directory has one configured name. Nested roots own their subtrees and apply their own visibility policy.

```toml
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

Set the owner to the requester's OS login. Wayslate takes the identity from the OS account running the CLI. Session display names and model inputs cannot grant access. The built-in private root indexes `rules/core.md`, `rules/user.md`, `skills/`, `learning/applied/`, `handoffs/` and `library.md` under the home. Its owner defaults to the home directory owner on POSIX and the current login on Windows. Set the top-level `home_owner` to override it. Use an access-controlled home per seat. Anyone who can directly read the SQLite file can read its contents.

```sh
wayslate ask "How are references checked?" --budget 4096   # builds or refreshes the index first
wayslate ask "How are references checked?" --shared --json > pack.json
wayslate ask --shared --check answer.txt                    # against the last pack
wayslate ask --shared --check answer.txt --pack pack.json   # against the pack you saved
wayslate ask --feedback miss "Where are the reference rules?"
wayslate ask "What did we decide about the retries?" --since 7d   # only files changed in the last seven days
wayslate index update                                      # only after changing your roots
wayslate index rebuild                                     # when ask says that the index file is damaged
wayslate index embed                                       # only with an [embeddings] table: prepare every passage
wayslate index stats
```

Pass the pack to your model of choice. Text and JSON work offline. Use `--shared` for an export, even when you own private roots. The shared pack omits private sources and chunks with explicit references into inaccessible roots. Unqualified paths and aliases resolve inside their own repository. Authors control what they publish in shared source prose.

### Only recent files

`--since` leaves out files that were last changed before a moment: a date (`2026-12-01`), a date and time (`2026-12-01T09:30`), or a time back from now (`24h`, `7d`, `4w`, or `3m` for three months of 30 days). Your standing rules always stay in, whatever their age. It reads the time of the file and not the history of Git, so every file of a fresh clone looks new.

### Leave notes out by tag

`exclude_tags` in a `[roots.*]` table keeps a note out of the index when its frontmatter has one of these tags:

```toml
[roots.vault]
path = "~/Notes"
visibility = "private"
owner = "seat-a"
exclude_tags = ["private", "draft"]
```

- Only `tags` or `tag` in the frontmatter count. A `#private` in the text of a note does not.
- `private` also covers `private/diary`. Letter case and a `#` in front make no difference.
- A server that runs with `--shared-only` does not read such a file directly either.
- The frontmatter is the part between two `---` lines at the top. Lists can stand on one line or on several, with or without brackets, and the whole part can be written like JSON.
- When Wayslate cannot read all of it, a tag may be hidden there, so the note stays out as well. That covers a missing `---`, `]` or quote, a key that comes twice, an indented key, `&names` and `*names`, and `+++` instead of `---`. `ask` and `index update` name such notes, except in a `--shared` answer. A root without `exclude_tags` keeps them.
- After you change the list, run `wayslate index update`. Until then, `ask` stops and names that command.
- Wayslate `0.25.0` and older do not know this key. If one of them uses the same home, it puts these notes back into the index and shows them. Upgrade every copy first, and restart the servers that are still open.

### Search from a companion folder

In a code repository with a `<project>-context` folder, or inside that folder, `ask` searches your home, the context folder and every folder that its `[[sources]]` name, as long as you registered that folder as a root too. A source alone makes nothing searchable. Of the handoffs in your home, it searches only `handoffs/<project>/`, where the project is the name of the root, of the context folder with or without `-context`, or of a code folder registered for it. That is how one question covers the context and, for example, [an Obsidian vault](../site/docs/storage-local.md#search-an-obsidian-vault).

## Source selection and updates

The gitignored `.wayslate-state/index.sqlite` holds derived chunks, two full-text tables, the aliases and tags of your notes, directed edges and, if you use them, vectors. It is never the only copy of anything. `wayslate index build` reads every file again. `wayslate index rebuild` does the same and first replaces an index file that is damaged. Build and update commit atomically. Each `ask`, and the MCP tool `wayslate_ask`, first compares file sizes, times and the Git commit with the last build, then reads only the files that changed. It removes deleted paths and refreshes links when targets change. An unchanged tree writes nothing. Apply refreshes paths in its commit, and `rules add` refreshes an existing index for both `--global` and `--workspace` saves. Learn refreshes the captured path, which stays outside retrieval while it is in the inbox. Either hook initializes a missing index. Neither one starts to search roots that you added or changed since the last build: they print a reminder to run `wayslate index update`. Indexing failures produce a warning and preserve the original action.

If the refresh cannot finish, for example because another process holds the index for more than five seconds or a source folder is missing, `ask` answers from the last complete index and prints `Index: STALE`. It says the same while a folder with indexed files cannot be opened. That text stays in the index until the folder can be read again or is really gone. `wayslate index build` and `index update` stop at a missing root and name its `[roots.*]` table. With `--json`, the `index` field says `CURRENT` or `STALE`. To update only by hand, pass `--no-auto-update` to `ask` or `mcp`, or put this line in `config/knowledge.toml`, above the first line in square brackets:

```toml
auto_update = false
```

| Setting | Refreshes the index | Writes to disk |
|---|---|---|
| Default | Before every question | The index when files changed, and the receipt that `--check` reads |
| `--no-auto-update`, or `auto_update = false` | Only when you run `wayslate index update` | The receipt only |
| `--read-only` on `ask` or `mcp` | Never | Nothing in the home or your files |

To check the answer later with `ask --check`, use `--no-auto-update`: it leaves the index alone and still saves the receipt. `ask --read-only` saves none, so a later `--check` command stops with `no saved evidence pack`, or reads an older pack if there is one. A server started with `mcp --read-only` keeps its packs in memory, so it can check answers until it stops.

Each question replaces the receipt of the one before. An answer also shows a `Pack-ID`, and `ask --check ANSWER --pack-id ID` uses that pack while it is one of the last 32. To check older answers, or to check one with `--read-only`, save the pack yourself with `ask "QUESTION" --json > pack.json` and name it with `--check ANSWER --pack pack.json`. The pack only says which passages the answer was given. The index still decides whether each passage exists, is current and may be seen, so an edited pack cannot make a wrong citation pass.

Two things can appear outside those folders, whatever the setting. `wayslate.pyz` extracts its own program files once into a [private cache](cli.md#run-from-a-single-portable-file-wayslatepyz) and verifies them on every run. `wayslate team-status` and `wayslate pr-check --merged` work out a merge with `git merge-tree` in a temporary folder, which can hold merged copies of your files for a moment, and then delete it. Neither one writes to a workspace. The optional [work journal](cli.md#work-journal) stays inside your Wayslate home.

A running MCP server follows file edits on its own. After you upgrade Wayslate itself, restart the AI app or the server so that it loads the new code.

Globs match case-sensitive root-relative paths, with `*` spanning directories. The default includes Markdown files. Hidden paths, symlinks, binary files and files over 2,000,000 bytes are skipped. Headings and blank lines delimit chunks. Long paragraphs split at line boundaries. Each chunk carries an inclusive one-based range, file mtime, base Git commit if available, visibility and a path-derived evidence class. Rules files in the home are standing rules, and so is a root `RULES.md` in a project, whatever its letter case. Archived material is history, and a file in `handoffs/` is a handoff. The `handoff` skill saves them in that folder of your home, which is a private root, so they never appear in a `--shared` answer. A `handoffs/` folder at the top of another root has the visibility of that root.

A passage that looks like it holds a password, token, key or card number is left out. That includes addresses with a user name and password in them. `ask`, `index build` and `index update` say how many passages were left out, never where or what they were.

A file whose name or folder name is not valid UTF-8 cannot be cited, so it stays out of the index until you rename it. That happens on Linux with files from an old archive or another encoding. `ask` and `index update` name such files, except in a `--shared` answer, and index everything else.

The index and the outgoing scan (`wayslate rules scan-output`) read one list of shapes, so whatever the scan refuses, the index leaves out. The index is a little stricter. It also withholds text that is only maybe a secret, such as a placeholder, a test key (`sk_test_...`) or the `postgres:postgres@` address of a test database. Those do not stop a commit, so a committed passage can be missing from your answers. When these rules change with a new release, the index rebuilds by itself.

Unapproved material never enters the index, whatever the globs say. In the home that covers `learning/inbox/`, `learning/proposals/`, `learning/decisions/` and `*.patch`. In every other root it covers `proposals/` and `candidates/` folders at any depth, a root `PROPOSALS.md` and `*.patch`. The comparison ignores letter case. A project's `decisions/` folder holds accepted decisions and stays searchable.

When an upgrade changes these built-in rules, the next `ask` rebuilds the index. The step to `0.26.0` does, and the file grows by about 40 to 50 percent, because it has a second full-text table. A server that you start with `mcp --read-only` never writes, so run `wayslate index update` before you start it again. A change to your own roots still needs `wayslate index update`, so a new folder is never searched before you confirm it. `ask --read-only` opens the index without writing anything, saves no receipt, reports `STALE` when files changed and fails when the index is missing or needs a rebuild. It also refuses an index in SQLite's write-ahead mode, which cannot be read without creating files next to it. Wayslate never uses that mode, but another program can switch it on. Run `wayslate index update` once to convert it.

A committed citation looks like `manual:guide.md:L4-L6@<commit>`. Paths use percent encoding. Dirty, untracked and non-Git files use `@worktree-<sha256>` to identify the actual bytes. A changed or missing file or unreachable base commit marks an indexed result `STALE`. Review current source and refresh the index before citing it.

## Retrieval and checking

The default ranker uses SQLite FTS5 BM25 on two tables. One compares whole words in any language. The other compares the stems of English words, so "commits" finds "commit". The two orders are combined, and a whole word counts twice as much as a stem. A build on SQLite without FTS5 selects the standard-library Python BM25 implementation, which compares whole words only. In the word search, archived notes, generated files and handoffs weigh 0.7, so a live document that says the same comes first. Ranking uses only eligible documents. Restricted searches build temporary tables with only what may be seen, so private term frequencies cannot affect the order. For each of up to 20 hits, expansion follows explicit outgoing references by one hop. Markdown links and file paths point to a document's first chunk. A line citation selects its containing chunk. Use a repo-qualified path for a cross-repository reference. `name:target` counts as one only when `name` is a configured root or `target` is a file path, so times, ratios, image tags and URLs stay ordinary text. A relative path that leaves its root hides the chunk unless it reaches a visible root or a directory declared under `[[sources]]` in the root's `CONTEXT.toml`. Lesson stems and slash-prefixed skill names must resolve uniquely within their repository. Each expanded result records its source citation and the relation type `EXPLICIT`, or `BACKLINK` for [a note that links to a hit](#links-between-notes). A standing rule leads the pack when it covers enough of the question's distinctive words. Every leading rule enters before any page that one of them links to. Archived notes never outrank it in that case.

### Links between notes

Wayslate reads the links that Obsidian and other note apps write, inside one root:

| You write | It leads to |
|---|---|
| `[[Suppliers]]`, `![[Suppliers]]` | The note with that file name, in any folder |
| `[[garden/Suppliers]]` | The note at the end of that path |
| `[[../garden/Suppliers]]`, `[[./Suppliers]]` | The note at that path, from the folder of the note that you write in |
| `[[Suppliers#Seeds]]` | The passage below that heading |
| `[[Suppliers\|our shops]]` | The same note. The text behind the bar is only shown |
| `[[Spring plan]]`, with `aliases: [Spring plan]` in a note | The note with that alias |

- Letter case does not matter. The path goes first, then the file name, then the alias.
- When two notes fit, Wayslate follows neither. A wrong link would bring wrong evidence.
- A link never leaves its root. For a file in another root write `manual:guide.md`, and for a skill `[skill:diagnose]`, as before.
- A path with `../` that climbs out of the root is no link, and it hides the passage like any other relative path that leaves its root.
- Up to two notes that link to a hit come along as well, marked `BACKLINK from [...]`. They enter last and only when the budget has room, and one that does not fit is not listed as omitted.
- A target in a folder that the reader may not see hides the passage, as with any other reference.

The evidence budget charges one unit per UTF-8 byte of each serialized chunk, including citation and provenance. This conservative estimate works without a model tokenizer. The question, instructions and outer formatting are additional. A whole chunk must fit to enter the pack. A very small budget can yield zero chunks. The default is 4096, or 2048 in a [Lite workspace](cli.md#lite-profile).

Write one claim per sentence with its exact pack citation in square brackets before the final period. Numbered and bulleted lists work, with one claim per item. Tables do not: the check reads sentences, so a Markdown table always fails. Write its rows as a list. Use `UNKNOWN` alone, with or without a period, when evidence is insufficient. Check reads the latest pack receipt for this OS login and audience, rechecks access and source bytes, and fails on missing, out-of-pack or stale citations. When several sessions ask at once, name the pack of the answer with `--pack-id ID` (`pack_id` over MCP), because the last receipt can belong to another question. A successful check establishes citation coverage only. Interpretation, deployment and runtime claims require independent evidence.

Use the full citation when possible. A unique `short_ref` from the current pack also works. Text output prints it after the full tag, as `or [...]`. The checker reports `semantic_support: NOT_EVALUATED` even when all citations pass.

When a check fails, `problem` holds the first place that failed: `line` in the answer, `ref` (the tag, or null) and `reason`:

| `reason` | What to do |
|---|---|
| `MISSING_CITATION` | Add the tag of the passage before the final period of that sentence |
| `CITATION_NOT_VALID` | The tag is not in the last pack, or its source changed. Ask again and copy the new tag |
| `CITATION_NOT_AT_END_OF_CLAIM` | Move the tag to the end of the sentence, after the claim |
| `UNCLOSED_CODE_BLOCK` | Close the code block that starts on that line |
| `NO_CLAIMS` | The answer is empty or has only headings. Write `UNKNOWN` if the evidence is not enough |

The report also repeats the `question` of the pack it used, so you can tell when another question replaced it. With `--shared` it leaves the question out.

A failed check returns exit 1. Add `--record-gap` to capture the original question on failure, or use `--feedback miss` to record a miss explicitly. Both use the deduplicating, secret-filtered learn command. The answer text stays out of the lesson.

### Notes of past work are no evidence

`wayslate ask "QUESTION" --include-journal` adds up to 5 matching notes of the [work journal](cli.md#work-journal) about this project, below the evidence and under their own heading: `JOURNAL != CONTEXT`. Use them to remember where you were, and read `CONTEXT` and the files before you go on.

- They are outside the passages and citations of the pack. An answer that cites one fails `--check`.
- Each note is checked again for secrets and your `deny_terms`, as if it were written now.
- `--shared` refuses the flag, because the journal is private to this computer.

## Optional semantic ranking

By default, search compares words and stays on this machine. To rank by meaning as well, name an embedding endpoint in `config/knowledge.toml`. Any server with an OpenAI-compatible `/v1/embeddings` works, such as Ollama, llama.cpp or vLLM:

```toml
[embeddings]
url = "http://127.0.0.1:11434"
model = "nomic-embed-text"
```

| Key | Default | Meaning |
|---|---|---|
| `url` | None | The address of the endpoint. Without it, nothing is embedded |
| `model` | `nomic-embed-text` | The model to ask for |
| `api_key_env` | None | The name of the environment variable that holds the key. Never the key itself |
| `timeout` | `5` | Seconds for all requests of one question, at most 3,600 |
| `max_uncached` | `64` | How many passages without a vector one question may embed |

`WAYSLATE_EMBED_URL`, `WAYSLATE_EMBED_MODEL`, `WAYSLATE_EMBED_API_KEY_ENV`, `WAYSLATE_EMBED_TIMEOUT` and `WAYSLATE_EMBED_MAX_UNCACHED` win over the file. `WAYSLATE_EMBED_API_KEY` still holds a key directly. A key written into the file (`api_key`), an unknown name or a wrong type stops `ask` with an error that never repeats the value, and `wayslate doctor --home` reports it as `HOME_EMBEDDINGS_INVALID`.

**What is ranked.** Every passage that has a vector and that the question may show, with no limit on their number. Vectors are kept in the index by content, so an edited passage only needs a new one. A question also embeds up to `max_uncached` passages that have none yet, those that match its words first. When the time is up or the endpoint fails on the way, `ask` ranks what it has and says so. When the endpoint does not answer at all, word search answers alone and a warning says so.

**Prepare every passage at once.** This makes the first questions complete:

```sh
wayslate index embed
wayslate index embed --root manual --batch 32 --timeout 30
```

`--root` limits it to one root, `--batch` sets the passages in one request (32) and `--timeout` the seconds for one request (30). It saves each finished batch and does not hold the index while the model works, so you can go on asking. It ends with 1 when passages are left, and the next run goes on from there. `wayslate index stats` counts the `vectors` of the current model. A rebuild of the index keeps them, also those of a folder that is offline at that moment.

**What leaves this machine.** The endpoint gets the question and the first 1,000 characters of each passage that has no vector yet. An ordinary question includes your own private passages, such as `rules/user.md` and private roots. Only `--shared` limits it to shared roots. `index embed` sends every passage that you may see, or those of the root you name. If private text must stay on this machine, use a model server on this machine. Excluded files, other people's private roots and passages that look like secrets are never sent. An endpoint outside this machine, such as a model server on your network, works and prints a warning. Check the audience and endpoint first.

`--tokens N` sets the pack budget to four times N bytes, overriding `--budget` regardless of ranking method.
