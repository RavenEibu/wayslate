# Wayslate architecture

This page is for people who change Wayslate or build on it. It describes the code as built in `0.25.0`. Rules stay in [`core/`](../core/README.md), commands in [`cli.md`](cli.md) and file formats in [`contracts/`](../contracts/README.md). If this page and the code differ, the code wins.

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
| Workspace | `start.py`, `init_home.py`, `init_project.py`, `sync.py`, `upgrade.py`, `rollout.py`, `release_policy.py`, `check.py`, `selfcheck.py` |
| Rules and learning | `learn.py`, `lessons.py`, `review.py`, `apply.py`, `rules.py`, `standing_rules.py`, `rule_blocks.py`, `cards.py`, `reload.py`, `skills.py` |
| Search | `index.py`, `ask.py` |
| Guard and hooks | `agent_guard.py`, `shell_reader.py`, `write_gate.py`, `receipts.py`, `controls.py`, `commit_format.py`, `hooks.py`, `drafts.py`, `outputscan.py`, `pr_check.py`, `forge_settings.py`, `journal.py` |
| Goals and routing log | `goal.py`, `route_log.py` |
| MCP | `mcp_server.py`, `client_config.py` |
| Thin wrappers | One file for each command whose engine is in `tools/*.py` or `modules/` |

## Inside `modules`

| Module | Purpose | Status | Who calls it | In the wheel and `wayslate.pyz` |
|---|---|---|---|---|
| `knowledge` | Local search index with citations | Live | `ask`, `index`, `mcp`, `learn`, `journal`, `rules`, `skills`, `doctor`, and other commands (for secret checks) | Yes |
| `product-guard` | Guide and four hook scripts over `wayslate gate` and `rules scan-output` | Live, opt-in. The logic is in `tools/wayslate/` | You copy the scripts by hand | Yes |
| `skills-learning` | Active skills and the optional catalog | Live, content only | `init-home`, `upgrade`, `sync`, `skills`, `mcp` | Yes |
| `team` | Branch, push, request and receipt checks | Split. `git_coordination.py` is live, `tools/` is copied into a repository | `team-status` uses only `git_coordination.py` | Only `git_coordination.py` and the skill. `tools/`, the README and the example settings need a source checkout |
| `private-state` | One person's private state | Mostly dormant | `replay` runs `reconcile.py` and `acl_gateway.py` | Three scripts and the README. Not the schema or `local_state.py` |
| `capabilities` | Classifies whether a capability can run now | Dormant | Only its test | No |

## Entry points, and what happens when one fails

| Entry point | Input it does not trust | When it fails |
|---|---|---|
| CLI | Arguments and files | Exits with an error message |
| Tool guard (`hooks run tool-guard`, `gate guard`) | One tool call | Closed: exit 2, also after 7 seconds without an answer. [Two states](../modules/product-guard/README.md#limits) stop it from starting at all |
| `gate approve` | An agent session, a missing terminal | Closed: no receipt |
| `gate consume` | An old or used receipt | Closed. One use, 5 minutes |
| `pr-check` | The change under review | Closed: exit 2. The list of files comes from the base commit |
| `rules scan-output` | A diff, names, a message | Exit 2 when it cannot check |
| `mcp` over stdio | Client messages | An error for that message. The server goes on |
| `mcp --http` | The network | Closed on host, origin and token |
| `wayslate.pyz` | Its own cache folder | Closed: used only when it equals the archive |
| `draft-review` hook | The reply | Holds it once per turn, then lets it go |
| `prompt-cards` and reload hooks | The event | Open: a warning, and the session goes on |
| `goal stop-hook` | The event | Open: the agent may stop |
| `journal` | The request and the reply | Open: a warning. Drops a text that could hold a secret |

## Where state lives

| Place | Holds |
|---|---|
| `WAYSLATE_HOME`: `rules/`, `skills/`, `catalog/`, `config/`, `learning/` | What the person approved, and what waits for review. Kept in Git |
| `.wayslate-state/` in the home | Index, locks, goals, journal, receipts of `ask`, companion map. Ignored by Git |
| Workspace | `AI_BOOTSTRAP.md`, `RULES.md`, the state file, `CONTEXT.toml`, adapters |
| Companion `<project>-context` | The same files, outside the code repository |
| Folder named with `--state` | Single-use approvals. Keep it out of the agent's reach |
| Client files | Skill links, the rule block, hooks, the MCP entry |
| User cache | The kit extracted from `wayslate.pyz` |

## Five flows

1. **A correction becomes a rule:** `learn` writes to `learning/inbox/`. `review` turns it into a patch in `learning/proposals/`. A person says yes, `apply` saves it, and `sync --rules` can copy it to clients. The short path is `rules add`.
2. **An answer with sources:** `ask` refreshes the index, ranks what the login may see, and writes the pack and its receipt. `ask --check` compares the citations with that receipt and the files.
3. **A tool call:** the client sends it to the guard. The guard reads the shell line, checks controls and receipts, and answers. It never runs the call.
4. **A rule change in a pull request:** `pr-check` lists the changed lines, starting from the base commit. A person approves on the forge, and `--merged` compares afterwards.
5. **A new release in other repositories:** `rollout` reads the registry, plans on a disposable copy, and opens a pull request for each repository.

## Trust boundaries

- Rules guide a model. They do not control it.
- The guard is a convenience layer. The forge and the operating system are the real boundary.
- An AI that uses your full login can do what you can do. See [what stops whom](../core/AUTHORITY.md#what-stops-whom-with-one-account-per-person).
- Hooks read the home of the process that starts them, so the client needs the same `WAYSLATE_HOME` as you. `hooks run HOOK --home PATH` names another one. `hooks install` does not write that option yet.
- `goal set --check COMMAND` stores a shell command, and the stop hook runs it. Register only commands you trust.
- `gate approve`, `hooks install` and `hooks remove` refuse to run in an agent session. `start`, `sync --rules` and `mcp --install` also write client files, and have no such check.
- `--read-only` and `--shared-only` are fixed when the MCP server starts. No client can change them.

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
| Live, behind everyday and setup commands | `context_doctor`, `context_lint`, `context_slice`, `fleet_dashboard`, `host_awareness`, `manifest_check`, `onboarding`, `profile_fit`, `rollout_upgrade`, `route_context`, `secret_patterns` (what a secret looks like, for every check), `storage_connector` (only its validator), `structured_index_check`, `synthetic_answer_citation_gate` (one function), `text_files` (byte order marks and frontmatter), `upstream_lock`, `wayslate_http` |
| Governance, also under `wayslate gov` | `bounded_discovery`, `ephemeral_workspace`, `execution_plan`, `handoff_preflight`, `privacy_project`, `replay_harness`, `task_threads` |
| Only in `wayslate replay` | `authority_workspace`, `evidence_claim_gate`, `output_profile`, `work_context_freshness` |
| Library or standalone script | `context_compiler`, `context_epoch`, `eval_integrity`, `evidence_contracts`, `framework_evolution`, `partition_evidence`, `peer_drift`, `phase_context_plan`, `response_checkpoint` (used by GenX), `source_coherence` |
| Cannot run with what the kit ships | `init/framework_setup`, `init/workspace_mapper` |
| Build and release | `build_skills_index`, `build_zipapp`, `packaging` (the list of what ships), `dev/`, `site/` |

## What ships

`tools/packaging.py` lists it. The wheel and `wayslate.pyz` are built from that list, and the release audit compares the finished files with it.

| Content | Repository | Wheel | sdist | `wayslate.pyz` |
|---|---|---|---|---|
| `tools/wayslate/`, `core/`, `contracts/`, `templates/`, skills, product guard | Yes | Yes | Yes | Yes |
| `tools/*.py`, except the three build scripts | Yes | Yes | Yes | Yes |
| `build_zipapp.py`, `build_skills_index.py`, `packaging.py` | Yes | No | Yes | No |
| `tools/init/` | Yes | No | Yes | Yes, unused |
| `modules/knowledge`, `modules/team/git_coordination.py` | Yes | Yes | Yes | Yes |
| `modules/team/tools/`, `modules/capabilities/` | Yes | No | No | No |
| `docs/`, `site/`, `clients/`, `examples/`, `tools/dev/`, `tools/site/` | Yes | No | No | No |
| `tests/` | Yes | Replay fixtures | Replay fixtures and `tests/test_*.py` | Replay fixtures |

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
- [What is still open](history/open-points-0.25.0.md) after this release.
