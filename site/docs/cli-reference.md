# CLI command reference (42)

> All 42 top-level CLI commands and the built-in MCP server.

- **For:** People who know what they want and need the exact command.
- **You get:** Each command with its purpose and an example that runs.

HTML page: `cli-reference.html`

<a id="cli-command-reference-37"></a>

## Find a command by task

| I want to... | Run |
| --- | --- |
| Get help in plain words | `wayslate help`, `wayslate help TOPIC` or `wayslate help COMMAND` |
| Set up a project, or adopt a chat workspace | `wayslate start DIR` |
| Set up the smallest workspace, or upgrade it | `wayslate start DIR --profile lite`, later `--profile full` |
| See the rules in force and what runs on its own | `wayslate rules list` |
| Save a rule I approved | `wayslate rules add "RULE" --workspace DIR` or `--global` |
| Keep a lesson for later review | `wayslate learn SLUG -m "TEXT"` |
| Turn pending lessons into a proposal | `wayslate reflect`, then `wayslate reflect --make-patch` |
| Apply a reviewed patch, leaving client folders alone | `wayslate apply PATCH --no-sync` |
| Connect my AI clients in one step | `wayslate connect --all --dry-run`, then without `--dry-run` |
| Copy my rules into installed clients | `wayslate start` offers it. Later: `wayslate sync --rules --dry-run`, then without `--dry-run` |
| Ask my files and get citations | `wayslate ask "QUESTION"` |
| Check that a workspace is healthy | `wayslate check DIR` |
| Remind my AI client of the rules, or guard its tools | `wayslate hooks install --client claude --dry-run`. [Which clients work](client-hooks.md) |
| See whether the hooks are connected | `wayslate hooks status` |
| Check a commit for card numbers, keys and terms I must not publish | `wayslate rules scan-output --staged` |
| Pick up work that a crash, a restart or a quota cut off | `wayslate journal`, after `wayslate journal on` |
| See which lines of my rules a change edits, before it merges | `wayslate pr-check --base origin/main` |
| Check that my copy of Wayslate works on this computer | `wayslate selfcheck` |

The examples below are independent. Substitute your own paths, project IDs and configuration files. Run `wayslate help` for a short guide by task, or `wayslate help TOPIC` for one topic: `start`, `rules`, `skills`, `rag`, `lite`, `portable`, `mcp`, `autonomy` or `all`. Append `--help` at any level to see accepted options, for example `wayslate skills install --help`. In a code repository, `check`, `doctor`, `route`, `ask`, and `rules` find its companion `<project>-context` folder on their own. For working examples start with [retrieval](first-answer.md), [task threads](threads-handoffs.md) or [client setup](mcp-integration.md).

## Daily & MCP commands

| Command | Purpose |
| --- | --- |
| `wayslate start` | Guided setup for a new project, with a menu of four cases (`--case`). `--questions` gives an assistant the same choices as JSON, and `--dry-run` shows what would be written. An [Obsidian vault](storage-local.md#search-an-obsidian-vault) (a folder with `.obsidian`) stays as it is: it gets its files in a folder next to it and is registered as a place to search. On an existing folder it adopts `CONTEXT.md`, `RULES.md` and the rest without a second state file. Follow the printed entry point. `--profile lite` writes only four short files, and `--profile full` upgrades them later. At the end it offers to copy your rules into installed clients, with yes as the default (`--no-sync-rules` or `--no-sync` to skip).<br>`wayslate start ./atlas --no-sync --minimal` |
| `wayslate ask` | Assemble a cited context pack from indexed sources (or `--check FILE`, against the last pack or the one you name with `--pack` or `--pack-id`). It refreshes the index first, unless you pass `--no-auto-update` or `--read-only`. `--since 7d` limits it to files that changed lately and keeps your standing rules, and `--project NAME` to one knowledge root. `--include-journal` adds notes of the [work journal](client-hooks.md#pick-up-work-that-was-cut-off) below the evidence. They are hints, so `--check` accepts none. Inspect CURRENT passages before sharing.<br>`wayslate ask "lanternfish" --shared --json` |
| `wayslate learn` | Save a lesson for later review. It changes no rule. Pass one line with `-m`, or pipe longer or sensitive text on standard input to keep it out of shell history. Suspected secrets are refused.<br>`wayslate learn schedule-check -m "Refresh the index after schedule edits."` |
| `wayslate apply` | Apply a reviewed proposal and its linked lessons in one commit, or restore everything if the commit fails. Non-interactive runs require `--yes`. `--no-sync` leaves client folders alone.<br>`wayslate apply reviewed.patch` |
| `wayslate check` | Unified read-only check: manifest, routing, lint, and semantic doctor. Inspect each applicable check and its exit code. From a subfolder it checks the workspace around it. In a folder where Wayslate was never set up it answers `NO_CONTEXT`, never `PASS`, and names the next step.<br>`wayslate check . --json` |
| `wayslate skills` | `list`, `usage`, `activate`, `install` from a local folder and `retire`. `usage` counts real invocations and lists mere mentions apart. [Review proposals](skills-overview.md) before applying them. Compare active names with optional paths.<br>`wayslate skills list --catalog` |
| `wayslate goal` | `set`, `check`, `status`, `clear`, and `stop-hook` for verified task completion. Inspect the last result without executing the check.<br>`wayslate goal status` |
| `wayslate mcp` | Stdlib MCP server (stdio or Streamable HTTP with `--token-env`) exposing deterministic tools and canonical resources to any MCP client. `--install all` writes it into every client on this computer, and `--url` with `--token-env VAR` connects a client to a [server elsewhere](mcp-integration.md#reach-your-files-from-other-devices). `--profile lite` offers five tools to a small model, and `--allow-host "*.ts.net"` accepts the names below a domain. Review the private preview before writing.<br>`wayslate mcp --install vscode --dry-run` |

## Actions of `wayslate rules`

| Action | What it does | Example |
| --- | --- | --- |
| `list` | Show the project, personal and core rules, and the skills that start on their own. | `wayslate rules list` |
| `add` | Save one rule you approved, for a workspace or for every project. It asks first, and needs `--yes` without a terminal. Team workspaces get a proposal. | `wayslate rules add "Use metric units" --workspace .` |
| `card` | Print the [rule cards](client-hooks.md) whose topics appear in a request, from `rules/cards.toml`. Prints nothing when none apply. | `wayslate rules card --query "ready to commit"` |
| `reload` | Print the standing rules within a byte limit, for a session start or after compaction. The core rules are never cut. Then come the project's rules and yours, newest first. | `wayslate rules reload --event compact --limit 4000` |
| `controls` | Show the [controls](configuration.md#4-model-controls-and-commit_format) in force, project and personal together, without printing your terms. | `wayslate rules controls` |
| `review-draft` | Check a draft for terms that you or an `--audience` must not see, card numbers and secrets. Reports line numbers, never the values. Exits 1 when it finds one and 2 when it could not check. | `wayslate rules review-draft --file draft.md` |
| `scan-output` | Check staged changes, a range of commits or a message for the same terms, card numbers, private keys, well-known tokens, addresses with a password in them and literal passwords. `--identifiers` adds emails, IP addresses, dates and long numbers. Never shows what it found. [Not a full secret scanner](gates.md). | `wayslate rules scan-output --staged` |
| `check`, `explain` | Compare [private methods](about.md) with the project's policy. `check` reports what is rejected, and `explain` also shows what is accepted. | `wayslate rules explain --project CONTEXT.toml --private personal.toml` |

## Home, skills, and rule governance

| Command | Purpose |
| --- | --- |
| `wayslate rules` | List the rules in force, save one you approved, and check drafts and commits against your own terms. Actions: `list`, `add`, `card`, `reload`, `controls`, `review-draft`, `scan-output`, `check` and `explain`. [What each one does](cli-reference.md#actions-of-wayslate-rules).<br>`wayslate rules add "Cite the source of every figure" --global` |
| `wayslate init-home` | Create `$WAYSLATE_HOME` layout and seed core rules, user rules, skills, and catalog. Creates missing files and attempts a baseline Git commit.<br>`wayslate init-home` |
| `wayslate init` | Attach `AI_BOOTSTRAP.md`, provider adapters, and `CONTEXT.toml` to a project. Adds project files without registering a search root. `--adapters` refuses a name it does not know and then writes nothing.<br>`wayslate init ./atlas --name Atlas --owner Sam` |
| `wayslate upgrade` | Always refreshes `rules/core.md`; never touches `rules/user.md`; keeps other locally modified kit files unless `--force` is passed. Preview changes with `--dry-run` and review changes to your home before updating.<br>`wayslate upgrade --dry-run` |
| `wayslate rollout` | Propagate a Wayslate release across allowlisted consumer repositories (`--registry`, `--dry-run`, `--update-registry`). A real run needs a [published release](fleet-rollout.md) on record. [What each status means](fleet-rollout.md#what-each-status-means). `--audit-release DIR` checks offline that a Wayslate checkout declares one version everywhere. The example inspects one workspace and changes nothing.<br>`wayslate rollout --check-update .` |
| `wayslate gov` | Grouped entry point for the 10 governance and advanced deterministic checks (`plan`, `thread`, `handoff-check`, `preflight`, `onboard`, `privacy-check`, `discover`, `clean`, `replay`, `route-log`). The grouped and direct forms run identically.<br>`wayslate gov replay --json` |
| `wayslate connect` | Connect the AI clients on this computer in one step: skills, rules, the MCP server and the [hooks](client-hooks.md). It shows every file that changes and asks once. `--client` takes one client by any of its names, `--url` uses a [server on another device](mcp-integration.md#reach-your-files-from-other-devices), and `--journal` also turns the work journal on. `--no-hooks`, `--no-mcp` and `--no-rules` leave a step out, and `--portable PATH` starts everything from `wayslate.pyz`. `--status` says what is connected, and `--disconnect` takes it out again. What you chose before stays, such as the tool guard or a server with `--read-only`. In an agent session the hooks are left to you.<br>`wayslate connect --all --dry-run` |
| `wayslate sync` | Link active skills into installed AI clients. `--rules` also copies the core rules, the automatic triggers and your personal rules into each client’s global rules file. A symbolic link is shown with the real file it leads to and skipped, unless you add `--follow-links` (or confirm at a terminal) to write into that file; the link stays. It keeps the newest rules when space runs out. `--unsync` disconnects a client. `--only` takes every name of a client, such as `claude` or `claude-code`. Preview with `--dry-run`.<br>`wayslate sync --only codex --dry-run` |
| `wayslate gate` | Require two operator confirmations for a single scoped edit, commit, push or forge command. Check commit footers and the project's commit and branch format with `gate message` and `gate branch`, or guard agent tool calls with `gate guard`. `gate guard --protect-repo PATH` also holds a repository to receipts for writes, commits, pushes, requests (`gh pr`, `glab mr`), changes through the forge's API and published packages. A merge has to name the commit you reviewed. [What stays with you](gates.md#protected-repositories).<br>`wayslate gate message COMMIT_EDITMSG` |
| `wayslate pr-check` | List the changed lines of rule files between two commits, so that a person can approve them before a merge. The list of rule files comes from the base branch, so a change cannot shorten it. Hidden characters are shown by number. After a merge, `--merged` checks that what landed is what was approved. `--workflow github` or `--workflow gitlab` prints an example CI file, and `--audit github` or `--audit gitlab` reads the settings of the forge and says which are missing. Exits 1 when a person is needed.<br>`wayslate pr-check --base origin/main --head HEAD` |
| `wayslate journal` | Optional notes on this computer, one before each turn and one after it, to pick up work that was cut off. It is off until you run `journal on`, which says what it keeps and asks first. A text that could hold a secret is left out, and `--no-text` keeps only times and branches. `status` says whether a client writes to it, `show --open` lists unfinished turns, `add` notes a line by hand, and `off` deletes the notes. They stay 14 days, or as many as `keep_days` in `config/journal.toml` says. They are a hint and never state.<br>`wayslate journal show --open` |
| `wayslate hooks` | [Connect Wayslate's hooks](client-hooks.md) to an AI client without hand-editing its settings. Antigravity, Claude Code, Codex and Gemini CLI are verified. `status` says whether a client is connected, and whether an older install needs a new one. Preview first with `--dry-run`; `remove` takes out only what Wayslate added and keeps other hooks. It wires the tool guard, the rule cards, the rules reload at session start and after compaction, and the draft review. Point `--portable` at `wayslate.pyz` and nothing needs to be installed. `--client all` stands for every client on this computer that runs hooks. When you moved your Wayslate home, the install names it in each hook.<br>`wayslate hooks install --client claude --portable ./wayslate.pyz --root ./product --state ~/gate-state --dry-run` |
| `wayslate selfcheck` | Start a Lite and a Full workspace in a throwaway home, run `check`, `doctor`, `replay` and smoke tests of the hooks and the rules, and print the platform, Python version and commit on the first and last line so the result can be pasted into a review. Works from `wayslate.pyz` with the standard library only. `--suite`, inside a checkout, also runs the manifest and site gates and the unit tests.<br>`wayslate selfcheck --json` |
| `wayslate lang` | Show who is working and their language, from `config/humans.toml`. `WAYSLATE_HUMAN` selects the person and accepts names in any script.<br>`wayslate lang --human sam --json` |
| `wayslate route-log` | `log` and `summary` to audit model routing effectiveness over time, with optional `--instance`, `--quota-5h`, `--quota-7d`, `--settle-quota`, and `--by-instance`.<br>`wayslate route-log summary --days 14 --by-instance` |
| `wayslate quota` | Adaptive multi-agent quota-aware routing across 5-hour session and 7-day weekly plan windows from `config/quota.toml` (separate from `config/providers.toml`). Protects a 15% 5h reserve floor by default (`--allow-reserve` overrides), maximizes weekly usage up to elapsed week % (equalizing evenly when all accounts are over pace), captures expiring 5h windows, defaults to minimum effort with calibrated `xs`–`xl` sizing (`--files`, `--effort`, model `cost_multiplier`), and supports `status`, `pick`, `record`, `complete`, `cooldown`, `set`, `gc`, `doctor`, and the `wayslate_quota` MCP tool.<br>`wayslate quota pick --type impl-scoped --risk low --count 2 --json` |
| `wayslate index` | Rarely needed, because `ask` updates the index by itself. `build` reads every file again, `rebuild` also replaces an index file that is damaged, `update` accepts changed source roots, `embed` prepares the [optional ranking by meaning](knowledge.md#optional-rank-by-meaning-too) for every passage (`--root`, `--batch`, `--timeout`) and `stats` reports the backend and counts the visible chunks, files and vectors.<br>`wayslate index rebuild` |

## Diagnostics, routing, onboarding, and lifecycle

| Command | Purpose |
| --- | --- |
| `wayslate onboard` | Set up a project in stages that you can stop and resume. It writes `deployment.json`, the workspace files and three profiles, and keeps its progress in your Wayslate home. Resume in the same folder.<br>`wayslate onboard ./atlas --stop-at WORK_PROFILE_PENDING` |
| `wayslate preflight` | Topology-aware readiness check (`INDIVIDUAL_WORK` / `GIT_REVIEWED_TEAM`). Use a deployment file from the target project.<br>`wayslate preflight deployment.json` |
| `wayslate route` | Deterministic `CONTEXT.toml` project, `[[topics]]`, `[[specialists]]`, and task routing (exit 3 on unknown or ambiguous). When nothing matches, it also prints the documented command for the need (`Try: wayslate check`); with `--json` they are in `commands`. Validate the registry before routing a question.<br>`wayslate route --root . --check` |
| `wayslate where` | Read-only host/environment awareness using optional user-configured `hosts.toml` probes (no hardcoded hosts or shell commands). Skip peer probes and inspect the local observations.<br>`wayslate where --no-network --json` |
| `wayslate fleet` | Read-only multi-repo dashboard, disk coverage `--check`, and drift status (`FETCH != PULL`). Look for repositories missing from your inventory.<br>`wayslate fleet --registry projects.toml --check` |
| `wayslate team-status` | Compare local (and optionally remote-tracking) `user/*` branches against `main`, detect divergent namesakes, and read or write schema-validated monotonic per-user receipts (`--receipt`, `--write-receipt`, `--epoch`; supports `{user}` placeholder).<br>`wayslate team-status --include-remote --remote origin` |
| `wayslate slice` | Deterministic Markdown outline and exact literal section/line extraction with fail-closed `--max-bytes`. Use --outline first if the section name is unknown. `--source ID [--commit REV]` proves the file belongs to the repository the workspace declares and matches that commit.<br>`wayslate slice context.md --section NEXT` |
| `wayslate doctor` | Read-only semantic doctor (links, duplicates, storage connectors, team state, `--home` health, UTF-8/LF). Says whether the first read fits the [window you declared](configuration.md#4-model-controls-and-commit_format) (`PROFILE_FIT` or `PROFILE_TOO_LARGE`) and, with `--home`, whether client hooks are connected and read this home (`HOOKS_OTHER_HOME` if not), and whether your `[embeddings]` table and `config/journal.toml` are valid. Inspect findings before repairing files.<br>`wayslate doctor . --home` |
| `wayslate discover` | Bounded approved-root discovery emitting enrollment candidates only. Run only in a folder you intend to scan.<br>`wayslate discover --root . --max-depth 2 --max-files 100` |
| `wayslate privacy-check` | Provenance-preserving privacy projection and redaction check. Review the projected JSON before sharing.<br>`wayslate privacy-check evidence.json --registry protected.json --salt-file private-salt.txt --scope atlas` |
| `wayslate plan` | Lowest-sufficient execution plan and worker provenance without mandatory SeatContext. Check the selected execution layer and any errors.<br>`wayslate plan --policy policy.json --env env.json --task task.json --json` |
| `wayslate handoff-check` | Four-part active blocker handoff preflight verification. Review missing inputs before transferring the task.<br>`wayslate handoff-check handoff.json --json` |
| `wayslate review` | Steward review triage (`list`, `nominate`, `decide`, `history`). `decide` asks before it records, or takes `--yes` in a script after a person agreed. Raw notes stay in the inbox.<br>`wayslate review list` |
| `wayslate reflect` | Print what you or a model need to turn lessons into a proposal, in at most 8192 bytes: pending lessons by topic, recent notes and handoffs of this project, model routing, skill use and the rules that exist. It only reads. `--make-patch` with `--lessons`, `--from-dir` and `--output` saves the edits in a folder as a patch in `learning/proposals`, linked to its lessons, and prints the command with which you apply it. It refuses secrets and never changes a rule or a skill.<br>`wayslate reflect --since 30d --json` |
| `wayslate thread` | Project-bound task thread lifecycle (`start`, `pause`, `resume`, `fork`, `join`, `block`, `supersede`, `list`). Use the exact pair from thread creation.<br>`wayslate thread list --project atlas --work-context rehearsal` |
| `wayslate clean` | Explicit exact-file ephemeral workspace cleanup (`--plan` / `--apply`). It reads the files from `.wayslate-state/ephemeral.json` in your Wayslate home. Nothing writes that list for you, so “No such file” means that the command does not apply. Inspect the proposed file list before considering deletion.<br>`wayslate clean --plan` |
| `wayslate replay` | Behavioral replay harness across all 8 canonical safety invariants. Inspect failed cases and their observed results.<br>`wayslate replay --json` |
