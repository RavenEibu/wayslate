# Protected products

Opt in per repository with a trusted adapter. Keep the agent read-only at the
OS boundary. Only a trusted broker can perform edits or Git operations. Keep
its executable, hook configuration and private state outside the agent's
write access. A terminal check alone cannot authenticate a human. Local Git
hooks can be bypassed. Do not grant a shell unrestricted write access.

In a trusted terminal set WAYSLATE_PRODUCT_ROOT to an existing repository root
and WAYSLATE_GATE_STATE to a dedicated operator-only directory outside it.
For a single edit, review the exact paths and run:

    wayslate gate approve --root "$WAYSLATE_PRODUCT_ROOT" --state "$WAYSLATE_GATE_STATE" edit notes.md

Type the branch and operation at separate prompts. The adapter must invoke
hooks/before-edit with the exact file arguments immediately before one matching
write, require exit zero, prevent path substitution and reject unknown tools,
shell writes, directory operations and policy edits. Reads need no approval.
Use before-edit or the `--protect-repo` of the guard below, not both. Each one
spends the edit receipt, so the second would refuse the edit you approved.

Integrate pre-commit, commit-msg and pre-push into existing trusted Git hook
chains without overwriting hooks. pre-commit runs `rules scan-output --staged`
and refuses a commit that adds a forbidden term, a card number, a private key, a
well-known token, an address with a password in it or a literal password. It
needs no receipt, and it does nothing unless `scan_output` is on in your controls.

For commit, stage and review the diff, then approve commit instead of edit (omit
paths). The commit-msg hook checks attribution footers conservatively:
co-author and assisted-by trailers, "Generated with/by" lines, and lines that
begin with emoji, quote marks, list markers or links before that wording. It also
checks the subject against the `[commit_format]` of the project, if there is one,
and scans the message when `scan_output` is on. Then it consumes approval for the
staged tree.

For push, review the remote URL and exact Git pre-push input lines in a file.
Approve push with --destination URL --updates FILE. Git supplies identical bytes
to the hook. A push with nothing to send passes without a receipt. Never embed
credentials in URLs. The Git hooks alone consume commit and push approvals. Do
not consume them again at the tool layer.

Receipts expire after five minutes. Each is scoped to root, branch, HEAD,
operation and payload. Failure after consumption requires a new approval.
Detached and unborn branches fail closed. Keep spent receipts private.

## Agent tool guard (optional)

`wayslate gate guard --root ROOT --state STATE [--protect PATH] [--format exit|json-decision]` reads one tool
call as JSON on stdin (`tool_name`, `tool_input`, optional `cwd`, nested `toolCall`, or the
equivalent fields of other clients) and denies when the call would change the gate's own surface (exit 2 on stderr with
`--format exit`, or exit 0 with `{"decision": "deny", "reason": "..."}` on stdout with `--format json-decision`). Register it as a pre-tool hook of the agent client, using the
client's own hook configuration. It denies, for any tool other than plain
reads:

- writes to the approval state directory, the repository's `.git` directory
  (including hooks), agent and editor settings folders (`.claude`, `.codex`,
  `.gemini`, `.agents`, `.agent`, `.pi`, `.cursor`, `.vscode`, `.windsurf`, `.opencode`), `opencode.json`,
  `.mcp.json`, `.github/copilot-instructions.md` and any `--protect` path, with
  `..` and symbolic links resolved;
- shell commands (including `manage_task` `send_input` text) that mention those locations, run `gate approve`, set
  `core.hooksPath` or pass `--no-verify`;
- malformed or ambiguous tool calls, including a missing tool name.

`gate approve` also refuses to run when the environment shows an agent session
(`CLAUDECODE`, `CODEX_*`, `CLAUDE_CODE_*`, `ANTIGRAVITY_*`, `T3CODE_*`, `GEMINI_CLI`, `PI_CODING_AGENT`, or
`WAYSLATE_AGENT_SESSION`). Documented settings that people export in their own
shell or IDE terminal, such as `CODEX_HOME`, `ANTIGRAVITY_CLI_ALIAS`, `CLAUDE_CODE_USE_BEDROCK` or
`CLAUDE_CODE_MAX_OUTPUT_TOKENS`, do not count as a session. The refusal names the
variable that it found, so that you can look for it in your shell profile.
`consume` is unaffected so hooks keep working.

This is a convenience layer, not a boundary: an agent can edit a shell command
in ways a text check misses, split input across several `send_input` / `write_stdin` calls, or clear its own environment. Keep the hook
configuration in a location the agent cannot write (for example a managed
settings file) and keep the OS permissions described above as the real control.

## Protected repositories (receipts for agents)

`wayslate gate guard --protect-repo PATH[=REMOTE]` (repeatable, and the `protect_repos` of your
[controls](../../docs/cli.md#personal-controls)) holds a repository to the operator's receipts. Without one, an agent
session cannot:

- **write** in it: the edit tools, also `apply_patch` in Codex, and shell commands that change a path inside it
  (redirections, `rm`, `mv`, `cp` into it, `sed -i`, `patch`, `tee`, `touch`, `dd of=`, `find -delete`, `find -exec`,
  `curl -o`, `wget`, ...). The receipt is `gate approve ... edit FILE...` for exactly those files, and the guard spends it.
  The refusal names the files, so you can copy them. A command that changes files without naming them, such as `patch -p1` or `xargs rm`, fits no receipt:
  the agent has to name each file;
- **commit** or **push**: the guard only checks that an unspent, unexpired receipt for that branch and HEAD exists. The
  Git hooks spend it, so the guard never uses it up first (a short window remains between the check and the hook);
- **change something on the forge, or publish**: `gate approve ... merge-request --command "gh pr create --title ..."`
  authorizes that exact command once. It covers `gh pr ...` and `glab mr ...` (create, merge, close, edit, ready,
  comment...), releases, starting, repeating or stopping a workflow or a pipeline, the settings, secrets and keys of the
  repository (`gh repo edit`, `gh secret set`, `glab variable set`), calls that change something through the forge's API
  (`gh api`, `glab api`, `curl`, `wget`), and sending a package to a registry (`npm publish`, `twine upload`, `cargo
  publish`, ...). A verb that the guard does not know counts as a change. One receipt opens one run, so the same command
  twice in one call, or inside a loop or `xargs`, is refused.

A wrapper in front of the command, such as `sudo`, `env`, `timeout` or `xargs`, does not hide it. A forge command counts
for the repository that it names, also when it runs in another folder.

### Merges name the reviewed commit

A merge needs a receipt for one reviewed commit, by its full ID:

    gh pr merge 42 --match-head-commit SHA
    glab mr merge 42 --sha SHA

The forge refuses it when somebody pushed after your review. Before it asks you, `gate approve` prints which files that
commit adds to the default branch, from your own clone. It stops when the clone does not have the commit yet: fetch it and
read it first. A merge through the API works in the same way, with `gh api` or `glab api` and a `sha=SHA` field.

While a pipeline runs, `glab mr merge` turns on auto-merge by itself, and `--auto-merge` says the same. With `--sha`, that
still merges only the reviewed commit: GitLab drops the auto-merge when somebody pushes. Add `--auto-merge=false` to merge
now or not at all. `glab mr create --auto-merge` and `git push -o merge_request.auto_merge` name no commit, so no receipt
opens them.

### What no receipt opens

Some steps stay with a person, because an agent that runs them would approve its own work:

- approving a request, a waiting deployment or a workflow run, and starting a manual job;
- merging with `--admin`, which skips the rules, or on GitHub with `--auto`, which also merges what is pushed later;
- changes to history or to the working tree: `git reset`, `checkout`, `rebase`, `merge`, `clean`, `stash`, `pull`, and
  `gh pr checkout` or `glab mr checkout`.

Run them yourself in your own terminal or on the website of the forge. The same goes for the tools of a connector (MCP):
one that merges, turns on auto-merge, approves, publishes a release or starts a manual job is refused, because a receipt
covers only a command. The guard knows them by their names.

### Limits

Reads, scratch directories, clones in other places and other machines (`ssh`, `host:path` copies) are not affected. The
repository is identified by its resolved path. `=REMOTE` adds a second check: the text must appear in one of the
repository's remote URLs, or the repository is closed to the agent. If a check cannot be completed (Git fails, the receipt
directory is unreadable, the controls have a mistake), writes stay blocked. The message says why, and names the file and
the key of a mistake in the controls. A guard that cannot start refuses as well, for example in a folder that was deleted
or with a Python older than 3.11. So does one that needs more than 7 seconds, because a client waits 10 and then lets the
call through. In two states nothing can refuse, and Claude Code and Codex go on without the guard: the `wayslate` command
itself is gone, which `wayslate hooks status` shows, or an installation with pip lost its `__init__.py` or `__main__.py`.
Then the command of pip fails before any code of Wayslate runs, so reinstall after an upgrade that was cut off. The file
`wayslate.pyz` does not have this second state.

If you moved your Wayslate home, `wayslate hooks install` writes `--home PATH` into each hook, so your client does not have to pass
`WAYSLATE_HOME` on. Hooks from `0.26.0` or older have no such option: install them again. When the record of the installed hooks
(`config/hooks-installed.json`) is damaged, the guard lets only reads pass and says so. Run `wayslate hooks install` again
for each client (with the same `--config` if you used one) to write it.

`require_receipt` in your controls narrows which of `edit`, `commit`, `push` and `merge-request` need a receipt;
by default all four do. It never narrows what another file protects without that key. For `--protect-repo`, your own
`rules/controls.toml` decides. The steps that no receipt opens stay closed in any case.

The guard reads the text of a command, as bash, zsh, `sh`, PowerShell or `cmd` would. When a `cd` can fail or may not run, it
asks for the file in each folder that is possible. These still pass:

- what another program does by itself (`python3 tool.py`, `npm run release`, `tar`, `watch`);
- a repository that only a variable names, from another folder (`cd "$DIR"`), and a text that a program sends to a shell
  (`echo ... | sh`). A `<<EOF` text is read;
- a function that is called in another folder than the one where it is written, and an unusual spelling;
- in Codex, what it types into a program that already runs (`write_stdin`), such as a shell that it opened before. Codex asks
  no hook for that.

Keep the operating system's permissions, a smaller token and the rules of the forge as the real boundary.
[What stops whom](../../core/AUTHORITY.md#what-stops-whom-with-one-account-per-person) compares them.

## Your own folder is covered too

Hooks that `wayslate hooks install` writes live in your user folder, outside the project, so a guard that only
watched the project would leave them open to a terminal. `gate guard` therefore also protects, by their resolved path:
the client files that hold Wayslate hooks (the record of which they are is `config/hooks-installed.json` in your
Wayslate home, and the usual settings file of a client counts without it too), that record, and your personal `rules/controls.toml`. Editing them, or removing or moving the folder
that holds them (`rm -rf ~/.client`, `mv ~/.client ...`), is refused. The match is by path, not by name, so a folder
with the same name somewhere else is a different place. The agent can still read them with its read tool. Removing the
hooks yourself with `wayslate hooks remove` releases them.
