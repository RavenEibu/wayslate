# Open points after 0.25.0

What was looked at for `0.25.0` and left out, with the reason. Nothing here is promised. Take a point into an issue before you work on it.

## Not tried in the real place

| What | What was done instead | What would close it |
|---|---|---|
| The example checks of `wayslate pr-check` on GitHub and GitLab | Their scripts run in the tests with real Git repositories and a simulated forge | One pull request and one merge request that change `RULES.md` in a test project |
| `wayslate pr-check --audit` against a project with this setup | Recorded answers with the fields of the real API, and one run on answers of an unrelated public repository | The same test project |
| A smaller token of the same account ([What stops whom](../../core/AUTHORITY.md#what-stops-whom-with-one-account-per-person)) | The rights come from the documentation of each forge | A merge that the forge refuses, with such a token |
| Hooks in a cloud session, and `wayslate.pyz` inside the sandbox of a chat product | Nothing, so no page describes them as working ([earlier plan](variants-clarity-plan.md#outside-this-plan)) | One real session of each |
| The guard with `cmd` and Windows PowerShell 5.1 | PowerShell 7.4 ran on Linux, against 2,900 generated commands | The same comparison on Windows |
| The hooks inside the clients on macOS and Windows, and on their screens | `tests/test_live_clients.py` ran on Linux, without a screen and with a scripted model. pi also ran on its screen | The same test on those systems |

## Known limits

- **Tool guard:** it reads the text of a command. `uv run git push`, `env -C DIR git commit`, `npm run release`, `watch` and `parallel`, a function that is called twice or in another folder, a `cd` inside `eval`, a repository that only a variable names (`cd "$DIR"`), `echo ... | sh`, and a connector tool that commits or starts a pipeline by itself still pass. The forge and the operating system are the real boundary.
- **Hooks whose program is gone:** the shell answers for it. Without the `wayslate` command, Claude Code and Codex go on with no guard, and Gemini CLI refuses every prompt. Without `wayslate.pyz`, all three refuse every prompt. `hooks status` and `doctor --home` show it. An installation with pip that lost `__init__.py` or `__main__.py` ends with 1 before any code of ours runs, and then Claude Code and Codex go on too. Ending each installed command with `|| exit 2` for the guard and `|| exit 1` for the others would settle both. That needs a try in the shell of each client on Windows first, because an older PowerShell does not know `||`.
- **Codex** asks no hook when it types into a program that already runs (`write_stdin`), such as a shell that it opened before. The guard sees that shell start and not what follows. Seen inside Codex 0.179.0.
- **`GEMINI_CLI_HOME`**, which gives Gemini CLI another folder for its settings, is not read by `hooks`, `sync` or `mcp`. `hooks install --config FILE` and `mcp --install gemini-cli --config-path FILE` name it.
- **`pr-check --merged`** can report a difference after a merge queue that combined several requests. Merge requests from a GitLab fork are not covered, because their pipeline uses the settings of the fork.
- **Gemini CLI** gives a hook no moment to return text after a compaction.
- **One client has two names:** `hooks install --client claude` and `mcp --install claude-code`. Renaming one breaks a script, so it needs the notice period in [`releasing.md`](../releasing.md).

## Looked at, and nothing to do

- Search finds text in Spanish, German, Japanese, Chinese, Thai, Korean, Arabic and Hindi.
- The MCP server speaks protocol `2025-03-26`. Claude Code 2.1.358, Codex 0.179.0 and Gemini CLI 0.74.1 accept it and offer its tools to the model.
- 65,000 malformed tool calls did not crash the guard, and 1,316 malformed requests did not crash the MCP server. Of 10,480 odd events, only JSON nested thousands of levels deep stopped one of the other hooks, with a message.
- Of 35 kinds of tool calls with 64 KB of text, 34 take the guard less than 5 seconds. The other one, with thousands of `cd` steps into folders that do not exist, is refused after 7 seconds.
- 8,800 generated commands ran in bash, dash and zsh. In 2 of them, a shell changed a file that the guard did not name, both in zsh: a `cd` inside `eval`, and output that zsh sends to a file and a pipe at once. With the 2,723 commands that PowerShell 7.4 accepted out of 2,900, there was none.
