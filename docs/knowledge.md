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

Set the owner to the requester's OS login. Wayslate takes the identity from the OS account running the CLI. Session display names and model inputs cannot grant access. The built-in private root indexes `rules/core.md`, `rules/user.md`, `skills/`, `learning/applied/` and `library.md` under the home. Its owner defaults to the home directory owner on POSIX and the current login on Windows. Set the top-level `home_owner` to override it. Use an access-controlled home per seat. Anyone who can directly read the SQLite file can read its contents.

```sh
wayslate ask "How are references checked?" --budget 4096   # builds or refreshes the index first
wayslate ask "How are references checked?" --shared --json > pack.json
wayslate ask --shared --check answer.txt                    # against the last pack
wayslate ask --shared --check answer.txt --pack pack.json   # against the pack you saved
wayslate ask --feedback miss "Where are the reference rules?"
wayslate index update                                      # only after changing your roots
wayslate index rebuild                                     # when ask says that the index file is damaged
wayslate index stats
```

Pass the pack to your model of choice. Text and JSON work offline. Use `--shared` for an export, even when you own private roots. The shared pack omits private sources and chunks with explicit references into inaccessible roots. Unqualified paths and aliases resolve inside their own repository. Authors control what they publish in shared source prose.

## Source selection and updates

The gitignored `.wayslate-state/index.sqlite` holds derived chunks, lexical postings and directed edges. It is never the only copy of anything. `wayslate index build` reads every file again. `wayslate index rebuild` does the same and first replaces an index file that is damaged. Build and update commit atomically. Each `ask`, and the MCP tool `wayslate_ask`, first compares file sizes, times and the Git commit with the last build, then reads only the files that changed. It removes deleted paths and refreshes links when targets change. An unchanged tree writes nothing. Apply refreshes paths in its commit, and `rules add` refreshes an existing index for both `--global` and `--workspace` saves. Learn refreshes the captured path, which stays outside retrieval while it is in the inbox. Either hook initializes a missing index. Neither one starts to search roots that you added or changed since the last build: they print a reminder to run `wayslate index update`. Indexing failures produce a warning and preserve the original action.

If the refresh cannot finish, for example because another process holds the index for more than five seconds or a source folder is missing, `ask` answers from the last complete index and prints `Index: STALE`. It says the same while a folder with indexed files cannot be opened. That text stays in the index until the folder can be read again or is really gone. `wayslate index build` and `index update` stop at a missing root and name its `[roots.*]` table. With `--json`, the `index` field says `CURRENT` or `STALE`. To update only by hand, pass `--no-auto-update` to `ask` or `mcp`, or put this line above the first `[roots.*]` table in `config/knowledge.toml`:

```toml
auto_update = false
```

| Setting | Refreshes the index | Writes to disk |
|---|---|---|
| Default | Before every question | The index when files changed, and the receipt that `--check` reads |
| `--no-auto-update`, or `auto_update = false` | Only when you run `wayslate index update` | The receipt only |
| `--read-only` on `ask` or `mcp` | Never | Nothing in the home or your files |

To check the answer later with `ask --check`, use `--no-auto-update`: it leaves the index alone and still saves the receipt. `ask --read-only` saves none, so a later `--check` command stops with `no saved evidence pack`, or reads an older pack if there is one. A server started with `mcp --read-only` keeps its packs in memory, so it can check answers until it stops.

Each question replaces the receipt of the one before. To check several answers, or to check one with `--read-only`, save the pack yourself with `ask "QUESTION" --json > pack.json` and name it with `--check ANSWER --pack pack.json`. The pack only says which passages the answer was given. The index still decides whether each passage exists, is current and may be seen, so an edited pack cannot make a wrong citation pass.

Two things can appear outside those folders, whatever the setting. `wayslate.pyz` extracts its own program files once into a [private cache](cli.md#run-from-a-single-portable-file-wayslatepyz) and verifies them on every run. `wayslate team-status` and `wayslate pr-check --merged` work out a merge with `git merge-tree` in a temporary folder, which can hold merged copies of your files for a moment, and then delete it. Neither one writes to a workspace. The optional [work journal](cli.md#work-journal) stays inside your Wayslate home.

A running MCP server follows file edits on its own. After you upgrade Wayslate itself, restart the AI app or the server so that it loads the new code.

Globs match case-sensitive root-relative paths, with `*` spanning directories. The default includes Markdown files. Hidden paths, symlinks, binary files and files over 2,000,000 bytes are skipped. Headings and blank lines delimit chunks. Long paragraphs split at line boundaries. Each chunk carries an inclusive one-based range, file mtime, base Git commit if available, visibility and a path-derived evidence class. Rules files in the home are standing rules, and so is a root `RULES.md` in a project, whatever its letter case. Archived material is history.

A passage that looks like it holds a password, token or key is left out. That includes web addresses with a user name and password in them. `ask`, `index build` and `index update` say how many passages were left out, never where or what they were.

Unapproved material never enters the index, whatever the globs say. In the home that covers `learning/inbox/`, `learning/proposals/`, `learning/decisions/` and `*.patch`. In every other root it covers `proposals/` and `candidates/` folders at any depth, a root `PROPOSALS.md` and `*.patch`. The comparison ignores letter case. A project's `decisions/` folder holds accepted decisions and stays searchable.

When an upgrade changes these built-in rules, the next `ask` rebuilds the index. A change to your own roots still needs `wayslate index update`, so a new folder is never searched before you confirm it. `ask --read-only` opens the index without writing anything, saves no receipt, reports `STALE` when files changed and fails when the index is missing or needs a rebuild. It also refuses an index in SQLite's write-ahead mode, which cannot be read without creating files next to it. Wayslate never uses that mode, but another program can switch it on. Run `wayslate index update` once to convert it.

A committed citation looks like `manual:guide.md:L4-L6@<commit>`. Paths use percent encoding. Dirty, untracked and non-Git files use `@worktree-<sha256>` to identify the actual bytes. A changed or missing file or unreachable base commit marks an indexed result `STALE`. Review current source and refresh the index before citing it.

## Retrieval and checking

The default ranker uses SQLite FTS5 BM25. A build on SQLite without FTS5 selects the standard-library Python BM25 implementation. Ranking uses only eligible documents. Restricted searches build a temporary visible FTS corpus so private term frequencies cannot affect the order. For each of up to 20 lexical hits, expansion follows explicit outgoing references by one hop. Markdown links and file paths point to a document's first chunk. A line citation selects its containing chunk. Use a repo-qualified path for a cross-repository reference. `name:target` counts as one only when `name` is a configured root or `target` is a file path, so times, ratios, image tags and URLs stay ordinary text. A relative path that leaves its root hides the chunk unless it reaches a visible root or a directory declared under `[[sources]]` in the root's `CONTEXT.toml`. Lesson stems and slash-prefixed skill names must resolve uniquely within their repository. Each expanded result records its source citation and the relation type `EXPLICIT`. A standing rule leads the pack when it covers enough of the question's distinctive words. Every leading rule enters before any page that one of them links to. Archived notes never outrank it in that case.

The evidence budget charges one unit per UTF-8 byte of each serialized chunk, including citation and provenance. This conservative estimate works without a model tokenizer. The question, instructions and outer formatting are additional. A whole chunk must fit to enter the pack. A very small budget can yield zero chunks. The default is 4096, or 2048 in a [Lite workspace](cli.md#lite-profile).

Write one claim per sentence with its exact pack citation in square brackets before the final period. Numbered and bulleted lists work, with one claim per item. Tables do not: the check reads sentences, so a Markdown table always fails. Write its rows as a list. Use `UNKNOWN` alone, with or without a period, when evidence is insufficient. Check reads the latest pack receipt for this OS login and audience, rechecks access and source bytes, and fails on missing, out-of-pack or stale citations. In concurrent sessions, check before issuing another question for the same audience. A successful check establishes citation coverage only. Interpretation, deployment and runtime claims require independent evidence.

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

## Optional semantic ranking

Leave `WAYSLATE_EMBED_URL` unset for local retrieval. When configured, the embedding adapter sends the question and the first 1,000 characters of up to 128 eligible chunks to that endpoint before pack budgeting. Eligible means what the question may show. In an ordinary question that includes your own private passages, such as `rules/user.md` and private roots. Only `--shared` limits them to shared roots. If private text must stay on this machine, use `--shared` or a model server on this machine. Excluded files, other people's private roots and passages that look like secrets are never sent. Candidates include passages that share no word with the question. An endpoint outside this machine, such as a model server on your network, works and prints a warning. Check the audience and endpoint first. `WAYSLATE_EMBED_MODEL` selects the model and `WAYSLATE_EMBED_API_KEY` supplies optional credentials. Vectors are kept in the index by content, so later questions send only new text and the question. All requests for one question share a five-second limit. When it passes or a request fails, word search answers alone and a warning says so. `--tokens N` sets the pack budget to four times N bytes, overriding `--budget` regardless of ranking method.
