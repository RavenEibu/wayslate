# Open points after 0.25.0

What was looked at for `0.25.0` and left out, with the reason. Nothing here is promised. Take a point into an issue before you work on it.

## Not tried in the real place

| What | What was done instead | What would close it |
|---|---|---|
| The example checks of `wayslate pr-check` on GitHub and GitLab | Their scripts run in the tests with real Git repositories and a simulated forge | One pull request and one merge request that change `RULES.md` in a test project |
| `wayslate pr-check --audit` against a project with this setup | Recorded answers with the fields of the real API, and one run on answers of an unrelated public repository | The same test project |
| A smaller token of the same account ([What stops whom](../../core/AUTHORITY.md#what-stops-whom-with-one-account-per-person)) | The rights come from the documentation of each forge | A merge that the forge refuses, with such a token |
| Hooks in a cloud session, and `wayslate.pyz` inside the sandbox of a chat product | Nothing, so no page describes them as working ([earlier plan](variants-clarity-plan.md#outside-this-plan)) | One real session of each |
| The hooks inside the clients on macOS and Windows, and on their screens | `tests/test_live_clients.py` ran on Linux, without a screen and with a scripted model. pi also ran on its screen | The same test on those systems |

## Known limits

- **Tool guard:** it reads the text of a command. `uv run git push`, `env -C DIR git commit`, `npm run release` and a connector tool that commits or starts a pipeline by itself still pass. The forge and the operating system are the real boundary.
- **`[commit_format]`** is read from the code repository, or from `--policy`. A companion folder does not provide it, unlike `[controls]`.
- **`pr-check --merged`** can report a difference after a merge queue that combined several requests. Merge requests from a GitLab fork are not covered, because their pipeline uses the settings of the fork.
- **Gemini CLI** gives a hook no moment to return text after a compaction.
- **One client has two names:** `hooks install --client claude` and `mcp --install claude-code`. Renaming one breaks a script, so it needs the notice period in [`releasing.md`](../releasing.md).

## Looked at, and nothing to do

- Search finds text in Spanish, German, Japanese, Chinese, Thai, Korean, Arabic and Hindi.
- The MCP server speaks protocol `2025-03-26`. Claude Code 2.1.358, Codex 0.179.0 and Gemini CLI 0.74.1 accept it and offer its tools to the model.
- 23,160 malformed tool calls did not crash the guard.
