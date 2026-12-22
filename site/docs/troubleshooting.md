# Troubleshooting

> Start with the symptom. Keep the original files and the exact error until you know which workspace, account and settings produced it.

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

If routing returns exit 3 for your question, use the exact project ID from [CONTEXT.toml](configuration.md) with `--project`. Check for duplicate aliases before trying a wider query. A successful route tells you where to read. Search has its own source list.

## No chunks or missing results

1. Check `wayslate index stats`. If the index is missing, run `wayslate index build`. After editing files or root settings run `wayslate index update`.
1. Inspect `config/knowledge.toml` in the active home. Resolve relative paths from that home. Check filename case, include and exclude patterns, symlinks and the owner of any nested root.
1. Try one distinctive word and `--budget 8192 --json`. An entire chunk, including metadata, must fit. A shared query also excludes private passages and references to unknown or restricted roots. Keep that filter for exports.
1. If one passage is missing, look for a reference such as `notes:plan.md`. When it points to a folder that is unknown or private, the passage that contains it stays hidden. Times, ratios and links do not cause this since `0.20.0`.
1. If a project rule you just added is missing, run `wayslate index update`.

## STALE or citations_valid is false

Confirm the original login, home and audience. Each new question replaces the latest receipt for that login and audience. Re-run the original query, review the current text and copy the citation exactly. Keep `--shared` on both commands if you used it on the first. See the [failure and recovery exercise](first-answer.md).

## The assistant ignores a rule

1. In a chat, say “Check RULES and try again.” Long chats lose track of early instructions, so start a fresh one if it happens again.
1. Confirm that the rule was saved: ask for the exact line, or run `wayslate rules list`. In a code project, add `--workspace ../atlas-context` with your own folder name.
1. If the client cannot read outside the open project, preview `wayslate sync --rules --dry-run`. See [copying rules into each client](learning.md).

## WORKSPACE_AMBIGUOUS

The folder has the same file under two spellings, such as `context.md` and `CONTEXT.md`. Wayslate stops because it cannot tell which one is current. Compare them, merge what you need into one, move the other out of the folder and run the command again.

## `rules add` says there is no terminal

An agent or a script ran the command. Read the exact rule it printed. If you agree, run it again with `--yes`, or run it yourself in a terminal and answer the question.

## A skill is missing or a patch failed

Check `wayslate skills list` before testing the provider. A catalog entry or pending proposal does not install a skill. If active, inspect `wayslate sync --dry-run` for conflicting paths. A local entry at the destination is preserved. Review it before making any changes.

If `apply` exits 4, inspect tracked edits with `git status` in the Wayslate home. Finish that work independently. If the approved digest changed, review the new patch. If sync warned after a successful commit, repair the links instead of applying the patch again. See [skill management](skills-overview.md).

## What to include in a bug report

Include the version, OS, layout, smallest synthetic input, exact command, expected result, exit code and sanitized output. Remove credentials, machine paths, client config, private source excerpts and pack receipts. If possible, reproduce with [Atlas](first-answer.md) first.
