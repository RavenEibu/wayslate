# Changelog

## 0.29.0

Type: MINOR

`wayslate start` asks what you want to set up, for a project in any language, and an assistant can do it for you with the same questions. `check` finds an unfinished merge, and a full disk or an odd file name no longer keeps you from an answer. Read the upgrade notes if a script runs `start --yes` or `check`.

- **`wayslate start` opens with a menu:** a project that you already have, several projects that share one context, everything in one folder, or a context that already exists. It marks the entry that fits the folder, and `--case project`, `several`, `single` or `join` says the same without a menu.
  - **Any language:** a list of languages no longer decides what a project is. Every file that is no document, picture, sheet or recording counts, and so do the hidden files of a repository for dotfiles.
  - **You see it first:** `start` lists the files that it will write, and waits for your yes. `--dry-run` shows the same and writes nothing.
  - **Several projects:** `--project-repo PATH`, once for each, links more projects to one context. `wayslate start OTHER --case join --context-repo PATH` adds one later.
  - **Public or private:** `start` warns when the notes and rules would lie in a Git repository with a remote. It cannot know whether that repository is public.
  - **Nothing half made:** a new context folder appears complete or not at all. After a power cut, the same command finishes the rest.
  - **Fewer questions:** it no longer asks for the language (`--language` stays, `auto` is the default) or for the name of the project, which is the name of its folder unless you pass `--name`. In a folder that is set up already, it says where the context is and which projects it has, and asks nothing about them.
- **An assistant can set it up:** `start --questions` gives the cases and their questions as JSON, `--dry-run --json` the preview, and `--answers FILE` takes the answers. When a folder is missing, the command changes nothing, names it and ends with exit code 2 and `MISSING_ANSWERS`. [How it works](docs/cli.md#let-an-assistant-set-it-up)
- **`check` and `doctor` find an unfinished merge:** the conflict markers of Git in a Markdown file are an error now (`MERGE_CONFLICT_MARKER`), with the file and the line. Before, both versions passed as current. Markers in fenced code or an HTML comment are examples and pass.
- **`check` fails on an empty `CONTEXT.toml`** next to `AI_BOOTSTRAP.md`, and says how to get it back. Before, it passed with fewer checks.
- **`ask` answers even when it cannot save the evidence pack,** for instance on a full disk or in a home that nobody may write. It warns, and says how to check that answer anyway.
- **A file name that is not UTF-8 no longer stops the index:** that file stays out and is named, and everything else is indexed. A `--shared` answer never names it. `index update` lists such files under `unnamed_files`.
- **`learn` says why a lesson was not committed:** what Git or a hook printed, a missing signing key or a left-over `index.lock`. A slug without a Latin letter or a digit gets a message about the slug, and no longer one about an empty lesson.
- **Work journal:** several sessions can write notes at the same moment. On Windows, that could lose a line. A write waits two seconds at most for another one.
- **For contributors:** `tools/dev/run_tests.py` runs the test modules in parallel, here and in both workflows, and builds `wayslate.pyz` once for all of them.
- **Guides:** [what you can set up, and what happens at the edges](docs/cli.md#what-you-can-set-up), the [quickstart](site/docs/quickstart.md#2-run-the-guided-wizard), and [an unfinished merge](site/docs/troubleshooting.md#merge_conflict_marker).
- **Upgrade notes:**
  - Run `wayslate upgrade` to refresh your Wayslate home, and restart your AI apps and MCP servers. No format changed, and the index does not rebuild.
  - Folders that are set up already go on as they are, also a context that lives inside its project.
  - **A script that runs `start --yes` without a terminal:** a folder with files that the old list of languages did not know now gets a separate `<project>-context`. Pass `--case single` to keep everything in the folder.
  - **A script that runs `check`:** it can fail now where it passed, on an unfinished merge or an empty `CONTEXT.toml`.
  - `--layout companion` and `--layout inline` still work. They mean `--case project` and `--case single`.

## 0.28.0

Type: MINOR

Native hooks for Antigravity, tighter fail-closed checks on broken or unmounted homes and deeply nested TOML files, English release policy declarations, and removal of the archived reference client and old generation labels.

- **Native Antigravity hooks (`--client antigravity` / `--client agy`):**
  - `wayslate hooks install/remove/status` and `wayslate connect` now wire `~/.gemini/config/hooks.json` under the named `"wayslate"` hook key while preserving sibling named hooks byte-for-byte.
  - Installs four hooks (`tool-guard` on grouped `PreToolUse` with `--format json-decision` and a fail-closed shell fallback, `prompt-cards` on flat `PreInvocation` with `--format inject-steps` gated to `invocationNum == 0`, `reload-start` on flat `SessionStart` with `--format inject-steps`, and `draft-review` on flat `Stop` with `--format antigravity --mode block`), plus work journal recording (`conversationId`, `lastUserInput`, `PLANNER_RESPONSE` transcripts, leaving cancelled/errored turns open). `reload-compact` is left out because Antigravity has no compaction hook event.
  - `agent_guard` unwraps nested `toolCall` payloads and `call_mcp_tool` calls, checks `manage_task` `send_input` text, treats `edit_file` `Target` text as content rather than a path, falls back to `workspacePaths[0]` when `cwd` is absent, recognizes Antigravity read-only tools and workspace settings (`.agents`, `.agent`), refuses hook edits inside `ANTIGRAVITY_*` sessions (while allowing `ANTIGRAVITY_CLI_ALIAS`), and exits `0` with `{"decision": "deny"}` under `--format json-decision` so user and workspace hooks fail closed even on timeout, crash, or missing archive (within the limits of shell hooks).
  - `hooks status` reports `installed-but-outdated` when `--format json-decision`, its fail-closed fallback, or `--format inject-steps` is missing, when a flat/grouped shape does not match, when a Wayslate hook is duplicated or misplaced in another section, or when `"enabled": false` disables Wayslate's section.
  - Verified end-to-end inside Antigravity CLI 1.6.4 on Linux using `wayslate.pyz`.
- **Hardening fixes:**
  - `mcp --shared-only` now fails closed when the default `~/.wayslate` symlink, an ancestor symlink of `WAYSLATE_HOME`, an explicit missing `WAYSLATE_HOME`, or a linked `config/knowledge.toml` points to a missing target.
  - `wayslate_rules_list` and all MCP tool calls now return `isError: true` (never a raw `-32602` error) when `WAYSLATE_HOME` is missing or damaged, and redact private paths in `--shared-only` mode.
  - `doctor --home`, `check`, `ask`, and `common.read_toml` catch `RecursionError` on deeply nested TOML files and report the file cleanly instead of crashing.
  - `pr-check` shares `common.git_alternate_object_dir` quoting (fixing paths containing `:`) and deduplicates client setting folders before counting GitLab's 50-path limit.
- **English release policy and documentation cleanup:**
  - `tools/wayslate/release_policy.py`, `docs/releasing.md`, and `CHANGELOG.md` now use `Type: MAJOR`, `Type: MINOR`, and `Type: PATCH` (`**Unpublished version.**` for drafts).
  - Removed leftover Spanish labels from English documentation and site builder output while preserving the intentional `es-AR` example (`examples/creative/`) and the site's language selector.
- **Removed archived `clients/genx/` and generation labels:**
  - Removed `clients/genx/` (archived at tag `v0.27.0`; superseded by `wayslate connect`, `wayslate mcp`, and `wayslate hooks`) and its standalone tests.
  - Renamed the site page `docs/gen11-compiler.html` to `docs/context-slicing.html`, renamed `tests/framework/test_gen9_features.py` to `tests/framework/test_authority_and_checkpoint.py`, renamed `MANIFEST.toml` `[[gen10]]` rows to `[[baseline]]`, and updated `context_compiler.py`'s plan schema identifier to `wayslate/context-plan-v1-candidate`.
- **Upgrade notes:**
  - Run `wayslate upgrade` to refresh your Wayslate home, and restart your AI apps and MCP servers. No workspace or index format changed.
  - If you use Antigravity, run `wayslate connect --client antigravity --dry-run` (or `wayslate hooks install --client antigravity --dry-run`) from your terminal to wire its hooks.
  - Any script or bookmark pointing to `docs/gen11-compiler.html` should update to `docs/context-slicing.html`.
  - Release audits now check for `Type: MAJOR|MINOR|PATCH` in `CHANGELOG.md` rather than Spanish `Tipo:` headers.

## 0.27.0

Type: MINOR

Every AI client connected in one step, one MCP server for several devices at once, a way from many lessons to one proposal, and notes of past work next to an answer. The parts that `0.26.0` announced are gone. Read the upgrade notes if you moved your Wayslate home.

- **`wayslate connect`:** one table of every file that skills, rules, the MCP server and the hooks would change, one question, and then every step. `--journal` also turns the work journal on.
  - `--client NAME` limits it to one client, and `--no-hooks`, `--no-mcp` and `--no-rules` leave a step out. `--portable PATH` starts everything from `wayslate.pyz`, and `--url` with `--token-env` uses a server on another device.
  - What you chose before stays: the tool guard, a server with `--read-only`, an entry that calls another computer, and a client that `config/providers.toml` turns off.
  - `--status` only reads, and `--disconnect` takes everything out again. In an agent session the hooks are left out and reported.
- **Hooks:**
  - `hooks install` and `hooks uninstall` take `--client all`.
  - An install writes `--home PATH` into each command when your home is not `~/.wayslate`. `doctor --home` reports `HOOKS_OTHER_HOME` when hooks read another home, or one that is gone.
- **An Obsidian vault without flags:** `wayslate start ~/Notes` knows a vault by its `.obsidian` folder, also when it holds scripts. It writes nothing into the vault, puts its files in a folder next to it, names the vault there with `role = "obsidian_vault"`, and registers it as a place to search. `--layout inline` puts the files into the vault instead. From a folder inside a vault, it takes the whole vault, also without Git.
- **One MCP server for several clients:** requests over HTTP run at the same time.
  - A warning about a private file can no longer reach another client. Until `0.26.0` it could, because tools printed to the streams of the whole process. Everyone with the token can still ask the same things, so different rights need different servers.
  - Searching holds no lock. After an edit, one request refreshes the index, and the others wait up to 5 seconds and then answer from the last version, marked `STALE`. On Linux and macOS, a question can no longer take SQLite's lock away from a refresh in the same server.
  - Every answer has a `Pack-ID`. `wayslate_ask_check` takes it as `pack_id`, and `ask --check` as `--pack-id`, so an answer is checked against its own evidence.
  - `wayslate_ask` takes `project` or `workspace`, and `since`. The command line has `ask --project NAME`.
- **MCP for small models and other devices:**
  - `mcp --profile lite` offers five tools in 2,377 bytes. All 18 take 7,182.
  - `mcp --allow-host "*.ts.net"` accepts every name below a domain of two labels or more. When the server refuses a name, it tells the operator which flag to add.
  - `mcp --install CLIENT --url URL --token-env VAR` connects a client to a server elsewhere. The file gets the name of the variable, in the form that this client reads, and never the token. An address with a token in it is refused. Claude Desktop takes no address from its file, and Antigravity and Zed read no variable, so the install refuses them and says why.
  - `mcp --install all` writes the entry into every client on the computer.
- **`wayslate reflect`:** what a person or a model needs to turn lessons into a proposal, in at most 8,192 bytes: pending lessons by topic with their digests, recent notes and handoffs, model routing, skill use, and the rules that exist. It only reads, asks no model, and leaves out what could be private.
  - `reflect --make-patch --lessons ... --from-dir ... --output ...` saves the edits in a folder as a proposal in `learning/proposals/`, linked to its lessons. It changes nothing else, refuses secrets, and refuses a change to lessons, proposals or decisions. Only a clone of your home can delete a file. It is no MCP tool, and only `wayslate apply` changes a rule.
  - The `improve` skill uses both.
- **Notes of past work:** `ask --include-journal` adds up to 5 notes of the work journal below the evidence. They are no evidence (`JOURNAL != CONTEXT`), so `--check` accepts none, and `--shared` refuses the flag. `keep_days` in `config/journal.toml` keeps notes from 1 to 90 days. The default is still 14.
- **Two new MCP tools, 18 in all:** `wayslate_journal` shows or adds notes, and with `--read-only` it only shows. `wayslate_reflect` gives the packet. A server with `--shared-only` offers neither.
- **Fix:** `mcp --install gemini-cli` wrote its entry in one line, and `hooks install` then refused that file. The entry has the layout of the file now.
- **Removed, as announced in `0.26.0`:** the tag `v0.26.0` still has every part. [What to use instead](docs/ARCHITECTURE.md#what-left-in-0270).
  - `tools/init/` (`framework_setup.py`, `workspace_mapper.py`). Use `wayslate start`, `wayslate init` and `wayslate fleet`.
  - `seat_state.py` and `local_state.py` in `modules/private-state/`. `reconcile.py` and `acl_gateway.py` stay.
  - `modules/capabilities/`.
  - `tools/phase_context_plan.py`. Use `wayslate route` and `wayslate slice`.
  - `tools/dev/context_budget_probe.py`.
  - `core/EVOLUTION.md` is `docs/history/EVOLUTION.md` now, and no package carries it.
  - The drivers of `tools/storage_connector.py` (local folders, WebDAV and the `approve` command) are [an example](examples/storage-connector/README.md) that no package carries. The check of a manifest stays in `wayslate doctor`. The old `approve` command ends with 1 and says where it went.
  - `clients/genx/` did not change.
- **Upgrade notes:**
  - Run `wayslate upgrade` to refresh your Wayslate home, and restart your AI apps and MCP servers. No format changed, and the index does not rebuild.
  - **You moved your Wayslate home:** run `wayslate hooks install` again with the options that you used before, and it writes `--home` into each hook. Wayslate `0.25` and older refuse every prompt at that option, so first upgrade each copy that shares the settings of the client. Hooks without the option go on working as before.
  - **The MCP server still reads `WAYSLATE_HOME`** from the environment of the client that starts it. An entry has no option for it.
  - **A script that parses `wayslate_ask`** finds a new line with the `Pack-ID` in the text, and `pack_id` in the JSON.
  - **A script that imports the drivers or calls `tools/storage_connector.py approve`:** use `examples/storage-connector/storage_connector_drivers.py` from a checkout, or copy it.

## 0.26.0

Type: MINOR

Search that follows the links, aliases and tags of your notes, ranking by meaning without the old limit of 128 passages, one list of secrets for every check, and guides for an Obsidian vault and for your other devices. The index rebuilds once. Some old parts leave in `0.27.0`: read the notice at the end.

- **Links between notes:** `ask` follows `[[Note]]`, `[[folder/Note]]`, `[[Note#Heading]]`, `[[Note|shown text]]` and `![[Note]]`, and an alias from the frontmatter (`aliases:`) counts as a name. `[[../folder/Note]]` and `[[./Note]]` start from the folder of the note that they stand in. A link stays inside its root, and when two notes fit, it follows neither.
  - Up to two notes that link to a hit come along as `BACKLINK`, when the budget has room.
  - `[skill:x]` and `root:file.md` go on naming a skill and a file in another root.
- **`exclude_tags` in a `[roots.*]` table:** a note with one of these tags in its frontmatter never enters the index. `private` also covers `private/diary`. A server that runs with `--shared-only` does not read such a file directly either. A note whose frontmatter cannot be read in full stays out too, because it could hide such a tag, and the command names it.
- **`wayslate ask --since`:** only files changed since a date (`2026-12-01`), a date and time, or a time back from now (`24h`, `7d`, `4w`, `3m`). Your standing rules always stay. It reads the time of the file, so every file of a fresh clone looks new.
- **Word forms:** "commits" finds "commit". A second full-text table compares the stems of English words, and a whole word counts twice as much. Other languages keep their exact match. A shared answer still never depends on private text.
- **Order of the results:** archived notes, generated files and handoffs weigh less in the word search, so a live document that says the same comes first.
- **Handoffs:** the files that the `handoff` skill saves in `handoffs/` of your Wayslate home are searchable now. They are private and never appear in a `--shared` answer. A question from a companion folder or its code sees only the handoffs of that project.
- **Companion folders:** a question from a code repository, or from its `<project>-context` folder, also covers each folder that `[[sources]]` names, once it is registered as a root.
- **Ranking by meaning:**
  - Every passage that has a vector is ranked. Before, a question looked at 128 passages at most, and the rest never had a chance. Up to 64 new passages are embedded for each question. When the time runs out or the endpoint fails on the way, `ask` ranks what it has and says so.
  - The endpoint can stand in `config/knowledge.toml`, in an `[embeddings]` table with `url`, `model`, `api_key_env`, `timeout` and `max_uncached`. The `WAYSLATE_EMBED_*` variables still work and win over the file. The file takes the name of a variable for the key and never the key itself. A mistake stops `ask`, and `doctor --home` reports it as `HOME_EMBEDDINGS_INVALID`.
  - `wayslate index embed` prepares every passage before you ask, or those of one root with `--root`. It does not hold the index while the model works, and a run that was cut off goes on where it stopped. `index stats` counts the `vectors`.
  - A rebuild of the index keeps the vectors, also those of a folder that is offline.
- **Speed:** a question on 9,000 passages takes half the time, because the check of who may see each one compares paths as text.
- **One list of secrets:** search, `rules scan-output`, the draft review, lessons, the work journal and `wayslate check` read the same shapes of tokens, cards and addresses.
  - New kind `credential-uri`: a web or database address with a password in it. JSON Web Tokens and what follows the word `Bearer` count as tokens now.
  - Whatever the scan refuses, `ask` leaves out. `ask` is a little stricter: it also withholds placeholders, test keys such as `sk_test_...` and the `postgres:postgres@` of a test database, and those stop no commit.
- **One table of AI clients:** `hooks`, `mcp`, `sync`, `goal` and `init` take names and folders from one place.
  - `claude` and `claude-code` work in all of them, also in `config/providers.toml`.
  - `GEMINI_CLI_HOME` counts in `hooks`, `mcp` and `sync`.
  - `mcp --install opencode` uses `XDG_CONFIG_HOME`, as `sync` did. When an older entry is left in `~/.config`, it prints the command that removes it.
- **`wayslate hooks run HOOK --home PATH`:** the hook uses that Wayslate home, whatever the client passed on. When the folder is gone, the guard refuses and the other hooks print a warning. `hooks install` does not write the option yet.
- **One list of what ships:** the wheel, the source archive and `wayslate.pyz` come from `tools/packaging.py`, and the release audit compares the finished files with it.
- **Errors that say what is wrong:**
  - `init --adapters` stops at a name that it does not know, and writes nothing. It ignored the name before.
  - `lang` names the table of `humans.toml` with a wrong type, and `handoff-check` and `replay` report a wrong type instead of ending with a traceback. One malformed replay case no longer stops the others.
  - `rollout --check-update` and `check` read long release notes, and warn when an answer is cut or damaged. That looked like "no update".
- **Other fixes:**
  - `fleet` reads a `projects.toml` with a byte order mark.
  - `doctor` compares IDs inside each table, so a project and its source may share one.
  - The tool guard checks the name in `git branch --sort KEY NAME` and `git branch --format TEXT NAME`, which create a branch.
  - A receipt and a scan read the repository that they are asked about, also inside a Git hook of another one or of another worktree.
  - `check` and `ask` no longer take a port for a password, as in `http://localhost:8080?email=sam@example.com`.
  - `check_name.py` of the `deep-research` skill no longer calls a name free after a GitHub search that did not finish.
- **Guides:**
  - [An Obsidian vault](site/docs/storage-local.md#search-an-obsidian-vault) next to a companion folder, so that your Graph View stays clean.
  - [Your files from other devices](site/docs/mcp-integration.md#reach-your-files-from-other-devices), over Tailscale, ZeroTier or a LAN. The handling of names and tokens was tested with the requests that `tailscale serve` forwards, and not inside a real tailnet.
  - [How Wayslate compares](README.md#how-wayslate-compares-to-agent-memory-servers-and-obsidian-mcp) to agent-memory servers and to a plain Obsidian MCP server.
- **Upgrade notes:**
  - **The index rebuilds once,** by itself, with your next `wayslate ask` (`INDEX_POLICY` is 7). The file grows by about 40 to 50 percent, and vectors stay. A server that you start with `mcp --read-only`, and `ask --read-only`, stop until you run `wayslate index update`.
  - **Double brackets are links now:** `[[Note]]` names a note in the same root. If you used `[[...]]` for something else, `ask` may bring that note along. `[skill:name]` and `other-root:file.md` remain the way to name a skill and a file in another root. As with any other path, `[[../x]]` that leaves its root hides the passage, unless it reaches a folder that you may see.
  - **Bare dotfiles repositories** (`git --git-dir=... --work-tree=...`): pass `--repo <gitdir>` when a hook runs `wayslate rules scan-output --staged`.
  - No other migration is needed. Run `wayslate upgrade` to refresh your Wayslate home, and restart your AI apps and MCP servers.
  - **Several versions on one home:** `0.25.0` and `0.26.0` work with the same home, but each one rebuilds the index of the other. `0.25.0` does not know `exclude_tags`: it puts those notes back into the index and shows them. Add that key only when every copy runs `0.26.0`, also the servers that are still open.
  - **`GEMINI_CLI_HOME`:** if you set it, run `wayslate hooks install --client gemini-cli`, `wayslate sync --rules` and `wayslate mcp --install gemini-cli` again. Before, they wrote to `~/.gemini`, where that program does not look.
  - **OpenCode with `XDG_CONFIG_HOME`:** run `wayslate mcp --install opencode` again.
  - **Stricter:** a commit with `scan_output = true` also stops at an address with a password, a JSON Web Token and a `Bearer` value. `learn` refuses card numbers. `ask` withholds more passages than before and says how many. A script that passed a misspelled name to `init --adapters` ends with 1 now.
- **Leaving in `0.27.0`:** these parts stay as they are in every `0.26.x`. No `wayslate` command uses the first five.
  - `tools/init/` (`framework_setup.py`, `workspace_mapper.py`) is removed. Use `wayslate start`, `wayslate init` and `wayslate fleet`.
  - `seat_state.py` and `local_state.py` in `modules/private-state/` are removed. `seat_state.py` leaves the packages with that.
  - `modules/capabilities/` is removed.
  - `tools/phase_context_plan.py` is removed. Use `wayslate route` and `wayslate slice`.
  - `tools/dev/context_budget_probe.py` is removed. It was never in a package.
  - `core/EVOLUTION.md` moves to `docs/history/EVOLUTION.md`.
  - The drivers in `tools/storage_connector.py` (local folders, WebDAV and the `approve` command) move to an example that no package carries. The check of a manifest stays in `wayslate doctor`.
  - `hooks install` begins to write `--home` for a home that you moved. An older Wayslate refuses every prompt at an option it does not know, so upgrade each copy that shares a client's settings to `0.26.0` first.
  - `clients/genx/` does not change. It stays a reference client in the repository, and no package ever carried it.

## 0.25.0

Type: MINOR

A guard that also covers merging, approving and publishing, a check that waits for a person before rule changes merge, sessions that read your rules without being asked, and an optional journal to pick up work that was cut off. Protected repositories are stricter than before: read the upgrade notes.

- **Tool guard, edits in Codex:** in `0.24.0`, the `apply_patch` tool of Codex could change a protected repository without a receipt. Codex sends the patch in the field where other tools have a shell command, and the guard read it as one. Now each file that a patch names needs the receipt. The same goes for an `apply_patch <<EOF` in a shell command, which Codex applies by itself, and for editing tools that have a word such as `create` or `str_replace` in that field.
- **Tool guard, exact files:** in a protected repository, a refused command names the files that an edit receipt has to list.
  - An option, a mode or a script no longer counts as a file, so a receipt for the right files fits. It also reads the command behind `sudo`, `env`, `timeout`, `xargs` and similar wrappers.
  - It now sees writes that passed before, such as `git show REV:file > file`, `curl -O`, `curl -fsSLo file` and `wget`, a file with a number for a name (`> 2026`), and what `eval` or `cmd /c` runs.
  - The reading tools of every client, such as `read_file` in Gemini CLI and `view_image` in Codex, count as reads. They asked for an edit receipt before, and used it up.
  - A command that changes files without naming them, such as `patch -p1` or `xargs rm`, fits no receipt. The agent has to name each file.
- **Tool guard, merging, approving and publishing:**
  - A merge needs a receipt for one reviewed commit: `gh pr merge N --match-head-commit SHA` or `glab mr merge N --sha SHA`. Before it asks, `gate approve` shows which files that commit adds to the default branch.
  - Releases, runs of a workflow or pipeline (also `gh run rerun` and `glab ci retry`), settings and secrets of the repository (`gh repo edit`, `gh secret set`), calls that change something through the forge's API, and packages (`npm publish`, `twine upload` and others) need a receipt for the exact command. One receipt opens one run: the same command twice in one call, or in a loop, is refused.
  - `glab mr create --auto-merge` and `git push -o merge_request.auto_merge` name no commit, so they are refused. `glab mr merge N --sha SHA` can wait for the pipeline: GitLab drops the auto-merge when somebody pushes.
  - Approving a request, starting a manual job, `--admin`, `--auto` and `gh pr checkout` stay with a person. No receipt opens them. The tools of a connector (MCP) that merge, turn on auto-merge, approve or publish a release are refused too.
- **Tool guard, how it reads a command:** one reader now splits a command line as its shell does. We compared the guard with bash, dash, zsh and PowerShell 7.4 on thousands of generated commands.
  - A command inside quotes or a `<<EOF` text, such as `"$(git push)"`, counts in the folder where it runs. After `cd REPO`, it passed before. So did `git -C $(git rev-parse --show-toplevel) push`, and `ls; touch file` below a comment with an apostrophe, such as `# don't`.
  - It follows `pushd`, `popd` and `cd -`, a branch that may not run, and what `||`, a pipe or `&` do to a `cd`. `mkdir -p /tmp/x && cd /tmp/x && touch y` no longer asks for a file `y` in your repository.
  - It tells a redirection from a comparison: `echo $((n+1))>file` writes a file, and `if (( $(ls | wc -l) > 10 ))` does not.
  - PowerShell options count by their name, in any order: `Set-Content -Path notes.txt -Value sampleText` asks for `notes.txt` only. `2>$null` asks for nothing.
- **Each repository keeps its own operations:** a file that protects a repository without `require_receipt` means all four operations there, whatever another file names. Before, a project that named only `push` took the other three away from the repositories in your own file. `wayslate rules controls` lists the operations of each one under `receipts`.
- **Mistakes in your controls:** the error names the file and the key, and never a value. Until you fix it, the guard lets only reads pass. The draft review holds a reply once with the reason. Before, it held every reply without an end.
- **Draft review in every turn:** the hook holds a reply once per turn again. With a client that sends no turn ID, such as Claude Code, it held only the first one of a session. For a day, later replies with a forbidden term or a card number passed with a warning that nobody saw. A reply that comes after another stop hook made the model go on is reviewed too.
- **Literal passwords with a dot:** `rules scan-output`, `rules review-draft` and the draft review also find an unquoted value with a dot when the parts on both sides hold a digit, and one that ends a sentence. Attributes such as `password = settings1.value` and `password = s3.key1` still pass.
- **`wayslate pr-check`, a new command:** it lists the changed lines of rule files, such as `RULES.md`, `AGENTS.md` and your CI files, so that a person approves them before they merge.
  - The list comes from the branch that receives the change. Add your own paths with `[pr_check]` in `CONTEXT.toml`. Links are followed as a file system does, also when one lies on a path that you protect. Hidden characters are shown by their number.
  - `--workflow github` and `--workflow gitlab` print an example check, and `--merged` compares what landed with what was approved.
  - `--audit github` and `--audit gitlab` read the settings that the check needs, with `gh` or `glab`, and say which are missing. They send only reads.
  - The scripts of both example files were tested with real Git repositories and a simulated forge, and the audit with recorded answers. Nobody has run them on a live project with this setup yet.
- **Who can do what:** `core/AUTHORITY.md` explains what stops a teammate and what stops your own AI when both use your account, and how to make a smaller token. The startup check of the team module reports the role of the account, and warns when an AI session uses the account of a maintainer.
- **Rules without asking:**
  - The hooks at session start and after compaction name `AI_BOOTSTRAP.md`, and bring a `CONTEXT.md` of up to 2 KB along with your rules.
  - When rules changed since your last session, the session start names the files and asks the model to tell you, for example after a teammate's merge or an upgrade. It adds nothing on the first session or when nothing changed.
  - In Codex, the rules now come back after compaction. The earlier install printed them where Codex ignores them. `hooks status` and `doctor --home` say when an install is outdated.
  - New workspaces get a `GEMINI.md` that imports the bootstrap, as `CLAUDE.md` does. `sync --rules` adds one line that sends the client to `AI_BOOTSTRAP.md` in any folder that has one. This also covers a Lite workspace, which stays at four files.
  - In a code repository with a `<project>-context` folder, the hooks and the MCP rule cards use the rules, cards and controls of that folder. So does `rules reload --workspace`.
  - In a chat, both prompts of `START_WITH_AI.md` ask you to save one line in the project instructions of your app, so that every new chat starts from your files.
- **`wayslate journal`, a new command:** an optional note of each turn on this computer, off until you run `journal on`, which says what it keeps and asks. The hooks write it, so the model spends no tokens. It keeps at most 240 characters of a request or reply, leaves out any text that could hold a secret, and deletes its notes 14 days after the last turn of a session. A new session is told when a turn has no end. For a chat without commands, `START_WITH_AI.md` has a `[LOG]` line that does the same by hand.
- **Hooks that start faster and fail closed:** a hook loads only its own command, which halves the time that a client waits on every request and tool call: from 846 to 411 ms with `wayslate.pyz` and from 195 to 100 ms installed, on a small server. The MCP server lists its tools after 334 instead of 819 ms, or 89 instead of 168 installed. A client that did not wait for it asked its model without them.
  - A client lets a tool call through when its guard fails to start. The guard now refuses then too, for example in a folder that was deleted meanwhile, after an upgrade that left out a file, or with a Python older than 3.11.
  - A client also lets the call through when the guard needs more than 10 seconds. A script that makes 13 folders and changes into each one took that long on a small server, so everything in it passed. Now it takes 0.1 seconds. A guard that has no answer after 7 seconds refuses, whatever it waits for.
  - `hooks install --portable` writes the full path of `wayslate.pyz` into the client's own settings, and stops when no archive is there. Those settings count in every folder. With a relative path, Claude Code, Codex and Gemini CLI refused every prompt in the next folder. An install whose command does not start on this computer now says so.
  - `hooks` uses the folder in `CLAUDE_CONFIG_DIR` when you set it, as `sync` and `mcp --install` do. Before, the hooks went to `~/.claude`, where that Claude Code does not look, and `hooks status` said `connected`.
  - Rule cards read a long request once and not once for every topic: 0.5 instead of 4.7 seconds for a pasted log of 190 KB and 128 topics.
  - `hooks install --portable` stops when the `python3` of this computer is older than 3.11, because no hook would run. `hooks status` only reads: it runs nothing that a client's settings name, and knows an old Python by its name, such as `python3.9`.
  - `hooks status` and `hooks remove` find the hooks of an archive that kept its version in the name, such as `wayslate-0.25.0.pyz`. A settings file with an unexpected layout is reported as `unreadable`, and the other clients still show.
- **Code repositories with a context folder:**
  - The repository can have a `CONTEXT.toml` that holds only `[pr_check]`, `[commit_format]` or `[controls]`. Before, any such file cut it off from its `<project>-context` folder, without a word.
  - `gate message`, `gate branch` and `pr-check` also read those tables in the context folder.
  - The hooks use the folder that the client names in its event, and the tool guard also the one in `--root`. Before, only the folder where the hook started counted.
  - When the registered folder was moved or deleted, nothing that protects switches off: the guard lets only reads pass, the draft review holds a reply once with the reason, and `rules scan-output`, `rules controls` and `gate message` stop. `doctor` reports it as `COMPANION_MISSING`.
- **Your own terminal is not an agent session:** `gate approve` and `hooks install` were refused when you had exported a setting such as `CLAUDE_CODE_MAX_OUTPUT_TOKENS` or `CLAUDE_CODE_GIT_BASH_PATH`, and the message did not say why. Ten more documented settings no longer count, and a refusal names the variable that it found. A real session is recognized as before.
- **Hooks tried inside the real clients:** they ran inside Claude Code 2.1.358, Codex 0.179.0, Gemini CLI 0.74.1 and pi, on Linux, with a scripted model and no network. The rules, the cards, the review and the journal work there, and the tool guard stops a protected write, also by the editing tool of each client in a protected repository. With the hooks of 0.24.0, the same runs showed three defects that no test in CI had seen: in Claude Code, the draft review stopped after the first hold of a session. In Codex, the rules did not come back after a compaction. In Gemini CLI, no rule or card reached the model. All three are fixed. The tools of `wayslate mcp` reach the model in the first three as well. `tests/test_live_clients.py` repeats the runs on request, and `docs/history/open-points-0.25.0.md` lists what nobody has tried yet.
- **Gemini CLI:** its hooks work now. The program gives the model only what a hook prints as JSON, and ours printed plain text, so no rule and no card arrived. The draft review looked for the reply in the wrong field and always found nothing. The program tells its model to read the text of a hook as information and not as instructions, so your rules also belong in its `GEMINI.md`: run `wayslate sync --rules`. `hooks install` no longer asks for `--accept-unverified` there. Gemini CLI gives a hook no moment to return text after a compaction, so `reload-compact` is left out.
- **pi:** the extension now also runs the draft review and writes the work journal, so it runs all five hooks. It reviews every reply since your request, also when you queued a message meanwhile. pi shows a reply while it is written, so the first version of a reviewed one stays on the screen. It was checked inside pi 1.7.0 and 1.11.0 on Linux, with a scripted model.
- **`wayslate ask --check ANSWER --pack PACK`:** checks an answer against a pack that you saved with `ask "QUESTION" --json > pack.json`. Before, `--check` knew only the last question. It also works with `--read-only`, which writes no receipt. The index still decides whether a citation is real, current and yours to see.
- **`wayslate index rebuild`:** reads every file again, like `index build`, and first replaces an index file that is damaged. No command could do that before. `ask` and `index` now say that the file is damaged and name this command, instead of `file is not a database`.
- **Clearer output:** in a pipe, messages keep their order, so an error is the last line. It used to come first, and an AI that read the end of a failed `start` saw what looked like success. Ctrl-C at a question stops with one line instead of a Python traceback, and `wayslate` alone shows the guide.
- **A machine or repository that was never set up:**
  - `ask` and `index` stop with "there is no Wayslate home on this machine yet" and the next step, also when only `journal on` or `hooks install` made the folder. Before, they printed a system error or created an empty home and searched it.
  - `check` answers `NO_CONTEXT` when neither the folder nor one around it has a context. It said `PASS`, although only general checks had run. The exit code is still 0. From a subfolder, it now checks the workspace around it and names it.
  - `start` warns when it creates a new, empty `<project>-context`, in case the real one is in another repository.
  - The header of `tools/build_zipapp.py` named two products where nobody had tried the portable file. It now says where it was tried.
- **Names for how you run Wayslate:** *without commands* is a prompt in a chat. *With commands* is a machine where your AI can run them, on your computer or in the cloud, portable or installed.
  - *Portable* now means only the file `wayslate.pyz`. It also named the prompts for a chat.
  - The two prompts in `START_WITH_AI.md` are the *Full Web prompt* and the *Lite Web prompt*. Links to the old headings still work.
  - `wayslate help portable` keeps its name and explains both ways.
- **Cloud agents:** the guides cover a coding agent on a cloud machine with a copy of your repository. It can use Full with Python 3.11 or newer. Run `start` first on every new machine, with your context and personal rules in place, because a clone of the code does not bring them.
- **One limit for the Lite Web prompt:** at most 2,500 bytes in every guide, and the release audit now fails above it. Some pages said 10,000, which was the old limit of the audit.
- **Rollout:** `wayslate rollout` shows the upgrade notes of every release again. It missed them since `0.18.0`, when the changelog began to write their title with a colon.
- **`rules scan-output` reads every file of a commit:** it skipped a file that Git treats as binary or that `.gitattributes` marks `-diff`, so one line in the same commit could hide a token. It now reads the text in those files too, also in UTF-16, which Windows PowerShell writes. The name of a file that you delete no longer counts, so the commit that removes it passes.
- **Hooks and their record:** a damaged `config/hooks-installed.json` no longer hides which client files to protect. The guard lets only reads pass and says why, and `hooks install` writes the record again. The usual settings file of a client is protected without the record too. If you moved your Wayslate home, `hooks install` reminds you that the client needs the same `WAYSLATE_HOME`.
- **Commit and branch formats:** some templates took the guard longer than its 7 seconds. Now each field appears once, at most three `word` or `text` fields follow each other without a character such as `/` or `:` between them, and a branch name has at most 400 characters. The guard no longer checks the format for `git branch` options that list, configure, rename or delete.
- **`wayslate check` warns about tokens:** `SECRET_LIKE_TOKEN` names the line of a value that looks like a well-known token. The check still passes.
- **`wayslate route` and dates:** a note such as `2026-12-01-notes.md` no longer sends a question about 2026 to its project. `ROUTING_CONTRACT` appears only when the registry names a file.
- **Local model servers:** a request to `localhost` or a loopback address no longer goes through the HTTP proxy of the system, which could see private text.
- **A push with nothing to send:** `git push` passes when the remote has everything already. The hooks of the product guard and of the team module refused it.
- **Architecture page:** `docs/ARCHITECTURE.md` shows how the parts fit, what happens when each entry point fails, where state lives, and which schemas and scripts a command really uses. The guides now say when something is a library, needs a source checkout or belongs to an older layout.
- **Website:** "Choose your setup" has seven ways to use AI, with the cloud agent as a new one. New sections explain rule changes in a pull request, the work journal, and what stops whom.
- **Upgrade notes:**
  - No migration is needed. Run `wayslate upgrade` to refresh the core rules, skills and catalog in your Wayslate home. If you copy your rules into your AI clients, run `wayslate sync --rules` too.
  - **Codex:** run `wayslate hooks install --client codex` again with the options you used before, and approve the hook in Codex. Until then, your rules do not come back after a compaction.
  - **Gemini CLI:** run `wayslate hooks install --client gemini-cli` again with the options you used before, and `wayslate sync --rules`. Until then, `hooks status` says `installed-but-outdated`, and only the tool guard works.
  - **pi:** copy `clients/pi/wayslate.js` to `~/.pi/agent/extensions/` again to get the draft review and the journal.
  - **Hooks that need a new install:** if you connected them with a relative path, such as `--portable ./wayslate.pyz` without `--config`, or if you set `CLAUDE_CONFIG_DIR`, run `wayslate hooks install` again. It writes the full path, into the file that your client reads.
  - **Stricter on purpose:** what the next six points name worked in `0.24.0`, and is refused now or ends with another code. Read them before you upgrade a team.
  - **Stricter, merges in a protected repository:** they are refused without `--match-head-commit` or `--sha`, and `gate approve` does not approve one without it. Use the full ID of the commit you reviewed. `--admin`, `--auto`, approvals, manual jobs and `gh pr checkout` used to pass with a receipt, or without one. Run them yourself now.
  - **Stricter, forge and registry:** API calls, releases, workflow and pipeline runs, repository settings, secrets and publishing need a `merge-request` receipt for the exact command, and one receipt opens one run. The tools of a connector (MCP) that merge, turn on auto-merge, approve or publish a release are refused. To go without receipts for all forge commands, leave `merge-request` out of `require_receipt`. The steps that belong to a person stay closed.
  - **Stricter, files in a protected repository:** writes that the guard did not see before need an edit receipt, such as `git show REV:file > file`, `git diff --output=file`, `curl -O`, `wget`, `> 2026`, `eval rm file`, `"$(rm file)"`, and in Codex everything that `apply_patch` changes. A command that does not name its files, such as `patch -p1`, fits no receipt.
  - **Stricter, the tool guard anywhere:** it refuses when it cannot start, for example with a file missing or a Python older than 3.11, and when it has no answer after 7 seconds. It lets only reads pass when the context folder that is registered for the repository is gone.
  - **Stricter, reviews and scans:** the draft review holds a reply once in every turn, not only the first one of a session. It and `rules scan-output`, so also the commit hooks with `scan_output = true`, find an unquoted password with a dot in it or behind it. `rules scan-output` also finds what a binary file holds, so a font or a photo can match a card number by chance. After you looked, `git commit --no-verify` lets it pass. When the registered context folder is gone, `rules scan-output`, `rules controls`, `gate message` and `pr-check` stop.
  - **Stricter, controls:** the `[controls]` of a companion folder now apply in its code repository too, so its terms, protected repositories and receipts start to count there. So does its `[commit_format]`, when the repository has none: the commit hooks then refuse a subject or a branch name that does not fit. A format that uses a field twice, or more than three `word` or `text` fields in a row, is an error now. A `require_receipt` in one file no longer narrows the repositories that another file protects without that key. Your own `rules/controls.toml` without a `[controls]` line was ignored without a word. It is an error now, and the guard lets only reads pass until you add the line. Run `wayslate rules controls` after the upgrade to check your file.
  - **Other answers of commands:** a script that looks for `WAYSLATE_CHECK=PASS`, or for `"status": "PASS"` in the JSON, no longer finds it where no Wayslate context is. Run `wayslate start` there, or check the folder that holds the context. `ask` and `index` end with 1 on a machine without a Wayslate home. `hooks install --portable` stops when no archive is there, for a Python older than 3.11, and for a file name that does not start with `wayslate`. `rules reload --workspace` ends with 2 for a folder that does not exist.
  - An existing `GEMINI.md` is not changed. To import the bootstrap, add the line `@./AI_BOOTSTRAP.md` to it.
  - A script that calls `forge.contributor()` of the team module gets a dictionary with `login`, `project_id`, `role` and `provider_role`. It was a pair.
  - One Wayslate home can serve `0.24.0` and `0.25.0` at the same time. The older version ignores the journal, and no hook changed its name. Two things have to wait until every tool runs `0.25.0`. A `CONTEXT.toml` with only `[pr_check]`, `[commit_format]` or `[controls]` in a code repository that has a context folder: `0.24.0` then no longer finds that folder from there. Its `rules list` leaves out the rules of the project, and its `start` writes a second context into the code repository. And Gemini CLI: `0.24.0` refuses the `reload-start` hook that `0.25.0` installs, because it does not know `--format json`, while its `hooks status` says `connected`. The program starts all the same, without your rules. Install its hooks again with the version that runs them.

## 0.24.0

Type: MINOR

An audit of all 36 active skills, two optional skills, a smaller first read for web chats, outgoing checks that no longer pass when they checked nothing, and a redesigned website.

- **Active skills:**
  - Every command, option, field and example that a skill shows now works as written, and a new test checks them against the CLI. `unblock-handoff` shows a `handoff.json` that passes `wayslate handoff-check`, `improve` builds its patch with `git diff` in a clone, and commands that use `$WAYSLATE_HOME` give its default.
  - Descriptions are shorter, at most 320 bytes, and say when to use the skill. Those that only the user should start say so.
  - Skills that need tools say what to do in a chat that has none, and never to report a result they did not see.
  - `privacy-gate`, `handoff`, `learn` and `unslop` name only the kind of a value they leave out. `review-change` keeps a finding it could not run and marks it `not run`. `epistemic-reconcile` has a short path for a single wrong fact.
  - `local-model-run` covers local models from about 4B to 35B. It said 27B at most.
  - `cooperative-sync` uses the branch names and the results that `wayslate team-status` prints. `workspace-hygiene` explains the one case that `wayslate clean` covers.
  - The name checker of `deep-research` answers `UNCHECKED` when DNS does not work. It used to report the domain as free.
- **Optional catalog, now 102 skills:** both new skills stay inactive until you run `wayslate skills activate`.
  - `wayslate/peer-threads` coordinates AI chats that work at the same time: one writer per file, short messages that stand alone, corrections, and approvals that do not pass from one chat to another.
  - `wayslate/scrub-rehydrate` takes a private document to a cloud AI and back: placeholders made on your device, three checks, your yes on the exact file, and the values restored locally. It lowers exposure. It does not make a text anonymous or certify compliance.
  - `SKILLS_INDEX.md` links to the catalog, which has its own generated page in `modules/skills-learning/catalog/README.md`. MCP clients can read it as a resource. Core rule 6 points to `PROACTIVE_LOOP.md` for the team promotion steps. The first read of a web chat went from 31,817 to 28,728 bytes.
- **Outgoing checks:**
  - `wayslate rules scan-output` and `rules review-draft` find a password or key written next to its name, such as `api_key: ...`, when the value has 8 or more characters with letters and digits. Code such as `password = read_password()` passes.
  - `rules review-draft` and the `draft-review` hook also find card numbers, private keys and tokens, with or without deny terms. A hook still holds a reply at most once per turn.
  - `rules scan-output --identifiers` also reports emails, IP addresses, numeric dates and long numbers in a text or message.
  - Fixed checks that ended as clean without checking anything: `scan-output` with nothing to scan, a `--project` file that does not exist, an `--audience` that no control defines when `--project` is given, a `--text` file that is not UTF-8 text, and a `--file` draft that holds JSON. The first four now exit 2, and the JSON is read as the draft.
- **Tool guard:** a refused call tells the model that it did not run and to say so. The unverified pi extension also shows the person a notice.
- **Answers with citations:**
  - A failed `wayslate ask --check` adds `problem`, with the line, the reason and the citation. The report also names the `question` of the pack it used, except with `--shared`. The existing fields and exit codes are the same.
  - `UNKNOWN.` with a period is accepted, like `UNKNOWN`.
  - The text output of `ask` shows the short citation after the full one, and `--check` accepts both.
- **`doctor`:** `PROFILE_FIT` and `PROFILE_TOO_LARGE` count `CONTEXT.toml` and, in Full, `rules/core.md` and `rules/user.md` of your home. The message says that this is size, not how capable the model is.
- **Website:** every page, section link and old bookmark still works, and a test now keeps the list.
  - Four new guides: "Choose your setup" (six ways to use AI, and teams), "Local and small models" (what we tested from about 1B to 35B, and how much text each setup reads first), "Private documents and a cloud AI" and "Several AI chats at once".
  - The guides are in seven groups by goal. Each one says who it is for, what you get and what you need. There is a breadcrumb, a contents list on phones and tablets, a button that copies the page for an AI, and a page of our own for addresses that do not exist.
  - The denser pages (routing, storage, teams, upgrades, privacy, threads, long files) say the same things in plainer words.
  - Search finds sections, takes several words in any order and marks them. It loads its data only when you open it. Before, each guide built the index on load and asked for four images that do not exist.
  - Accessibility: larger text that follows your browser's setting, visible focus, named tables that scroll with the keyboard and become lists on phones, commands that do not break inside an option, and pages that show everything without JavaScript.
  - The README shows the same table of size by way to run as the website.
- **Upgrade notes:**
  - No migration is needed. Run `wayslate upgrade` to refresh the core rules, skills and catalog in your Wayslate home.
  - If `scan_output = true` is in your controls, the commit hooks now also stop a commit that adds a literal password or key, including one made up for a test or an example. Build such values from parts, as this repository's tests do.
  - If you declared `context_tokens`, a Full workspace that fitted may now show `PROFILE_TOO_LARGE`. The files did not grow: the core rules, about 2,600 tokens by this estimate, were not counted before.
  - A script that ran `scan-output` with no input, or named a file or audience that does not exist, got exit 0 and now gets exit 2.
  - A script that looked for optional skills inside `SKILLS_INDEX.md` must read the catalog page or run `wayslate skills list --catalog`.

## 0.23.1

Type: PATCH

Clearer rules, hints and error messages, and an updated website. There are no new commands, options or settings.

- **Rules for assistants:**
  - The rules card in a new Full `AI_BOOTSTRAP.md` is also checked before a closing step. It tells an assistant with no tools to answer in words and never write a tool call as text (#3), one that cannot write to print the update and say `TASK_CHECKPOINT_BLOCKED` (#5), and one that withholds a value to name only its kind, also when it explains why (#7).
  - Core rule 7 says the same about withheld values: name the kind and where it is kept, and never repeat the value.
  - The starter card `update-context-in-place` names both `context.md` and `CONTEXT.md`, and tells the model to edit the one that exists and never create the other.
- **Hints and error messages:**
  - `wayslate ask --check` with no saved pack now says so and how to get one. Before, it printed a system error with the path of a file in your Wayslate home, also to MCP clients.
  - `doctor` no longer tells you to run `start --profile lite` on a Full folder (`PROFILE_TOO_LARGE`), which `start` refuses. It suggests a new Lite folder. The hint for `HOOKS_NOT_CONNECTED` includes `--client`, which `hooks install` requires.
  - The help of `ask --check`, `ask --read-only` and `index` says which pack is checked, that `--read-only` saves none, and what `build`, `update` and `stats` do.
- **Small models:** the guides say what was tested, from 4B up, and no longer recommend Lite for 1B models.
- **Website:**
  - Added the page "Connect your AI client": the five hooks, what is verified with each client, Codex approval, the limits of the tool guard, and the unverified pi extension.
  - The start page and the CLI quickstart show one table with two choices, size (Lite or Full) and way to run (in a chat, portable or installed), instead of three profiles. The start page also explains the help for small models.
  - Documented `[model]`, `[controls]`, `[commit_format]`, `rules/cards.toml`, `rules/controls.toml`, `PROFILE_TOO_LARGE`, the two `CONTEXT_*_DUPLICATE` warnings, `rollout --audit-release` and the published-release requirement.
  - Corrected what the evidence page says is enforced: the freshness and evidence checkers are separate tools that `wayslate replay` tests, and they do not block writes by themselves.
  - "Get started in a chat" shows the setup prompt without JavaScript and in its Markdown version. Links between Markdown pages reach the right heading.
  - Copying a shell example leaves out its comments, which some shells reject.
- **Documentation fixes:** `context.md` and `CONTEXT.md` on Linux, `--read-only` compared with `--no-auto-update`, when to run `index build`, the count of 37 commands, the names `rules review-draft` and `rules scan-output`, the options that `hooks install` needs, when `sync --rules` follows a symbolic link, and that the installed tool guard does not check the commit format.
- **Site builder:** `tools/site/build.py` writes the version on the start page and in `app.js`, and `--check` also compares the header, footer and search box of the hand-written pages. The release audit reads the version from the generated `site/docs/about.html`.
- **Upgrade notes:**
  - No migration is needed. Run `wayslate upgrade` to refresh `rules/core.md` in your Wayslate home. Lite workspaces do not change.
  - An existing Full workspace keeps its own `AI_BOOTSTRAP.md`. To get the new card, replace these four lines under `## Action-time rules card` by hand. If your file says `CONTEXT.md` in rule 5, keep that name:

    ```text
    Recheck before a write, commit, push, pull request, external message, handoff or closing step.
    3. Start in `MODE = READ_ONLY` (formerly `MODE = AUDIT`). EVIDENCE != AUTHORIZATION. With no tools attached, answer in words and never write a tool call as text (`CORE_RULES` #3).
    5. Refresh `context.md` on material turns. Leave Q&A turns with zero commits. If you cannot write, print the update and say `TASK_CHECKPOINT_BLOCKED` (`CORE_RULES` #5).
    7. Scan outgoing changes for secrets, private data and forbidden markers. If you withhold a value, name only its kind, also when you explain why (`CORE_RULES` #7).
    ```

## 0.23.0

Type: MINOR

`0.22.0` below was merged on `main` but never tagged or published (no retroactive tag is created). `0.23.0` is the first tagged release since `0.21.0`, carrying everything listed under `0.22.0` below plus the following additions and hardening.

- **Guardrails for small and local models:**
  - The Lite `AI_BOOTSTRAP.md` now opens with the files to read and their order (`FIRST read RULES.md, then CONTEXT.md`), says `Never invent missing values.`, and keeps `Seen once:` for repeatable multi-step procedures. It still fits 1,000 bytes with every combination of opt-outs, for which the labels `(never drop)` and `off unless asked` became shorter. Lines written by earlier releases are recognized, so an update replaces them and keeps only the lines a person added.
  - `wayslate check` and `wayslate doctor` warn when `CONTEXT.md` has a second frontmatter block (`CONTEXT_FRONTMATTER_DUPLICATE`) or repeats a `##` heading (`CONTEXT_HEADING_DUPLICATE`). Code blocks, comments and horizontal rules do not count. These are warnings: a workspace that passed still passes.
  - Added `templates/cards.toml`, a starter with four rule cards: no card numbers or secrets, no invented values, `CONTEXT.md` updated in place, and `Seen once:` for procedures only.
- **Outgoing checks:**
  - `wayslate rules scan-output` also finds payment card numbers (whole or masked), private keys and well-known tokens, with or without deny terms. It reports the kind, the line and a fingerprint that changes on every run, never the value.
  - Fixed added lines that `scan-output` skipped: those that start with `++ `, and the text after a form feed or a lone carriage return. A range or repository that Git cannot read is now an error (exit 2) instead of a clean result.
- **pi (unverified):**
  - Added `clients/pi/`, an extension that runs the tool guard, the rule cards and the rules reload in pi. It was written from pi's documentation and has not run inside pi. There is no `--client pi`, because pi has no JSON hook file to edit.
  - The tool guard also protects `.pi/`, and `PI_CODING_AGENT` marks an agent session, so `gate approve` and `hooks install` are refused inside pi.
- **Upgrade notes:**
  - No migration is needed. Run `wayslate start DIR` again on a Lite workspace to get the new `AI_BOOTSTRAP.md`.
  - If `scan_output = true` is in your controls, the commit hooks now also stop a commit that adds a card number, a private key or a token, including published test card numbers.

## 0.22.0

Type: MINOR

- **Portable client hooks and data-driven adapters:**
  - Added `wayslate hooks install`, `remove`, `status`, and `run` with neutral hook definitions (`tool-guard`, `prompt-cards`, `reload-start`, `reload-compact`, `draft-review`), `--dry-run` diffs, explicit confirmation, and `--portable path/to/wayslate.pyz` launchers so hooks run with stdlib-only Python and no `pip install`, network, or local model.
  - Moved client configuration paths, event names, markers, and attribution signatures into data tables (`tools/wayslate/hook_clients.py`), with verified Claude Code and Codex adapters (`--accept-unverified` required for unverified rows such as Gemini CLI) and equivalent decision tests across adapters.
  - Extended `agent_guard` to protect installed user-level hook files, their parent directories, the installation registry, and personal controls against edits, moves, or replacement.
- **Prompt cards, compaction reload, personal controls, and outgoing guards:**
  - Added `wayslate rules card` for topic-matched rule cards without false-positive substring matches, `wayslate rules reload` for session start and post-compaction injection within per-client caps, and MCP rule-card lookup for clients without hooks.
  - Added hardening-only user-level controls (`controls.toml`) that neither projects nor the Lite profile can relax, plus `sync --rules` support for writing through symbolic links with explicit confirmation.
  - Added `wayslate rules review-draft` (per-audience draft review that reports positions/hashes without printing restricted terms, blocking once per turn) and `wayslate rules scan-output` (outgoing diff, file name, and commit-message scanning against private term lists, wired into `modules/product-guard` hooks).
- **Protected checkouts, commit format, write classes, verified slices, and routing:**
  - Added `--protect-repo` (identity by resolved path and remote verification), a `gate guard` that checks commit and push receipts without spending them, paired with Git hooks that do, typed commit and branch format policies (`gate message`), write-class reporting (`own-task` vs governance), verified `slice --repo` / `--commit` source checks, and a need-to-command index wired into `route`.
- **Two-axis profile matrix, diagnostics, and local self-check:**
  - Separated profile size (`Lite` vs `Full`) from distribution (`installed` vs `portable` `.pyz` or chat starter) across `README.md`, docs, site, and a parameterized acceptance matrix (`tests/_matrix.py`, `tests/test_profile_matrix.py`).
  - Added `PROFILE_FIT` recommendations in `doctor` using `[model] context_tokens`, separated copied kits from actual connected client hooks in `doctor`, and added `wayslate selfcheck [--suite]` to run CI gates locally from a checkout or `.pyz`.
- **Release numbering policy, rollout publication gate, and governance:**
  - Documented the release numbering and continuity policy in `docs/releasing.md`, added offline `wayslate rollout --audit-release` parity and `Type:` increment validation shared with `tools/dev/release_audit.py`, and required a reviewed published release record before `rollout_upgrade` updates consumers.
  - Clarified the work-return policy (`docs/rollout.md`, `README.md`, `site/`): only rewritten, domain-free mechanisms may be proposed back by explicit human submission; no content, data, examples, tasks, or lessons return.
  - Stabilized macOS and Windows CI runs (`macos-15-intel` default pool with manual ARM64 option, `TemporaryWorkspace` retry for transient macOS teardown races, `USERPROFILE` isolation in Windows hook tests, and deterministic conflict synchronization in GenX host tests).
- **Upgrade notes:**
  - Backward-compatible with `0.21.0` workspaces and schemas; no workspace migration is required.
  - Run `wayslate upgrade` (or swap in the new `wayslate.pyz`) to update bundled rules and skills. To connect client hooks, preview first with `wayslate hooks install --client <client> --dry-run`.

## 0.21.0

Type: MINOR

`0.20.0` was superseded before tagging; `0.21.0` is the first tagged and published release since `0.18.0`, carrying everything listed under `0.20.0` below plus the following additions and hardening.

- **Three profiles over one file format, plus plain-language help:**
  - **Wayslate Portable** (`START_WITH_AI.md`): zero-terminal setup within a 32,000-byte Turn-1 budget and a self-contained Lite Web prompt (`<= 10,000` bytes).
  - **Wayslate Lite** (`wayslate start --profile lite`, `examples/personal-lite/`): single-folder workspace with an `AI_BOOTSTRAP.md` under 1,000 bytes, 6 core automatic triggers, a 2,048-byte `ask` budget, and in-place upgrade to Full (`--profile full`) preserving user edits. Unmodified Portable bootstraps convert cleanly to Lite.
  - Added `wayslate help [topic|command]` to explain common tasks and commands without jargon.
- **Shared invariant floor and opt-out autonomy:**
  - Single source of truth in `tools/wayslate/floor.py` (worst-case `<= 1,200` bytes across all 4,096 opt-out combinations) shared across `AI_BOOTSTRAP.md`, `rules list`, `sync --rules`, and MCP server `initialize` instructions.
  - Twelve automatic skills (`skill-forge`, `learn`, `improve`, `audit`, etc.) with per-skill opt-out in `config/autonomy.toml` or `CONTEXT.toml` (`[autonomy] disabled_triggers`, `[learning] auto_triggers = false`) and `Seen once` tracking across sessions. Core rules and human approval cannot be switched off.
  - `wayslate start` offers a preview of `sync --rules` (yes by default, opt out with `--no-sync-rules`/`--no-sync`), keeps newest whole rules under client size limits (including Windsurf's 5,000-byte cap), and skips symbolic links.
  - Added `wayslate review decide --yes` for scripted decisions and separated invocations from mentions in `wayslate skills usage`.
- **Self-updating retrieval and stricter isolation:**
  - `wayslate ask` and MCP `wayslate_ask` refresh the local index automatically before answering (`--no-auto-update` / `auto_update = false` opts out; `--read-only` writes nothing and refuses WAL-mode indexes with migration guidance).
  - `INDEX_POLICY = 6`: matches root `rules.md` case-insensitively, admits all matching leading standing rules before expanding outgoing links, blocks `https?://user:pass@host` credentials, preserves rows under unreadable directories as `STALE`, refuses `wayslate start` on `$WAYSLATE_HOME` or `$HOME`, skips missing roots leniently in `start`/`after_change`, and never lets `after_change` activate unconfirmed `knowledge.toml` edits.
  - Companion isolation: `wayslate ask` stops when a registered companion folder is missing instead of broadening search, and read commands warn clearly. Numbered lists pass `ask --check`.
- **MCP `2025-03-26`, rollout, storage and cross-platform hardening:**
  - `--shared-only` disables repository-wide diagnostic tools (`wayslate_doctor`, `wayslate_check`, `wayslate_team_status`, `wayslate_route`), filters index warnings from shared responses, and ignores `$HOME` and its parents as implicit MCP roots. Added JSON-RPC 2.0 batch support (capped at 100 items) and HTTP `405 Method Not Allowed` on `GET /mcp`.
  - `wayslate rollout --dry-run` inspects the target branch in a disposable temp index without switching the caller's checkout; real runs use `--no-overwrite-ignore`, decode Git output as UTF-8 with `surrogateescape`, and guard against downgrades, stale bases and unreachable origins.
  - Windows & Unicode: isolated validators run with `python -I -X utf8 -B` (covered by Windows `PYTHONUTF8=0` CI with non-Latin file names), `atomic_write` retries transient Windows `PermissionError`, TOML/JSON configs tolerate UTF-8 BOM and CRLF, `route` supports Unicode and CJK scripts, `goal` terminates whole process groups on timeout, approved storage commits preserve file permissions, interactive `[y/N]` prompts run outside `home.lock`, `CLAUDE_CONFIG_DIR` is honored, and standalone validators prune `node_modules`/`venv`/`.venv` and clear inherited Git env vars (`wayslate doctor .` reports `0 findings`).
- **Docs, website and release gates:**
  - Repositioned `README.md`, `docs/`, and `site/` around plain-language onboarding ("local-first, federated context and learning environment", clarifying that learning is approved text, not model training) with a single Portable/Lite/Full comparison while preserving all 847 site anchors.
  - `.github/workflows/pages.yml` checks that tag `v<version>` exists on `origin` before deploying GitHub Pages (avoiding 404 raw URLs) and dispatches automatically from `v*` tags.
  - `tools/dev/release_audit.py` adds a 7th check (`ceilings`) verifying worst-case byte ceilings, whole `SKILLS_INDEX.md` descriptions, and clean checks across all 6 example workspaces.
- **Upgrade notes:**
  - Run `wayslate upgrade` to refresh `rules/core.md` and bundled skills (`rules/user.md` and custom files stay untouched).
  - Because `INDEX_POLICY` moved to `6`, the next `wayslate ask` rebuilds the local search index automatically. If you run an MCP server with `--read-only`, run `wayslate index update` once first.
  - If you run `wayslate mcp --shared-only`, note that repository-wide diagnostic tools (`wayslate_doctor`, `wayslate_check`, `wayslate_team_status`, `wayslate_route`) are now withheld to preserve the shared-only disclosure boundary.

## 0.20.0

**Unpublished version.** Included in 0.21.0.

There is no `0.19.0` release. This one covers everything since `0.18.0`.

- **From a lesson to a live rule:**
  - Added `wayslate rules list` and `wayslate rules add TEXT --global|--workspace PATH`. Team workspaces get a proposal instead of a direct edit.
  - `wayslate apply` is one transaction. It checks each linked lesson against its digest, commits the patch, its archive and its lessons together, and restores all of them if the commit fails.
  - `wayslate learn -m` never reads standard input, so it returns even when an agent leaves a pipe open.
  - `wayslate review nominate --help` now lists the values the command accepts.
- **One workspace layout:**
  - `wayslate start` adopts existing folders and drives (`CONTEXT.md`, `RULES.md`, `Proposals/`) without adding a second state file. Two spellings of the same file are reported as `WORKSPACE_AMBIGUOUS`.
  - `check`, `doctor`, `route`, `ask`, and `rules` find the companion `<project>-context` workspace from the code repository, its subdirectories, and its linked worktrees.
  - The read-only starting mode is now written `MODE = READ_ONLY`. `MODE = AUDIT` is still accepted.
- **Retrieval you can rely on:**
  - Times, ratios, image tags and links (`17:00`, `python:3.12`, `mailto:`) no longer hide the text around them.
  - Standing rules are indexed and lead matching answers. Proposals, candidates, raw lessons and patches stay out of the index.
  - New solo projects are private to your login. `--mode team` projects are shared.
- **Every client treated the same:**
  - Installed clients are detected instead of assumed. `gemini-cli` and `antigravity` are now separate.
  - Added opt-in `wayslate sync --rules`, which copies your approved rules into each client's global file. It counts the clients that share a file, skips symbolic links and refuses blocks edited by hand.
  - `wayslate mcp` gained `--read-only`, `--shared-only`, Gemini CLI and Antigravity installs, `wayslate_rules_list`, `wayslate_review_list` and redacted previews. An install from `wayslate.pyz` starts that same file.
- **Safer storage writes:** `commit_approved` needs a single-use operator receipt for the exact proposal, target and revision. WebDAV listing is bounded, `offline_cache = false` is enforced, and the cache removes only files it created.
- **Rollout and teams:**
  - Lockfiles use `framework/upstream.lock.json`. Older names and fields are still read and kept.
  - Rollout stops on missing kit files or conflicts, restores your branch, isolates errors per repository and exits non-zero on failure.
  - Team receipts share one format, `wayslate-user-receipt/v1`.
- **Skills:** Added the `audit` skill, fixed broken skill metadata, removed provider bias, and labeled the first-party catalog as Apache-2.0.
- **Privacy, tests and packaging:**
  - Removed private provenance from the published docs, and `tools/manifest_check.py` now rejects it.
  - Tests run in a temporary profile and never touch your real home or client folders. Ten end-to-end journeys cover start, learning, retrieval, upgrade, storage, MCP and portable folders.
  - The version has a single source, the wheel, sdist and `wayslate.pyz` carry the same runtime files, and all five examples pass `wayslate check`.
  - Added `tools/dev/release_audit.py`. CI runs it in strict mode and now covers Python 3.13. Releases attach `wayslate.pyz` to the GitHub Release, separate from the PyPI files.
- **Documentation and website:**
  - Rewrote the beginner path in `README.md`, `START_WITH_AI.md` and the site: what Day 1 is really like, three pieces to remember, what to say, and what always waits for your yes.
  - Documented adopting a chat workspace, companion folders, standing rules and `sync --rules` in both the repository and the site, and corrected outdated setup, search and stop-hook descriptions.
- **Upgrade notes:**
  - Run `wayslate upgrade`. It always refreshes `rules/core.md` and keeps `rules/user.md`, your own skills and kit files you edited.
  - The search index rebuilds itself on the first question. An MCP server started with `--read-only` asks you to run `wayslate index update` instead.
  - Existing search roots keep their visibility, and `0.18.0` registered solo projects as shared. Set `visibility = "private"` and `owner` in `config/knowledge.toml` to change one.
  - `[providers.gemini]` still works and stands for both `gemini-cli` and `antigravity`. Skill links move from `~/.gemini/antigravity-cli/skills` to `~/.gemini/config/skills`.
  - Scripts that call `commit_approved` need an approval first: `python3 tools/storage_connector.py approve MANIFEST PROPOSAL TARGET`.
  - Update consumer repositories with `wayslate rollout`. Your `context.md`, decisions and custom rules stay untouched.

## 0.18.0

- **Fast-learning CLI ergonomics:**
  - Added `wayslate learn SLUG -m/--message TEXT` (normalized trailing newline matching stdin/MCP deduplication, preserving secret scanning exit 3 and rejecting empty or conflicting stdin+flag input).
  - Added `wayslate review list --inbox` returning `{"candidates": [...], "pending": [...]}` with symlink guards and one-line summaries while keeping default `wayslate review list` JSON array output unchanged.
  - Exported `EVERYDAY_COMMANDS` and `build_parser()` in `tools/wayslate/__main__.py` and updated `HELP_EPILOG` to list `rules` and `gate`.
- **Fast-learning loop, action-time rules recall, and generic skill parity:**
  - Added a bounded 9-line Action-Time Rules Card to `core/AI_BOOTSTRAP.template.md` (mapped 1:1 to `core/CORE_RULES.md`, tested <= 7,600 B under the 8,000 B `ROOT_BOOTSTRAP_BUDGET`), plus one-tap solo learning (`save / tweak / skip`), session-end batching, optional Day-1 3-question quick profile, explicit automatic vs. always-ask tables, and capability-map search before blocking.
  - Fixed `improve/SKILL.md` so `rules/user.md` is a first-class diff target alongside `skills/` and `library.md` (append-only, concise, never editing `rules/core.md`).
  - Folded sanitized generic engineering, privacy, and communication safeguards into 15 active skills and `docs/learnings.md`, regenerating `SKILLS_INDEX.md` pinned to `v0.18.0`.
- **Pre-rendered human & AI documentation site (`tools/site/build.py`) and Level-0 onboarding:**
  - Added `docs/site-navigation-plan.md` and a stdlib-only deterministic site generator producing pre-rendered per-section HTML (`site/docs/<slug>.html`), clean Markdown alternates (`site/docs/<slug>.md`), a pre-rendered `site/docs.html` index with 3-form legacy hash redirects + "Section not found" alert, `site/llms.txt` (<= 8 KB), 27B-friendly `site/llms-full.txt` (<= 50 KB), and deterministic `site/sitemap.xml`, enforced in CI via `tools/site/build.py --check`.
  - Added Level-0 beginner guide (`site/docs/new-to-wayslate.html` + `.md`) explaining Day 1 vs. Month 1 growth, Context vs. Rules vs. Skills vs. Proposals, Automatic vs. Always-Ask, and 8 copyable everyday phrases; restructured `README.md`, `START_WITH_AI.md`, `docs/README.md`, and `docs/cli.md` by knowledge level.
  - Completed sentence-case jargon-free navigation, build-computed counts, direct `wayslate.pyz` release download link, enterprise email-client disclosure, split footer, and version-pinned raw setup URLs (`v0.18.0`).
- **Upgrade notes:** `core/AI_BOOTSTRAP.template.md`, `core/CORE_RULES.md`, `core/PROACTIVE_LOOP.md`, `SKILLS_INDEX.md`, and updated active skills change managed SHA-256 hashes for consumer repositories; update via `wayslate rollout` (your project `context.md`, decisions, and custom rules stay untouched).

## 0.17.1

- Detect decorated and linked attribution footers (emoji, quote or list markers, links, "Generated with/by", "Assisted by") in `wayslate gate message`.
- Widen the closed private-method catalog (tone, length, detail level, step order, clarifying questions, language) and let a project declare its own closed-list methods.
- Add `wayslate gate guard`, an optional tool-call guard that keeps approval state, Git hooks and workspace settings read-only for agents, and refuse `gate approve` inside an agent session.
- Resolve embedded kit paths during consumer updates so managed hashes and the lock stay in step.

## 0.17.0

- Establish Wayslate as the primary framework and keep predecessor history for provenance.
- Validate optional private methods against accepted project choices with `wayslate rules`.
- Add `wayslate gate` and trusted edit and Git hook examples for protected products.
- Exclude work deployments from general rollouts and prohibit outbound transfers.
- Expand searchable user guides and require explicit manual package publication.

## 0.16.1

- **Universal privacy hardening:**
  - Added non-blocking `LOCAL_USER_PATH` warning in `tools/context_lint.py` (run by `wayslate check`) to catch accidental workstation user paths (`/home/<user>/`, `/Users/<user>/`, `C:\Users\<user>\`) before sharing or publishing a repository, while ignoring standard synthetic placeholders.
  - Hardened companion context linking in `tools/wayslate/start.py` to emit portable POSIX relative paths (`../<repo>`) and omit `path` rather than writing an absolute workstation path across Windows drives; updated the first `wayslate start` prompt to invite a name or public alias.
  - Sanitized remaining personal repository names in historical extraction notes under `docs/` to neutral synthetic aliases.

## 0.16.0

**Unpublished version.** Included in 0.16.1.

- **Companion `<project>-context` layout for code repositories (`wayslate start`, `START_WITH_AI.md`):**
  - `wayslate start [REPO]` now detects code repositories (`pyproject.toml`, `package.json`, `Cargo.toml`, `go.mod`, `Makefile`, `src/`, `.github/workflows/`, etc.) and recommends/uses a separate sibling `<project>-context` workspace by default (`--layout auto|companion|inline`, `--context-repo PATH`), linking the code repository via `[[sources]]` in `CONTEXT.toml` while keeping the code repository clean.
  - Personal and non-code workspaces (empty folders, notes, Google Drive, Notion) stay in a single inline workspace by default.
  - Updated `START_WITH_AI.md`, `docs/cli.md`, and `site/` so cloud and zero-CLI AI chats follow the same `<project>-context` vs. inline convention.

## 0.15.0

**Unpublished version.** Included in 0.16.1.

- **Passive update detection (default for all users):**
  - Added non-blocking passive update detection (`wayslate rollout --check-update [REPO]` and `wayslate check --check-updates`): compares a consumer workspace's `framework/upstream.lock.json` (or `CONTEXT.toml` `[framework]`) against the latest Wayslate version (local kit or optional upstream check with short timeout; fails open / silent when offline so it never blocks work).
  - Updated `core/PROACTIVE_LOOP.md` and `modules/skills-learning/skills/rollout-upgrade/SKILL.md` so any AI (including web chats with no CLI) notices when a workspace is behind the latest Wayslate release and offers a one-line upgrade prompt in plain language.
- **Release rollout updater (`wayslate rollout`):**
  - Added `contracts/adoption-registry.schema.json`, stdlib-only `tools/rollout_upgrade.py`, CLI command `wayslate rollout`, portable skill `modules/skills-learning/skills/rollout-upgrade/SKILL.md`, and documentation in `docs/rollout.md`.
  - Enforces a strict allowlist (`status: "active"` and `excluded: false`) plus scope and regex exclusion barriers; never touches unregistered, archived, or excluded repositories.
  - Supports multi-version jumps by collecting intermediate `CHANGELOG.md` upgrade notes in ascending SemVer order, temporary-clone fallback for repositories without a local checkout (`PENDING_NO_CLONE` on clone failure), framework-only updates that preserve consumer content and flag local-edit conflicts, per-repo `merge_policy` (`pr_only` default vs explicit `auto_merge`), and registry updates with Markdown/JSON rollout reports.

## 0.14.1

**Unpublished version.** Included in 0.16.1.

- **Plain language by default & generalist skills:**
  - Added `explain-simply` as an active skill and promoted plain-language communication to the default baseline in `core/CORE_RULES.md` and `core/PROACTIVE_LOOP.md`: communicate in everyday language without unnecessary programming/tooling jargon while respecting the user's professional domain vocabulary, expanding into explicit technical detail on request.
  - Added `client-questionnaire` active skill for drafting prioritized, jargon-free questionnaires for external clients, partners, or stakeholders in the recipient's language.
  - Added `one-by-one-triage` active skill (and documented minimal-input triage in `core/PROACTIVE_LOOP.md`) for resolving deterministic work first and triaging remaining ambiguities one per turn with `A (Recommended) / B / C` options and a batch shortcut.
- **Deterministic routing (`CONTEXT.toml` `[aliases]`):**
  - Added optional `[aliases]` table support in `tools/route_context.py` so voice-dictation typos and colloquial terms expand cleanly to canonical terms before matching projects, topics, and specialists.

## 0.14.0

- **Upgrade notes**
  - Rebuild existing knowledge indexes with `wayslate index build` to apply the new secret screening policy. Only configure an embedding endpoint trusted to process visible source text.
  - Unattended `apply` requires `--yes`. When using `--candidate`, bind the reviewed patch using `review decide --patch PATCH`.
  - Provider copies with legacy markers or local edits are preserved. Review them manually before replacing them.
  - Storage writes require `approved_apply` for commits. Supply the previous revision for updates. Omit it only when creating a new target. WebDAV requires a strong ETag for updates and direct endpoints without redirects.

- **Security & packaging hardening (P0):**
  - `wayslate check` and MCP `wayslate_check` never execute scripts from target repositories; always run Wayslate's bundled `manifest_check.py --root`.
  - Serialized MCP subcommand execution (`_SUBCOMMAND_LOCK`) and moved `argparse` parsing inside redirected buffers to eliminate HTTP response cross-talk and stdio stream corruption.
  - Hardened MCP HTTP with `Host`, `Origin`, and `Content-Type: application/json` validation, and restricted `wayslate_slice` / `wayslate_ask_check(draft_path)` to allowed workspace/home/knowledge roots.
  - Hardened `wayslate.pyz` cache extraction to a user-owned `0o700` directory with atomic staging and SHA-256 verification.
  - `wayslate init-home` / `wayslate start` initializes Git in `WAYSLATE_HOME` so `wayslate apply` works on fresh setups; guarded against reserved `home` root collisions and non-Latin project slug collisions.
  - Cleaned wheel namespace (`site-packages` contains only `wayslate`) and included `SKILLS_INDEX.md`, `LICENSE`, and `modules/private-state/seat_state.py` in `MANIFEST.in` / `setup.py` / `build_zipapp.py`.
- **Retrieval & hygiene:**
  - Excluded dependency trees (`node_modules/`, `venv/`, `dist/`, `build/`, `target/`, `vendor/`, `__pycache__/`) by default in `modules/knowledge/store.py`.
  - Kept Markdown headings attached to their body paragraph, added CJK substring/bigram search, and added optional zero-dep `OpenAICompatibleEmbeddings` (Ollama / llama.cpp / vLLM `/v1/embeddings`) with RRF hybrid reranking.
  - Expanded secret scanning (`AIza`, `ya29.`, `sk_live_`, `hf_`, `Bearer`, DB URLs) in `learn` and knowledge indexing; made `ask --check` strictly read-only by default; respected retired skills in `init-home` and MCP; `team-status` exits `2` on `CONFLICT` and supports `--include-remote` + `--write-receipt`.
- **Multi-client 2026 & lifecycle:**
  - Added `wayslate mcp --install / --uninstall` for Claude Desktop, Claude Code, Cursor, Windsurf, Codex (TOML), VS Code/Copilot, OpenCode, and Zed, upgraded MCP protocol to `2025-03-26`, and exposed `wayslate_where`, `wayslate_fleet`, and `wayslate_team_status`.
  - Added `wayslate init --adapters all|copilot,cursor,windsurf`, Windows copy fallback (`.wayslate-managed`) + `wayslate sync --unsync`, `wayslate upgrade`, interactive diff preview + `--candidate` review gate on `wayslate apply`, `wayslate skills install`, and 3-OS CI (`ubuntu`, `macos`, `windows`).
- **Executable BYO-Storage, UX & Apache-2.0:**
  - Implemented executable `LocalFsConnector` and `WebDavConnector` drivers (`open_connector()`) for all 6 BYO-Storage primitives.
  - Organized CLI around 8 everyday commands + `wayslate gov <cmd>`, added `start --minimal`, `--tokens` budget + `short_ref` citations for local 27B models, refined `detect_gpu()` for compute GPUs, and published under **Apache License 2.0**.

## 0.13.0

- Route external-owner topics and surface matching specialist roles from `CONTEXT.toml`.
- Add `wayslate where` for optional host probes and `wayslate fleet` for read-only Git inventory and registry coverage.
- Add `wayslate team-status` for local branch drift and committed contributor receipts with monotonic epochs and two learning scopes.
- Validate declared storage boundaries and write private seat transitions to an append-only WAL, with continued support for existing event logs.
- Partition evidence into bounded, verified JSON chunks and check declared structured-index row counts.

## Unreleased (0.11.0 / Final Gen candidate)

- **Core rules & user-evolved rules:** Added `core/CORE_RULES.md` universal baseline seeded to `$WAYSLATE_HOME/rules/core.md` alongside user-grown `$WAYSLATE_HOME/rules/user.md` and `rules/AGENTS.md` via `wayslate init-home`.
- **Gen11 Adaptive Context Compiler (#46) & Context Epoch (#33):** Ported `tools/context_compiler.py` (with P1 Rule Cards, strict/assisted fidelity, and non-advancing `RULES_ONLY` recovery), `tools/context_epoch.py`, and optional `uint64` `epoch` in `contracts/work-context.schema.json`.
- **Core docs, contracts & cross-platform baseline (F-025, F-037):** Completed all 15+ core documents (`FRAMEWORK.md`, `EVOLUTION.md`, `EVIDENCE.md`, `SOURCE_COHERENCE.md`, `FRESHNESS.md`, `AUTHORITY.md`, `RESPONSE_CHECKPOINT.md`, `CONTEXT_COMPILER.md`, `PRIVACY_PROJECTION.md`, `BENCHMARK_INTEGRITY.md`, `TOOLING_BASELINE.md`), `docs/history/`, `.gitattributes`, `tools/evidence_contracts.py`, and `tools/peer_drift.py`.
- **Unified `wayslate` CLI (24 stdlib-only subcommands):** `init-home`, `init`, `onboard`, `preflight`, `route`, `check`, `doctor`, `discover`, `privacy-check`, `plan`, `handoff-check`, `thread`, `clean`, `replay`, `learn`, `review`, `apply`, `sync`, `skills`, `lang`, `goal`, `route-log`, `index`, `ask`.
- **Diagnostics & governance (F-017, F-027, #17, #18):** Added `context_lint.py`, read-only `context_doctor.py`, `bounded_discovery.py`, `privacy_project.py`, and `eval_integrity.py` with `benchmark-evaluation.schema.json`.
- **Onboarding, learning, threads, cleanup, handoff, execution plan & replay (F-015, F-016, F-021, F-022, F-028, F-029, F-033, F-036, #12, #13, #15, #23):** Added resumable `onboarding.py`, unified `upstream-lock.schema.json`, steward review decision receipts, task thread lifecycle, ephemeral workspace cleanup, 4-part blocker handoff preflight, SeatContext-free execution planner, output token profiles, optional private-state reconciliation & ACL gateway adapters, and 8-case behavioral replay harness.
- **Skills & knowledge (F-038):** 29 active generic skills + `cooperative-sync`, 99-skill MIT catalog, 102 distilled learnings (`docs/learnings.md`), and rebuildable SQLite FTS5 / BM25 knowledge retrieval (`modules/knowledge/`).
- **Team module & examples:** Ported and generalized cooperative team tooling (`modules/team/`), synthetic examples (`individual/`, `creative/`, `team/`, `architecture/`), and full traceability matrix (`docs/features-matrix.md`).
- 2026-12-17: Initial repository skeleton and 0.10.0 milestone (`kit/0.10.0`).
