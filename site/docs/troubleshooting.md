# Troubleshooting

> Start with the symptom. Keep the original files and the exact error until you know which workspace, account and settings produced it.

- **For:** Anyone with an error, an empty result or an AI that ignores a rule.
- **You get:** The likely cause and the next command to run.

HTML page: `troubleshooting.html`

## Command not found or unrecognized arguments

Run `command -v wayslate` in your shell and `wayslate --version`. From a checkout, compare `./tools/bin/wayslate --version`. If they differ, inspect the help for the executable you actually run, down to the subcommand, for example `wayslate thread start --help`. An IDE can inherit a different PATH. See [client setup](mcp-integration.md).

## My project looks empty

Find the “Project entry point” printed by `start`. For a code project the files may be in a sibling directory ending in `-context`. Open that folder, read `AI_BOOTSTRAP.md` and run the following checks before initializing a second workspace. They also work from the code repository, because Wayslate remembers which companion belongs to it.

```text
wayslate check . --json
wayslate doctor . --home
wayslate route --root . --check
```

`WAYSLATE_CHECK=NO_CONTEXT` means that no context belongs to this folder. If it lives in another repository, clone that one next to the code, as `<project>-context`, and run `wayslate start .` in the code folder. The message `there is no Wayslate home on this machine yet` has the same cure. A new computer or cloud machine starts without both. See [the order that works there](choose-your-setup.md#a-cloud-agent-with-your-repository).

If routing returns exit 3 for your question, use the exact project ID from [CONTEXT.toml](configuration.md) with `--project`. Check for duplicate aliases before trying a wider query. A successful route tells you where to read. Search has its own source list.

## No chunks or missing results

1. Look at the first lines of the answer. `Index: STALE` means that the refresh could not finish, for example because a source folder is missing or another process held the index. Fix that and ask again. File edits need no command, but after you change the roots in `knowledge.toml` run `wayslate index update`.
1. Check that automatic updates are on: no `auto_update = false` in `config/knowledge.toml`, and no `--no-auto-update` or `--read-only` in the command or in your AI app's MCP entry.
1. Inspect `config/knowledge.toml` in the active home. Resolve relative paths from that home. Check filename case, include and exclude patterns, symlinks and the owner of any nested root. A note with a tag from `exclude_tags` stays out on purpose.
1. Try one distinctive word and `--budget 8192 --json`. An entire chunk, including metadata, must fit. A shared query also excludes private passages and references to unknown or restricted roots. Keep that filter for exports. `--since` leaves out older files.
1. A passage that looks like it holds a secret is left out, and so is a placeholder or a test key. `ask` says how many. Write the example in another way, such as `PASSWORD_HERE` without a name in front of it.
1. If one passage is missing, look for a reference such as `notes:plan.md`. When it points to a folder that is unknown or private, the passage that contains it stays hidden. Times, ratios and links do not cause this since `0.20.0`.

## STALE or citations_valid is false

Confirm the original login, home and audience. Each new question replaces the latest receipt for that login and audience. Re-run the original query, review the current text and copy the citation exactly. `problem` in the result names the line, the reason and the citation that failed. Keep `--shared` on both commands if you used it on the first. See the [failure and recovery exercise](first-answer.md).

## The knowledge index predates the current retrieval policy

Wayslate was upgraded, and the index is from before. An ordinary `wayslate ask` rebuilds it by itself. With `--read-only` nothing may be written, so run `wayslate index update` once and start the server again.

## The knowledge index file is damaged

A crash or a full disk can leave the index file unreadable. Older versions said `file is not a database`. Run `wayslate index rebuild`. It replaces the file and reads your folders again. Nothing is lost, because the index only holds copies of your files.

## No saved evidence pack

`wayslate ask --check` compares an answer with the last pack that `ask` saved for your login and audience. This message means that there is none:

- Ask the question first, then check the answer.
- `ask --read-only` saves no pack. Ask again without it. Use `--no-auto-update` if you only want to leave the index alone.
- If you saved the pack yourself with `--json > pack.json`, add `--pack pack.json`.
- Use `--shared` on both commands or on neither.

## The assistant ignores a rule

1. In a chat, say “Check RULES and try again.” Long chats lose track of early instructions, so start a fresh one if it happens again.
1. Confirm that the rule was saved: ask for the exact line, or run `wayslate rules list` (from either the workspace or its linked code repository).
1. If the client cannot read outside the open project, preview `wayslate sync --rules --dry-run`. See [copying rules into each client](learning.md).
1. If you have to say “read AI_BOOTSTRAP” in every session, [connect the hooks](client-hooks.md). They tell the model at the start and again after a compaction.

## A session was cut off in the middle

Open `CONTEXT`, run `git status` and look at the files. They show what was really saved. With the [work journal](client-hooks.md#pick-up-work-that-was-cut-off) on, `wayslate journal` shows the last turns of this folder and `wayslate journal show --open` the unfinished ones. If a chat left a `[LOG]` line, paste it into the next one. Then redo only what is missing.

## The tool guard refuses a merge, or refuses everything

- **A merge:** name the full ID of the commit you reviewed, and approve that exact command. See [protected repositories](gates.md#protected-repositories). Merges with `--admin` or `--auto` are always yours to run.
- **Everything except reading:** `controls.toml` or the `[controls]` table of the project has a mistake, or the context folder of this repository was moved. The message names the file and the key, or the folder. Run `wayslate rules controls` after you fix it.
- **A command that names no file,** such as `patch -p1` or `xargs rm`: ask the agent to name each file, so that you can approve exactly those.
- **A guard with no answer after 7 seconds:** ask the agent to try again, or to split a long command into smaller steps.

## PROFILE_TOO_LARGE

You declared your model's window in [`[model] context_tokens`](configuration.md#4-model-controls-and-commit_format), and the files the assistant reads first take more than a quarter of it. The model may lose your rules before it starts to work.

1. Shorten `RULES.md` and `CONTEXT.md`. Move finished work out of `CONTEXT.md`. In Full, the core rules and your own rules in the Wayslate home count too.
1. If you use Full with a small model, start a Lite workspace in a **new folder** with `wayslate start DIR --profile lite` and copy over what you need. A Full folder cannot become Lite.
1. Or use a model with a larger window and update the number.

## CONTEXT_FRONTMATTER_DUPLICATE or CONTEXT_HEADING_DUPLICATE

`CONTEXT.md` has two blocks between `---` lines, or the same `##` heading twice. This happens when a model adds a new copy instead of updating the old one, and the next assistant cannot tell which one is current. The warning gives both line numbers. Merge the two parts, keep the current values and run `wayslate check` again. These are warnings, so `check` can still pass.

If it keeps happening, the [starter rule cards](client-hooks.md) include one that tells the model to edit `CONTEXT.md` in place.

## MERGE_CONFLICT_MARKER

A Markdown file of the workspace still has the lines that Git writes when two versions do not merge: `<<<<<<<`, `=======` and `>>>>>>>`. Both versions are in the file, and an assistant could follow either one, so `check` fails. Open the file at the line that the message gives, keep the current text, delete the marker lines and run `wayslate check` again. To show markers as an example, put them in a fenced code block.

## CONTEXT.toml is empty

The file that lists your projects lost its content, for example in a merge or in an editor that was closed halfway. If the folder is in Git, restore the last good version from there. Without a copy, run `wayslate start .` in that folder: it writes a new one and leaves your notes and rules as they are. If the folder is a separate `<project>-context`, run `wayslate start` in each of its projects afterwards, so that the new file names them again.

## I copied Wayslate, but the hooks do nothing

A copy of `wayslate.pyz` in a folder does not connect your AI client. Check with `wayslate hooks status`:

- `not-installed`: preview `wayslate hooks install --client CLIENT --dry-run` and then install.
- `installed-but-launcher-missing`: the client's settings name a file or command that moved. When the file is gone, the client refuses every prompt. Claude Code and Gemini CLI show `can't open file`, and Codex says only `UserPromptSubmit Blocked`. Preview `wayslate hooks install --client CLIENT --dry-run` with the right path and install again.
- `installed-but-outdated`: a hook runs, and its text reaches nobody. Install again with the same options. In Codex, approve the hook again.
- `connected`, but nothing happens: in Codex, approve the hooks in Codex itself. Rule cards need a `rules/cards.toml` file. Draft review finds card numbers and secrets by itself, and needs `deny_terms` for your own words.

The pi extension never appears in this list. See [Connect your AI client](client-hooks.md#pi).

## A skill starts when I do not want it

Run `wayslate rules list`. Its last section shows which skills start on their own. Add the name to `disabled_triggers` in `config/autonomy.toml`, then refresh the copies your clients hold with `wayslate sync --rules`. See [Choose what runs on its own](proactive-loop.md#choose-what-runs-on-its-own).

## My AI app still behaves like the old version

Restart the app after you upgrade Wayslate. A running MCP server keeps the code it started with.

## WORKSPACE_AMBIGUOUS

The folder has the same file under two spellings, such as `context.md` and `CONTEXT.md`. Wayslate stops because it cannot tell which one is current. Compare them, merge what you need into one, move the other out of the folder and run the command again. On Linux they are two different files, so an assistant can create the second one by mistake. Full uses `context.md`. Lite and chat workspaces use `CONTEXT.md`.

## `rules add` says there is no terminal

An agent or a script ran the command. Read the exact rule it printed. If you agree, run it again with `--yes`, or run it yourself in a terminal and answer the question.

`wayslate review decide` works the same way: it prints the exact decision, and `--yes` means that a person already agreed to it.

## A skill is missing or a patch failed

Check `wayslate skills list` before testing the provider. A catalog entry or pending proposal does not install a skill. If active, inspect `wayslate sync --dry-run` for conflicting paths. A local entry at the destination is preserved. Review it before making any changes.

If `apply` exits 4, inspect tracked edits with `git status` in the Wayslate home. Finish that work independently. If the approved digest changed, review the new patch. If sync warned after a successful commit, repair the links instead of applying the patch again. See [skill management](skills-overview.md).

## What to include in a bug report

Include the version, OS, layout, smallest synthetic input, exact command, expected result, exit code and sanitized output. Remove credentials, machine paths, client config, private source excerpts and pack receipts. If possible, reproduce with [Atlas](first-answer.md) first.
