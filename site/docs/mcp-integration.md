# MCP server and AI clients

> Let your AI app search files, read skills and check a workspace through 18 MCP tools. Works with any MCP client.

- **For:** People whose AI app supports MCP, such as an editor or a desktop assistant.
- **You get:** Your app connected to Wayslate, with the limits you choose.
- **You need:** An MCP client, and `wayslate` or `wayslate.pyz`.

HTML page: `mcp-integration.html`

**In plain words: what is MCP?**

MCP is a common plug that lets an AI app use tools on your computer. With it, your assistant can search your files, read skills and check a workspace by itself. You can use Wayslate without it. A chat and a folder are enough.

With MCP, the model decides when to use a tool. To run a check every time, use [hooks](client-hooks.md) if your client has them.

**Small window?** The list of the 18 tools takes 7,182 bytes as JSON, and the instructions that the server sends at the start another 1,780: 8,962 bytes in all. Most apps send them with every request. With `--profile lite`, the list has the 5 everyday tools and 2,377 bytes, 4,173 in all. With `--shared-only`, it has 7 tools and 2,895 bytes, and with both 4 tools and 2,089 bytes. Measured on `0.27.0`. The command line or hooks leave even more room. See [how much a model reads first](local-models.md#how-much-it-reads-first).

## Connect a desktop client

`wayslate connect --all --dry-run` previews the server together with skills, rules and [hooks](client-hooks.md), for every client on this computer. The commands below are for the server alone.

Start with local stdio. The client launches the process and sends requests on standard input. Running `wayslate mcp` by itself can look idle because it is waiting for those requests.

```text
wayslate mcp --install vscode --dry-run
```

Review the destination and entry before writing. The preview shows only the Wayslate entry, never your other servers or their credentials. Run `wayslate mcp --install vscode` in the intended project to write `.vscode/mcp.json`. Restart the client, then ask it to list active skills and read `diagnose`. Expect the procedure text. To undo the entry, preview `wayslate mcp --uninstall vscode --dry-run`, then repeat without the preview flag.

The same command works for every supported client: `antigravity` (`~/.gemini/config/mcp_config.json`), `claude-code` (or `claude`), `claude-desktop`, `codex`, `copilot` (same as vscode), `cursor`, `gemini-cli` (`~/.gemini/settings.json`), `opencode`, `vscode`, `windsurf` and `zed`. For any other MCP client, use the JSON example at the end of this page. When you run the install from `wayslate.pyz`, the entry starts that same file with the current Python. Use `--command` with the absolute executable path if the client cannot find Wayslate, and `--command-arg` for anything that must come before `mcp`. Use the same `--config-path` override for install and removal. The entry goes where the client itself looks, so `CLAUDE_CONFIG_DIR`, `CODEX_HOME`, `GEMINI_CLI_HOME` and, for OpenCode, `XDG_CONFIG_HOME` count. If an older release left an entry for OpenCode in `~/.config`, the install prints the command that removes it.

`wayslate mcp --install all` writes the entry into every client on this computer. To use a server on another device, add its address and the name of the variable that holds the token: `wayslate mcp --install cursor --url https://notes-pc.your-tailnet.ts.net/mcp --token-env WAYSLATE_MCP_TOKEN`. The file then has the name of the variable and never the token. [What each client gets](mcp-integration.md#what-each-client-gets).

**If you moved your Wayslate home,** the client has to start the server with the same `WAYSLATE_HOME`. The entry has no option for it, unlike the hooks, so a server without that variable reads `~/.wayslate`.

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

- `--allow-host NAME` accepts requests for that host name, such as the name of the server on your network. Without it, a name other than the address you gave and the loopback names gets a 403. Repeat the flag for another one. `--allow-host "*.ts.net"` accepts every name below that domain, which needs two labels or more. When the server refuses a name, it says so where you started it (`mcp: rejected Host=...`), with the flag to add. The client only reads `forbidden host`.
- `--allow-origin ORIGIN` accepts requests with that `Origin` header. It only filters. The server does not answer the preflight request of a browser, so a web page cannot use it.
- `--allow-unauthenticated` lets the server listen beyond this computer without a token. Everyone who reaches it can then use its tools. Prefer `--token-env`.

For path errors check the server’s working directory. Allowed roots include that directory, the home, the kit, configured knowledge roots and extra directories listed in `WAYSLATE_MCP_ALLOWED_ROOTS`. The working directory does not count when it is your home folder or a folder above it, such as `/`, where desktop apps often start servers. Start the server in a narrowly scoped directory. The `shared` argument of a search does not limit direct file reads. Use `--shared-only` for that.

## Reach your files from other devices

One computer keeps the files and runs the server. A laptop, a second workstation or an agent on another machine asks it over a private network: Tailscale, ZeroTier or your LAN. Decide first what they may see: with `--shared-only`, the server gives out only the [roots you marked](knowledge.md) with `visibility = "shared"`. A private root, such as the one `wayslate start` registers for one person, stays closed. Without the flag, everyone with the token reads what you can read, your personal rules included.

### Recommended: Tailscale with HTTPS

Let the server listen on this computer only, and let `tailscale serve` put HTTPS in front of it. Replace `notes-pc.your-tailnet.ts.net` with the full name of this computer, which `tailscale serve status` shows.

```text
# A long random token. Keep it like a password
export WAYSLATE_MCP_TOKEN="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"

# HTTPS for your tailnet, forwarded to port 8765 of this computer
tailscale serve --bg 8765
tailscale serve status

wayslate mcp --http 127.0.0.1:8765 --token-env WAYSLATE_MCP_TOKEN --allow-host notes-pc.your-tailnet.ts.net --shared-only
```

#### Then, on the other device

Put the same token into the variable `WAYSLATE_MCP_TOKEN` where the AI app starts, and give the app the address:

```text
# One client. Preview first, then without --dry-run
wayslate mcp --install cursor --url https://notes-pc.your-tailnet.ts.net/mcp --token-env WAYSLATE_MCP_TOKEN --dry-run

# Every client on that device
wayslate mcp --install all --url https://notes-pc.your-tailnet.ts.net/mcp --token-env WAYSLATE_MCP_TOKEN --dry-run
```

Without Wayslate there, write the entry yourself, with the header `Authorization: Bearer` and your token:

```text
{
  "mcpServers": {
    "wayslate": {
      "url": "https://notes-pc.your-tailnet.ts.net/mcp",
      "headers": { "Authorization": "Bearer YOUR_TOKEN" }
    }
  }
}
```

- **`--allow-host` is required here.** Tailscale passes on the name that the client asked for, and Wayslate answers 403 to a name that it does not know. `--allow-host "*.ts.net"` also works, and accepts any Tailscale name.
- **The first time,** Tailscale asks you to turn on HTTPS certificates. The full name of the computer then appears in a public list of certificates. Your files do not.
- **Do not use `tailscale funnel` for this.** It opens the address to the whole internet. For the same reason, a web chat in the cloud cannot reach this server: it is not in your network.
- **To stop sharing,** run `tailscale serve --https=443 off`.

### ZeroTier or another private network

ZeroTier encrypts the traffic between its members and adds no HTTPS. Listen on the address that this computer has in that network, and not on `0.0.0.0`, which would open every network it is connected to:

```text
wayslate mcp --http 10.147.17.5:8765 --token-env WAYSLATE_MCP_TOKEN --allow-host notes-pc.home.arpa --shared-only
```

Clients use `http://10.147.17.5:8765/mcp`. You need `--allow-host` only for a name. The address itself already counts.

### A plain LAN

The same command works with a LAN address, but nothing encrypts it: anyone who can listen on that network can read the token and the answers. Put a proxy with HTTPS in front, or leave the server on `127.0.0.1` and open a tunnel from the other device with `ssh -N -L 8765:127.0.0.1:8765 notes-pc`. The client then uses `http://127.0.0.1:8765/mcp`.

### What each client gets

`--install CLIENT --url URL --token-env VAR` writes the name of your variable in the form that each client reads. The token itself stays out of every file. `wayslate connect --all --url URL --token-env VAR` uses the same entries.

| Client | What the entry holds |
| --- | --- |
| `claude-code` | `Bearer ${WAYSLATE_MCP_TOKEN}` |
| `codex` | `bearer_token_env_var = "WAYSLATE_MCP_TOKEN"` |
| `cursor`, `vscode`, `copilot` and `windsurf` | `Bearer ${env:WAYSLATE_MCP_TOKEN}` |
| `gemini-cli` | `Bearer $WAYSLATE_MCP_TOKEN` |
| `opencode` | `Bearer {env:WAYSLATE_MCP_TOKEN}` |
| `antigravity` and `zed` | They read no variable in a header, so the install refuses `--token-env`. Without it, only the address is written, and you add the token in the client yourself. |
| `claude-desktop` | Its file only starts local servers, so the install refuses `--url`. Add the address in the settings of the app. |

With `all`, a client that cannot take the entry is skipped and named, and the others go on.

### Several clients at once

- **They can ask at the same time.** Each question ranks its own copy of the index in memory, so searching holds no lock, and SQLite needs no write-ahead log. After you edit files, one request refreshes the index. The others wait up to 5 seconds and then answer from the last version, marked `STALE`.
- **Check an answer against its own evidence.** Every answer shows a `Pack-ID`. Pass it to `wayslate_ask_check` as `pack_id`. Without it, the last question counts, and that can be the one of another client. The server keeps the last 64 packs.
- **One project at a time.** `project` names a knowledge root and `workspace` a folder in it. `since` takes a date or a time back from now, such as `7d`.
- **Notes of past work.** `include_journal` adds up to 5 notes of your [work journal](client-hooks.md#pick-up-work-that-was-cut-off) below the evidence. No check accepts one as a source, and a shared answer refuses them.
- **A small model on the other side?** Start the server with `--profile lite`. It offers five tools: ask, check the answer, read a part of a file, list the rules and note a lesson.

### Before you leave it running

- **Outside this computer, Wayslate refuses to start without a token,** unless you add `--allow-unauthenticated`. Do not add it.
- **One server for each person or agent** that must not see what another one asks. Everyone with the token can ask the same things. Several clients can use one server at the same time, and each one gets its own answers, its own warnings and its own `Pack-ID`. For different rights, give each server its own port and token.
- **Add `--read-only`** when nobody should write a lesson or a receipt. Then run `wayslate index update` yourself after you edit files.
- **Try it from the other device:** `GET /health` answers without a token and only shows that the server is there. A list of tools shows that the token and the name are right.

## Limit what the server can do

Two flags restrict every tool and resource, and `--profile lite` offers only the five everyday tools. Clients cannot change any of them. Combine them, or add them to an install so the client always starts the server that way.

- `--read-only` refuses every write. It removes `wayslate_learn`, lets `wayslate_journal` only show, saves no search receipt and never creates, refreshes or rebuilds the index, so nothing is written to disk. Run `wayslate index update` yourself first, and again after an upgrade such as the one to `0.26.0`, which needs a new index. Answers say `STALE` when files changed since then. Answers from the same session can still be checked.
- `--shared-only` serves the kit and the roots you marked `shared`. It hides your personal rules and skills, private roots, the learning inbox, the work journal, host details and the repository inventory. It leaves 7 of the 18 tools: `wayslate_ask`, `wayslate_ask_check`, `wayslate_slice`, `wayslate_skills_list`, `wayslate_skill_read`, `wayslate_rules_list` and `wayslate_replay`. The other eleven read your private home, or report on every file and branch of a repository, including what a shared root excludes. The working directory is readable only when it belongs to a shared root.

```text
wayslate mcp --install gemini-cli --read-only --shared-only --dry-run
```

Direct reads of a shared file return its text as written, and a file that `exclude_tags` leaves out is not read at all. Search also drops passages that point to private roots, so keep private details out of shared prose.

The server can read rules and capture lessons. It cannot approve them: saving a rule, building or applying a patch and deciding a review stay in your [terminal](learning.md).

Below, pass the JSON object as the tool’s arguments. Relative paths assume the server starts in an initialized project. For a new connection, try the two skill calls first. Only use the lesson example if you intend to save a note.

<a id="all-16-mcp-tools-exposed"></a>

## All 18 MCP tools exposed

| MCP tool | Usage and example arguments |
| --- | --- |
| `wayslate_ask` | Query the local SQLite FTS5 / BM25 index and return a byte-budgeted, cited context pack. Refreshes the index first by default. `budget` counts UTF-8 bytes of evidence, not characters. Read CURRENT passages and their citations. `project` names one knowledge root and `workspace` a folder in it. With `shared`, only that root is searched, and otherwise its sources and your home too. `since` takes a date or `7d`. Keep the `Pack-ID` for the check. `include_journal` adds work notes below the evidence. They are no evidence, and a shared answer refuses them. This replaces the last shared receipt.<br>`{"question": "lanternfish", "shared": true}` |
| `wayslate_ask_check` | Verify that an answer's citations match the latest pack receipt and are not stale. Use the same audience as the question, and the `pack_id` of its answer when several clients share the server. Without it, the last pack of that `project` or `workspace` counts. Supply `draft_text` for inline text. Check `citations_valid`. If it is false, `problem` says where and why.<br>`{"draft_path": "answer.md", "pack_id": "0f3a9c1b7d5e2468", "shared": true}` |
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
| `wayslate_journal` | Show the last notes of the [work journal](client-hooks.md#pick-up-work-that-was-cut-off) about one project, or add one line with `add` and `text`. Only you can turn the journal on. Read `CONTEXT` and the files before you continue from a note.<br>`{"action": "show", "workspace": ".", "limit": 6}` |
| `wayslate_reflect` | Gather pending lessons by topic, recent work of the project and the rules that exist, for a proposal. It only reads. Build the patch with `wayslate reflect --make-patch` in the terminal.<br>`{"workspace": ".", "since": "30d", "budget": 8192}` |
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
