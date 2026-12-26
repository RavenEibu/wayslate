# MCP server and AI clients

> Let your AI app search files, read skills and check a workspace through 16 MCP tools. Works with any MCP client.

- **For:** People whose AI app supports MCP, such as an editor or a desktop assistant.
- **You get:** Your app connected to Wayslate, with the limits you choose.
- **You need:** An MCP client, and `wayslate` or `wayslate.pyz`.

HTML page: `mcp-integration.html`

**In plain words: what is MCP?**

MCP is a common plug that lets an AI app use tools on your computer. With it, your assistant can search your files, read skills and check a workspace by itself. You can use Wayslate without it. A chat and a folder are enough.

With MCP, the model decides when to use a tool. To run a check every time, use [hooks](client-hooks.md) if your client has them.

**Small window?** The descriptions of the 16 tools take about 8,400 bytes, and most apps send them with every request. With a small local model, the command line or hooks leave more room. See [how much a model reads first](local-models.md#how-much-it-reads-first).

## Connect a desktop client

Start with local stdio. The client launches the process and sends requests on standard input. Running `wayslate mcp` by itself can look idle because it is waiting for those requests.

```text
wayslate mcp --install vscode --dry-run
```

Review the destination and entry before writing. The preview shows only the Wayslate entry, never your other servers or their credentials. Run `wayslate mcp --install vscode` in the intended project to write `.vscode/mcp.json`. Restart the client, then ask it to list active skills and read `diagnose`. Expect the procedure text. To undo the entry, preview `wayslate mcp --uninstall vscode --dry-run`, then repeat without the preview flag.

The same command works for every supported client: `antigravity` (`~/.gemini/config/mcp_config.json`), `claude-code`, `claude-desktop`, `codex`, `copilot` (same as vscode), `cursor`, `gemini-cli` (`~/.gemini/settings.json`), `opencode`, `vscode`, `windsurf` and `zed`. For any other MCP client, use the JSON example at the end of this page. When you run the install from `wayslate.pyz`, the entry starts that same file with the current Python. Use `--command` with the absolute executable path if the client cannot find Wayslate, and `--command-arg` for anything that must come before `mcp`. Use the same `--config-path` override for install and removal.

## Search stays current, upgrades need a restart

- **Your files:** `wayslate_ask` picks up new and edited files before each answer. You do not need to rebuild anything. To turn that off, start or install the server with `--no-auto-update`.
- **Wayslate itself:** after you upgrade, restart the AI app, or the process if you run the server over HTTP. A running server keeps the code it started with.

## Starting the MCP server

For clients that need HTTP, supply a private bearer token through the server environment first. Keep the service on loopback for a local client.

```text
wayslate mcp --http 127.0.0.1:8765 --token-env WAYSLATE_MCP_TOKEN
```

Point the client at `http://127.0.0.1:8765/mcp`. A successful `GET /health` only proves the server responds. For JSON requests, check the bearer token on 401, the Host and Origin on 403, and `Content-Type: application/json` on 415. The server answers each POST directly and has no event stream, so `GET /mcp` returns 405. JSON-RPC batches are accepted.

Three more flags go with `--http`:

- `--allow-host NAME` accepts requests for that host name, such as the name of the server on your network. Without it, a name other than the address you gave and the loopback names gets a 403.
- `--allow-origin ORIGIN` accepts requests with that `Origin` header. It only filters. The server does not answer the preflight request of a browser, so a web page cannot use it.
- `--allow-unauthenticated` lets the server listen beyond this computer without a token. Everyone who reaches it can then use its tools. Prefer `--token-env`.

For path errors check the server’s working directory. Allowed roots include that directory, the home, the kit, configured knowledge roots and extra directories listed in `WAYSLATE_MCP_ALLOWED_ROOTS`. The working directory does not count when it is your home folder or a folder above it, such as `/`, where desktop apps often start servers. Start the server in a narrowly scoped directory. The `shared` argument of a search does not limit direct file reads. Use `--shared-only` for that.

## Limit what the server can do

Two flags restrict every tool and resource. Clients cannot turn them off. Combine them, or add them to an install so the client always starts the server that way.

- `--read-only` refuses every write. It removes `wayslate_learn`, saves no search receipt and never creates, refreshes or rebuilds the index, so nothing is written to disk. Run `wayslate index build` yourself first. Answers say `STALE` when files changed since then. Answers from the same session can still be checked.
- `--shared-only` serves the kit and the roots you marked `shared`. It hides your personal rules and skills, private roots, the learning inbox, host details and the repository inventory. It leaves 7 of the 16 tools: `wayslate_ask`, `wayslate_ask_check`, `wayslate_slice`, `wayslate_skills_list`, `wayslate_skill_read`, `wayslate_rules_list` and `wayslate_replay`. The other nine read your private home, or report on every file and branch of a repository, including what a shared root excludes. The working directory is readable only when it belongs to a shared root.

```text
wayslate mcp --install gemini-cli --read-only --shared-only --dry-run
```

Direct reads of a shared file return its text as written. Search also drops passages that point to private roots, so keep private details out of shared prose.

The server can read rules and capture lessons. It cannot approve them: saving a rule, deciding a review and applying a patch stay in your [terminal](learning.md).

Below, pass the JSON object as the tool’s arguments. Relative paths assume the server starts in an initialized project. For a new connection, try the two skill calls first. Only use the lesson example if you intend to save a note.

## All 16 MCP tools exposed

| MCP tool | Usage and example arguments |
| --- | --- |
| `wayslate_ask` | Query the local SQLite FTS5 / BM25 index and return a byte-budgeted, cited context pack. Refreshes the index first by default. `budget` counts UTF-8 bytes of evidence, not characters. Read CURRENT passages and their citations. This replaces the last shared receipt.<br>`{"question": "lanternfish", "shared": true}` |
| `wayslate_ask_check` | Verify that an answer's citations match the latest pack receipt and are not stale. Use the same audience as the question. Supply `draft_text` for inline text. Check `citations_valid`. If it is false, `problem` says where and why.<br>`{"draft_path": "answer.md", "shared": true}` |
| `wayslate_slice` | Return a Markdown outline or exact literal section/line range with SHA-256 digest (ideal for 27B/local models). Pick a heading, then replace outline with a section name or lines such as 1:5.<br>`{"path": "context.md", "outline": true}` |
| `wayslate_route` | Resolve a query or project ID deterministically against `CONTEXT.toml`. After validation, replace check with a query or project ID to see the selected files.<br>`{"root": ".", "check": true}` |
| `wayslate_check` | Run unified read-only checks (manifest, routing, lint, doctor). Inspect the failing check before editing anything.<br>`{"repo": "."}` |
| `wayslate_doctor` | Run semantic diagnostics across a repository and optionally `$WAYSLATE_HOME`. Review project findings alongside provider links and home settings.<br>`{"repo": ".", "home": true}` |
| `wayslate_skills_list` | List available active skills (and optionally inactive catalog skills). Compare active names with optional catalog paths.<br>`{"include_catalog": true}` |
| `wayslate_skill_read` | Read the full `SKILL.md` body of a specific skill on demand. Use an active name. Catalog entries need activation first.<br>`{"name": "diagnose"}` |
| `wayslate_learn` | Capture a secret-scanned lesson candidate into the learning inbox. Writes to the inbox and attempts a local commit. An identical note is a no-op.<br>`{"slug": "schedule-check", "note": "Refresh the index after schedule edits."}` |
| `wayslate_rules_list` | Return the universal core rules and your approved personal rules in full. Compare the digest to notice a change. Use `core` or `user` to read one file.<br>`{"scope": "user"}` |
| `wayslate_rule_cards` | Return the short rule cards that apply to a request, from `rules/cards.toml` in the workspace and the home. Call it before a risky step such as committing, publishing or deleting. Nothing is changed.<br>`{"query": "ready to commit"}` |
| `wayslate_review_list` | List nominated lessons with their decisions. Add the inbox to see lessons nobody has nominated. Deciding stays in the terminal.<br>`{"inbox": true}` |
| `wayslate_replay` | Run the 8 canonical behavioral replay invariants. Inspect individual cases if the fixture suite fails.<br>`{}` |
| `wayslate_where` | Report current host probes, OS identity, and configured peer reachability. Review host observations before sharing this output.<br>`{}` |
| `wayslate_fleet` | Return read-only Git inventory across registered repositories. Reads the default projects.toml. For a custom registry use the CLI with --registry.<br>`{}` |
| `wayslate_team_status` | Compare local and remote-tracking user branches and team continuity receipts. Inspect the report for conflicts even if the tool succeeds. Remote-tracking refs reflect the last fetch.<br>`{"repo": ".", "include_remote": true}` |

Try the read-only resources `wayslate://START_WITH_AI.md`, `wayslate://core/CORE_RULES.md` and `wayslate://skills/diagnose`. Your personal rules are at `wayslate://home/rules/user.md` unless the server runs with `--shared-only`. Use the client’s resource list to see the available names.

## Client configuration example (JSON)

```text
{
  "mcpServers": {
    "wayslate": {
      "command": "wayslate",
      "args": ["mcp"]
    }
  }
}
```

## Optional terminal client: GenX (`clients/genx/`)

`clients/genx` is a reference client from Generation 10, built around its `PreDisplayController`. It is in no package, so it needs a source checkout, and a POSIX system such as Linux or macOS. It is not developed further. Every model answer is published only after a verified compare-and-swap (CAS) checkpoint and readback, or after verifying that the turn requires no writes.

```text
# Default adapter is Claude Code; set GENX_ADAPTER=codex for Codex
clients/genx/genx init --scope sandbox-demo
clients/genx/genx ask "What is recorded for this scope?"
clients/genx/genx chat
clients/genx/genx grant work off     # revoke write grant while preserving stored context
clients/genx/genx reconcile          # complete partial write after restoring grant
```
