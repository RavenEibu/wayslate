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
- **Large binaries and encodings in a commit:** with `scan_output = true`, the commit hook needs about 1 second for each MB. It skips readable parts of three characters or fewer, a binary can match a card number by chance, accented deny terms in UTF-16 are not matched, and UTF-32 files are not decoded. After you looked, `git commit --no-verify` lets it pass.
- **Heredocs with backslashes on Windows:** when a Bash command on Windows contains a backslash, the guard also checks its text as `cmd` paths, so a heredoc body that mentions a protected path can be refused.
- **Commit formats:** a policy with dozens of `one_of` fields, whose choices start alike and that nothing separates, can still be slow. Only the person who writes the policy can cause it.
- **Tokens in a workspace:** `check` warns about them and still passes. An error could break the CI of workspaces that exist today.
- **A moved Wayslate home:** `hooks install` writes no `WAYSLATE_HOME` into the client, so the client has to start with it. One way out is a `--home` option for `hooks run` in one release, and commands that use it in the next: an older Wayslate refuses every prompt at an option that it does not know.
- **One client has two names:** `hooks install --client claude` and `mcp --install claude-code`. Renaming one breaks a script, so it needs the notice period in [`releasing.md`](../releasing.md).

## Bugs that wait

Each one was reproduced while this release was prepared.

| Where | What happens | Until it is fixed |
|---|---|---|
| `mcp --http` with several clients | A warning with a private path can reach the answer of another client, also with `--shared-only` | Run one server for each client, or use stdio |
| `mcp --allow-origin` | It only filters. A web page cannot use the server | Use a client that is not a browser |
| `ask` and `rules scan-output` | They know different token shapes, so one can show what the other refuses | Keep secrets out of indexed files |
| `check` and tasks | It does not look at the size or the frontmatter of `tasks/<id>/current.md` | Keep task files under 14 KB by hand |
| `check` and `MANIFEST.toml` | In a repository with such a file from another tool, it scans every file, dependencies included, and a test key in one of them makes it fail | Run `wayslate doctor` there |
| `plan`, `handoff-check` and `replay` | They accept files that their schemas refuse. `plan` ignores `requires_confirmation`. `replay` does not compare every field that a case declares. `handoff-check` ends with a traceback when `failure_class` has the wrong type | Check the file with a JSON Schema tool |
| `slice` | Digests and line numbers can differ from the file with Windows line ends, a byte order mark or a form feed | Save the file as UTF-8 with LF |
| `route --check` | It accepts a `task_glob` that leaves the workspace | Keep the pattern inside |
| `doctor` | It reports `DUPLICATE_ID` when a project and a source share an ID, which is allowed | Ignore it |
| `init --adapters` | It ignores a name that it does not know | Compare the list of files that it prints |
| `lang` | It stops with a traceback when a value in `humans.toml` has the wrong type | Follow the examples in [`i18n.md`](../i18n.md) |
| `fleet` | It refuses a `projects.toml` with a byte order mark | Save it without one |
| `gate approve` | After a process was killed at the wrong moment, the same approval says that it is already being claimed | Delete the `.claim` folder in the approval folder |
| OpenCode with `XDG_CONFIG_HOME` | `sync` writes to that folder and `mcp --install` to `~/.config` | Name the file with `--config-path` |
| `rollout --check-update` | It reads a release answer over 32 KiB as no update | Look at the releases page |
| Skill `deep-research` | `check_name.py` can call a name free after a GitHub search that did not finish | Search the name on GitHub too |
| GenX | A chat drops staged entries when an answer is withheld | Use `genx note` |
| `source_coherence.py`, `tools/init/`, `seat_state.py` | The first cuts a letter off file names, and the others cannot run with what the kit ships. No command uses them | Do not build on them |

## Looked at, and nothing to do

- Search finds text in Spanish, German, Japanese, Chinese, Thai, Korean, Arabic and Hindi.
- The MCP server speaks protocol `2025-03-26`. Claude Code 2.1.358, Codex 0.179.0 and Gemini CLI 0.74.1 accept it and offer its tools to the model.
- 65,000 malformed tool calls did not crash the guard, and 1,316 malformed requests did not crash the MCP server. Of 10,480 odd events, only JSON nested thousands of levels deep stopped one of the other hooks, with a message.
- Of 35 kinds of tool calls with 64 KB of text, 34 take the guard less than 5 seconds. The other one, with thousands of `cd` steps into folders that do not exist, is refused after 7 seconds.
- 8,800 generated commands ran in bash, dash and zsh. In 2 of them, a shell changed a file that the guard did not name, both in zsh: a `cd` inside `eval`, and output that zsh sends to a file and a pipe at once. With the 2,723 commands that PowerShell 7.4 accepted out of 2,900, there was none.
