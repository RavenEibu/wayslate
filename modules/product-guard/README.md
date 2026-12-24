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

Integrate commit-msg and pre-push into existing trusted Git hook chains without
overwriting hooks. For commit, stage and review the diff, then approve commit
instead of edit (omit paths). The hook checks attribution footers conservatively:
co-author and assisted-by trailers, "Generated with/by" lines, and lines that
begin with emoji, quote marks, list markers or links before that wording. It
consumes approval for the staged tree.
For push, review the remote URL and exact Git pre-push input lines in a file.
Approve push with --destination URL --updates FILE. Git supplies identical bytes
to the hook. Never embed credentials in URLs. The Git hooks alone consume commit
and push approvals. Do not consume them again at the tool layer.

Receipts expire after five minutes. Each is scoped to root, branch, HEAD,
operation and payload. Failure after consumption requires a new approval.
Detached and unborn branches fail closed. Keep spent receipts private.

## Agent tool guard (optional)

`wayslate gate guard --root ROOT --state STATE [--protect PATH]` reads one tool
call as JSON on stdin (`tool_name`, `tool_input`, optional `cwd`, or the
equivalent fields of other clients) and exits 2
with a short message when the call would change the gate's own surface; it
exits 0 otherwise. Register it as a pre-tool hook of the agent client, using the
client's own hook configuration. It denies, for any tool other than plain
reads:

- writes to the approval state directory, the repository's `.git` directory
  (including hooks), agent and editor settings folders (`.claude`, `.codex`,
  `.gemini`, `.pi`, `.cursor`, `.vscode`, `.windsurf`, `.opencode`), `opencode.json`,
  `.mcp.json`, `.github/copilot-instructions.md` and any `--protect` path, with
  `..` and symbolic links resolved;
- shell commands that mention those locations, run `gate approve`, set
  `core.hooksPath` or pass `--no-verify`;
- malformed or ambiguous tool calls, including a missing tool name.

`gate approve` also refuses to run when the environment shows an agent session
(`CLAUDECODE`, `CODEX_*`, `CLAUDE_CODE_*`, `T3CODE_*`, `GEMINI_CLI`, `PI_CODING_AGENT`, or
`WAYSLATE_AGENT_SESSION`). Settings that people export in their own shell
(`CODEX_HOME`, `CLAUDE_CODE_USE_BEDROCK`, `CLAUDE_CODE_USE_VERTEX`,
`CLAUDE_CODE_USE_FOUNDRY`) do not count as a session. `consume` is unaffected so
hooks keep working.

This is a convenience layer, not a boundary: an agent can edit a shell command
in ways a text check misses or clear its own environment. Keep the hook
configuration in a location the agent cannot write (for example a managed
settings file) and keep the OS permissions described above as the real control.

## Protected repositories (receipts for agents)

`wayslate gate guard --protect-repo PATH[=REMOTE]` (repeatable, and the `protect_repos` of your
[controls](../../docs/cli.md#personal-controls)) holds a repository to the operator's receipts. Without one, an agent
session cannot:

- **write** in it: the edit tools, and shell commands that change a path inside it (redirections, `rm`, `mv`, `cp`
  into it, `sed -i`, `tee`, `touch`, `dd of=`, `find -delete`, `curl -o`, ...). The receipt is
  `gate approve ... edit FILE...` for exactly those files, and the guard spends it;
- **commit** or **push**: the guard only checks that an unspent, unexpired receipt for that branch and HEAD exists. The
  Git hooks spend it, so the guard never uses it up first (a short window remains between the check and the hook);
- **open or change a merge request** with `gh pr ...` or `glab mr ...` (create, merge, close, edit, ready, approve...):
  `gate approve ... merge-request --command "gh pr create --title ..."` authorizes that exact command once.

History and working-tree changes (`reset`, `checkout`, `rebase`, `merge`, `clean`, `stash`, `pull`...) are refused for
agents in a protected repository; the operator runs them. Reads, scratch directories, clones in other places and other
machines (`ssh`, `host:path` copies) are not affected. The repository is identified by its resolved path. `=REMOTE`
adds a second check: the text must appear in one of the repository's remote URLs, or the repository is closed to the
agent. If a check cannot be completed (Git fails, the receipt directory is unreadable), writes stay blocked.

`require_receipt` in your controls narrows which of `edit`, `commit`, `push` and `merge-request` need a receipt;
by default all four do. A shell command that runs another program (`python3 tool.py`) cannot be inspected: keep the
operating system's permissions as the real boundary, as above.

## Your own folder is covered too

Hooks that `wayslate hooks install` writes live in your user folder, outside the project, so a guard that only
watched the project would leave them open to a terminal. `gate guard` therefore also protects, by their resolved path:
the client files that hold Wayslate hooks (the record of which they are is `config/hooks-installed.json` in your
Wayslate home), that record, and your personal `rules/controls.toml`. Editing them, or removing or moving the folder
that holds them (`rm -rf ~/.client`, `mv ~/.client ...`), is refused. The match is by path, not by name, so a folder
with the same name somewhere else is a different place. The agent can still read them with its read tool. Removing the
hooks yourself with `wayslate hooks remove` releases them.
