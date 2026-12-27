# Wayslate architecture

This page is for people who change Wayslate or build on it. It describes the code as built in `0.27.0`. Rules stay in [`core/`](../core/README.md), commands in [`cli.md`](cli.md) and file formats in [`contracts/`](../contracts/README.md). If this page and the code differ, the code wins.

## The parts

```mermaid
flowchart TB
  person([Person]) --> chat[Chat without commands]
  person --> cli[CLI]
  client[AI client] --> hooks[Hooks]
  client --> mcp[MCP server]
  forge[GitHub or GitLab] --> prcheck[pr-check]
  chat --> files
  cli --> pkg[tools/wayslate]
  hooks --> pkg
  mcp --> pkg
  prcheck --> pkg
  pkg --> engines[tools/*.py]
  pkg --> modules[modules/knowledge and modules/team]
  engines --> files[(Files the person owns)]
  modules --> files
```

| Part | Owns | Leaves to others |
|---|---|---|
| `core/` | The rules, as text | Enforcing them |
| `contracts/` | File formats | Whether a command checks them |
| `tools/wayslate/` | Commands, hooks, the guard, the MCP server | Search and team logic |
| `tools/*.py` | Engines behind the commands, and some libraries | The `wayslate` command line |
| `modules/` | Search, skills, team, product guard, optional adapters | Commands and hooks |
| `clients/` | The pi extension, and GenX as a reference client | Decisions of the pi extension, which stay in Wayslate |

`tools/*.py` is not a lower layer. Several engines import `tools/wayslate` back.

## Inside `tools/wayslate`

| Subsystem | Main files |
|---|---|
| Entry and dispatch | `__main__.py`, `help_cmd.py`, `command_index.py` |
| Shared base | `common.py`, `hook_clients.py` (the one table of AI clients: names, folders, hooks, MCP entries), `floor.py`, `contracts.py`, `lang.py` |
| Workspace | `start.py`, `connect.py` (every client in one step, over the functions of `sync`, `mcp`, `hooks` and `journal`), `init_home.py`, `init_project.py`, `sync.py`, `upgrade.py`, `rollout.py`, `release_policy.py`, `check.py`, `selfcheck.py` |
| Rules and learning | `learn.py`, `lessons.py`, `review.py`, `reflect.py` (a packet that only reads, and the patch of a proposal), `apply.py`, `rules.py`, `standing_rules.py`, `rule_blocks.py`, `cards.py`, `reload.py`, `skills.py` |
| Search | `index.py`, `ask.py` |
| Guard and hooks | `agent_guard.py`, `shell_reader.py`, `write_gate.py`, `receipts.py`, `controls.py`, `commit_format.py`, `hooks.py`, `drafts.py`, `outputscan.py`, `pr_check.py`, `forge_settings.py`, `journal.py` |
| Goals and routing log | `goal.py`, `route_log.py` |
| MCP | `mcp_server.py` (protocol, stdio and the command), `mcp_policy.py` (limits and paths), `mcp_tools.py` (tools and resources), `mcp_http.py` (HTTP and hosts), `mcp_install.py` and `client_config.py` (client files) |
| Thin wrappers | One file for each command whose engine is in `tools/*.py` or `modules/` |

### The MCP server

`mcp_server.py` was one file until `0.26.0`. It is five now, and each one knows only its part:

| File | Decides |
|---|---|
| `mcp_server.py` | The protocol, stdio and the `mcp` command |
| `mcp_policy.py` | What the operator allowed at the start (`--read-only`, `--shared-only`, `--profile`), and which paths a client may name |
| `mcp_tools.py` | The 18 tools and the resources |
| `mcp_http.py` | Which HTTP requests come in: host, origin, token, type and size |
| `mcp_install.py` | The entry in a client's file, for a local server or for one elsewhere |

Over HTTP, each request runs in a thread of its own, without a lock around the tools. Three rules keep that safe:

- **No tool prints.** A tool gets its text from a function, or from output streams made for that one call. Nothing replaces the standard streams of the process, so a warning for one client cannot reach another.
- **Each question ranks its own copy of the index,** in memory, so searching holds no lock. Only a refresh writes the file. When files changed, one request does that, and the others wait up to 5 seconds and then answer from the last version, marked `STALE`. [The search index](ARCHITECTURE.md#the-search-index) has the details.
- **An answer is checked against its own pack.** Every answer of `wayslate_ask` has a Pack-ID, and `wayslate_ask_check` takes it as `pack_id`. Without one, the last pack counts, and that can belong to somebody else.

## Inside `modules`

| Module | Purpose | Status | Who calls it | In the wheel and `wayslate.pyz` |
|---|---|---|---|---|
| `knowledge` | Local search index with citations | Live | `ask`, `index`, `mcp`, `learn`, `journal`, `rules`, `skills`, `doctor`, and other commands (for secret checks) | Yes |
| `product-guard` | Guide and four hook scripts over `wayslate gate` and `rules scan-output` | Live, opt-in. The logic is in `tools/wayslate/` | You copy the scripts by hand | Yes |
| `skills-learning` | Active skills and the optional catalog | Live, content only | `init-home`, `upgrade`, `sync`, `skills`, `mcp` | Yes |
| `team` | Branch, push, request and receipt checks | Split. `git_coordination.py` is live, `tools/` is copied into a repository | `team-status` uses only `git_coordination.py` | Only `git_coordination.py` and the skill. `tools/`, the README and the example settings need a source checkout |
| `private-state` | One person's private state | Mostly dormant | `replay` runs `reconcile.py` and `acl_gateway.py` | Both scripts and the README. Not the schema |

### The search index

`modules/knowledge` keeps one SQLite file, `.wayslate-state/index.sqlite`. It only holds copies, so it can be deleted at any time.

| Table | Holds |
|---|---|
| `settings` | The signature of the last build (`INDEX_POLICY`, the secret rules and the configured roots) and the search backend |
| `files`, `heads` | Size, times and digest of every compared file, and the Git commit of each root |
| `chunks` | The passages, with lines, revision, evidence class and visibility |
| `lexical` | Full text of the passages by whole word (FTS5, `unicode61`) |
| `lexical_stem` | The same text by English word stem (FTS5, `porter unicode61`) |
| `file_meta` | Aliases and tags from the frontmatter of each note, for `[[wikilinks]]` |
| `refs`, `edges` | References as written, and the passages they lead to. The index `edges_dst` finds the notes that link to a passage |
| `vectors` | Optional embeddings, by content and by model |

Each reader copies the index into memory, so several questions of one `mcp --http` server run at the same time without a write-ahead log. `store.py` also keeps its own file descriptors open until no connection of the process uses the index, because on POSIX closing one would drop SQLite's locks.

`INDEX_POLICY` is 7. A new number, a changed secret rule or a changed `[roots.*]` table no longer matches the signature. For the first two, the next `ask` rebuilds the index. For your own roots, it waits for `wayslate index update`. A rebuild keeps the vectors, and drops those without a passage only when every root could be read.

`query.py` first decides what the reader may see, and only then ranks. It combines `lexical` and `lexical_stem` two to one, adds the optional ranking by meaning, puts matching standing rules first, follows links one step, and adds up to two notes that link to each hit (`BACKLINK`).

## Entry points, and what happens when one fails

| Entry point | Input it does not trust | When it fails |
|---|---|---|
| CLI | Arguments and files | Exits with an error message |
| `connect` | The file of each client | Names the file and goes on with the others. Ends with 1 |
| Tool guard (`hooks run tool-guard`, `gate guard`) | One tool call | Closed: exit 2, also after 7 seconds without an answer. [Two states](../modules/product-guard/README.md#limits) stop it from starting at all |
| `gate approve` | An agent session, a missing terminal | Closed: no receipt |
| `gate consume` | An old or used receipt | Closed. One use, 5 minutes |
| `pr-check` | The change under review | Closed: exit 2. The list of files comes from the base commit |
| `rules scan-output` | A diff, names, a message | Exit 2 when it cannot check |
| `mcp` over stdio | Client messages | An error for that message. The server goes on |
| `mcp --http` | The network | Closed on host, origin and token |
| `[embeddings]` endpoint | Its answer | Open: words alone, or the vectors that exist, with a warning. A mistake in the table is closed: `ask` stops |
| `wayslate.pyz` | Its own cache folder | Closed: used only when it equals the archive |
| `draft-review` hook | The reply | Holds it once per turn, then lets it go |
| `prompt-cards` and reload hooks | The event | Open: a warning, and the session goes on |
| `goal stop-hook` | The event | Open: the agent may stop |
| `journal` | The request and the reply | Open: a warning. Drops a text that could hold a secret. A mistake in `config/journal.toml` means the default |
| `reflect --make-patch` | The edited copies, the names of lessons and of the new file | Closed: nothing is saved |

## Where state lives

| Place | Holds |
|---|---|
| `WAYSLATE_HOME`: `rules/`, `skills/`, `catalog/`, `config/`, `learning/` | What the person approved, and what waits for review. Kept in Git |
| `handoffs/` in the home | Handoffs that the `handoff` skill saves. Searchable, and never in a `--shared` answer |
| `.wayslate-state/` in the home | Index, locks, goals, journal, receipts of `ask`, companion map. Ignored by Git |
| Workspace | `AI_BOOTSTRAP.md`, `RULES.md`, the state file, `CONTEXT.toml`, adapters |
| Companion `<project>-context` | The same files, outside the code repository |
| Folder named with `--state` | Single-use approvals. Keep it out of the agent's reach |
| Client files | Skill links, the rule block, hooks, the MCP entry |
| User cache | The kit extracted from `wayslate.pyz` |

## Five flows

1. **A correction becomes a rule:** `learn` writes to `learning/inbox/`. `reflect` gathers the lessons, and `reflect --make-patch` saves a patch in `learning/proposals/`. In a team, `review` records a decision about it. A person says yes, `apply` saves it, and `sync --rules` can copy it to clients. The short path is `rules add`.
2. **An answer with sources:** `ask` refreshes [the index](ARCHITECTURE.md#the-search-index), ranks what the login may see, and writes the pack and its receipt. `ask --check` compares the citations with that receipt and the files. Each pack has an ID, and the last 32 stay in `.wayslate-state/packs/`. A server also keeps the last 64 in memory, and with `--read-only` only there.
3. **A tool call:** the client sends it to the guard. The guard reads the shell line, checks controls and receipts, and answers. It never runs the call.
4. **A rule change in a pull request:** `pr-check` lists the changed lines, starting from the base commit. A person approves on the forge, and `--merged` compares afterwards.
5. **A new release in other repositories:** `rollout` reads the registry, plans on a disposable copy, and opens a pull request for each repository.

## Trust boundaries

- Rules guide a model. They do not control it.
- The guard is a convenience layer. The forge and the operating system are the real boundary.
- An AI that uses your full login can do what you can do. See [what stops whom](../core/AUTHORITY.md#what-stops-whom-with-one-account-per-person).
- Hooks read `WAYSLATE_HOME` or `~/.wayslate`, unless their command names a home. `hooks install` writes `--home PATH` when your home is another folder, because a client does not always pass the variable on, and `doctor --home` warns when hooks name another home than the one in use (`HOOKS_OTHER_HOME`). The MCP server has no such option, so its client needs the variable.
- One list, `tools/secret_patterns.py`, says what a secret looks like. The index leaves out everything that could be one. The outgoing scan lets placeholders, test keys and `postgres:postgres@` pass, because it stops commits. What the scan refuses, the index always leaves out.
- `[embeddings]` sends the text of passages to the address in it, also private ones. `index embed` sends all of them.
- `goal set --check COMMAND` stores a shell command, and the stop hook runs it. Register only commands you trust.
- `gate approve`, `hooks install` and `hooks remove` refuse to run in an agent session. `start`, `sync --rules` and `mcp --install` also write client files, and have no such check. `connect` leaves the hooks out there and says so.
- `--read-only`, `--shared-only` and `--profile` are fixed when the MCP server starts. No client can change them.
- An MCP tool never writes to the standard streams of the process. A warning that can name a private file goes to the client that asked for a private answer, or to the operator, and never to another client.
- `mcp --install --url` writes the name of the variable with the token, never the token.
- Notes of the journal are no evidence. `ask --include-journal` keeps them outside the citations of a pack, refuses `--shared`, and screens each note again. With `--read-only`, `wayslate_journal` only shows.
- `reflect --make-patch` is no MCP tool. It builds a patch with temporary Git objects, changes nothing else in the home, and refuses a patch that touches lessons, proposals or decisions, so a draft cannot approve itself.

## Enforced, guidance or library

A file in `core/` or `contracts/` does not enforce itself. The status of each core file is in [`core/README.md`](../core/README.md).

| Status | Schemas |
|---|---|
| Checked on every use | `adoption-registry` (`rollout`), `deployment-v2` (`init --full`, `onboard`, `preflight`), `task-thread` (`thread`), `ephemeral-workspace` (`clean`), `learning-candidate` and `steward-decision` (`review`), `storage-connector` (`doctor`) |
| Checked only when written, by `onboard` | `upstream-lock`, `work-profile`, `methodology-profile`, `ai-collaboration-profile`, `expert-profile` |
| The command has its own check, which can accept more than the schema | `execution-policy` (`plan`), `blocker-packet` and `execution-handoff` (`handoff-check`), `replay-case` (`replay`), `hosts` (`where`), `user-receipt` (`team-status`) |
| No command checks it | `environment`, `evolution`, `benchmark-evaluation` |
| Older layout only | `work-context`, `durable-delta` |

| Status | Scripts in `tools/` |
|---|---|
| Live, behind everyday and setup commands | `context_doctor`, `context_lint`, `context_slice`, `fleet_dashboard`, `host_awareness`, `manifest_check`, `onboarding`, `profile_fit`, `rollout_upgrade`, `route_context`, `secret_patterns` (what a secret looks like, for every check), `storage_connector` (the check of a manifest), `structured_index_check`, `synthetic_answer_citation_gate` (one function), `text_files` (byte order marks and frontmatter), `upstream_lock`, `wayslate_http` |
| Governance, also under `wayslate gov` | `bounded_discovery`, `ephemeral_workspace`, `execution_plan`, `handoff_preflight`, `privacy_project`, `replay_harness`, `task_threads` |
| Only in `wayslate replay` | `authority_workspace`, `evidence_claim_gate`, `output_profile`, `work_context_freshness` |
| Library or standalone script | `context_compiler`, `context_epoch`, `eval_integrity`, `evidence_contracts`, `framework_evolution`, `partition_evidence`, `peer_drift`, `response_checkpoint` (used by GenX), `source_coherence` |
| Build and release | `build_skills_index`, `build_zipapp`, `packaging` (the list of what ships), `dev/`, `site/` |

## What ships

`tools/packaging.py` lists it. The wheel and `wayslate.pyz` are built from that list, and the release audit compares the finished files with it.

| Content | Repository | Wheel | sdist | `wayslate.pyz` |
|---|---|---|---|---|
| `tools/wayslate/`, `core/`, `contracts/`, `templates/`, skills, product guard | Yes | Yes | Yes | Yes |
| `tools/*.py`, except the three build scripts | Yes | Yes | Yes | Yes |
| `build_zipapp.py`, `build_skills_index.py`, `packaging.py` | Yes | No | Yes | No |
| `modules/private-state/`: `reconcile.py`, `acl_gateway.py` and the README | Yes | Yes | Yes | Yes |
| `modules/knowledge`, `modules/team/git_coordination.py` | Yes | Yes | Yes | Yes |
| `modules/team/tools/` | Yes | No | No | No |
| `docs/`, `site/`, `clients/`, `examples/`, `tools/dev/`, `tools/site/` | Yes | No | No | No |
| `tests/` | Yes | Replay fixtures | Replay fixtures and `tests/test_*.py` | Replay fixtures |

## What left in `0.27.0`

`0.26.0` announced it. No `wayslate` command used the first five, and the tag `v0.26.0` still has every one.

| Part | Now | Use instead |
|---|---|---|
| `tools/init/` (`framework_setup.py`, `workspace_mapper.py`) | Removed. It could not run with what the kit ships | `wayslate start`, `wayslate init` and `wayslate fleet` |
| `modules/private-state/seat_state.py` and `local_state.py` | Removed | Nothing. For the state of nearby repositories, `wayslate fleet` |
| `modules/capabilities/` | Removed | Nothing. `wayslate handoff-check` covers handing blocked work over |
| `tools/phase_context_plan.py` | Removed | `wayslate route` and `wayslate slice` |
| `tools/dev/context_budget_probe.py` | Removed | `wayslate doctor` with a declared `[model]` window |
| `core/EVOLUTION.md` | Moved to [`history/EVOLUTION.md`](history/EVOLUTION.md), which no package carries | [`rollout.md`](rollout.md), the live upgrade path |
| The drivers in `tools/storage_connector.py` (`LocalFsConnector`, `WebDavConnector`, `open_connector`, the `approve` command) | Moved to [an example](../examples/storage-connector/README.md) that no package carries. The check of a manifest stays | Your own client or MCP server, or a copy of the example |

`clients/genx/` did not change. It stays in the repository as a reference client, and no package ever carried it.

## Words with two meanings

| Word | Meanings |
|---|---|
| `L0` to `L4` | Execution layers in [`core/EXECUTION_TOPOLOGY.md`](../core/EXECUTION_TOPOLOGY.md), and context layers in [`learnings.md`](learnings.md). `wayslate plan` has its own names, `DIRECT_TOOL` to `REMOTE_ENVIRONMENT`. The discovery ladder has levels 0 to 5 |
| Gen 1 to 11 | Generations before the kit was extracted. See [the history](history/README.md) |
| Portable | Only the file `wayslate.pyz` |
| WorkContext | A JSON format of the older layout. Today the state is `CONTEXT.md` or `context.md` |

## Change it safely

- [Which documents to update](README.md#5-documentation-scope-repository-vs-website-wiki) for each kind of change.
- [How versions and releases work](releasing.md) (in Spanish).
- [What was open after `0.25.0`](history/open-points-0.25.0.md). The [changelog](../CHANGELOG.md) says which of these points `0.26.0` closed. The others are still open.
