# Storage overview

> Keep your context, documents, spreadsheets and rules in any storage your assistant can reach.

- **For:** People deciding where their files should live.
- **You get:** What works today, what needs your own connector, and how an edit gets approved.

HTML page: `storage-overview.html`

**Bring your own storage**

Your files can stay where they are. Git is Wayslate’s reference backend for code and pull requests. Personal finance on Google Drive, CAD folders on a local NAS, Obsidian vaults, Dropbox, SharePoint, Notion, Confluence, Airtable, and S3 buckets work with the same files and rules.

**Do you need this page?** **Without commands** (in a chat), your assistant uses the storage tools the chat already has. With commands, **Wayslate Lite** works in a plain local folder, and connectors and their checks belong to **Wayslate Full**. The files are the same in all three.

<a id="what-works-with-the-included-drivers"></a>

## What works with the example drivers?

The repository has [two Python drivers as an example](https://github.com/RavenEibu/wayslate/tree/main/examples/storage-connector) to run from a checkout or to copy. Their `open_connector` function handles `local_fs`, `obsidian_vault` and checked-out `git` folders as local files. It also supports `nextcloud_webdav`. A Git URL can describe the project, but the local driver needs a directory on disk. For Drive, S3 and other services, connect your own client or provide an export.

A connector starts as a manifest, `storage-connector.json`: a small file that says where the files are, how changes get approved and how to notice that a file changed. A manifest describes intended behavior. Saving one does not sign you in, grant file access or sync documents. Test with a synthetic document first. Read its current revision, propose an edit and check that the original stays unchanged until approval. If the source changed in the meantime, read it again before applying anything.

`wayslate doctor` checks the manifest. The example drivers are hardened reference code, not a background sync service: no `wayslate` command writes through them, and since `0.27.0` no package carries them. `commit_approved` refuses to write until an operator records a single-use receipt from a terminal:

```text
python3 examples/storage-connector/storage_connector_drivers.py approve storage-connector.json update-01.md context.md
```

The receipt covers those exact proposal bytes, that target and its current revision. It expires after five minutes and lives outside the storage folder. An agent running under your own account could still write files there, so deny it access to the approval directory when the approval must hold against the agent itself.

## Six connector primitives

This part is for people who build a connector. Every manifest follows `contracts/storage-connector.schema.json` (`wayslate-storage-connector/v1`), and every connector provides the same six operations:

| Operation | What it does | What it guarantees |
| --- | --- | --- |
| `list(root, filter)` | Lists the places you declared, within limits you set. | It never scans a whole drive. |
| `read(locator)` | Reads Markdown or an export (CSV or a view of a sheet) at an exact place. | A citation names the place and the revision. |
| `stat_revision(locator)` | Tells which revision is current (`SHA`, `revisionId`, `ETag`, `sha256`). | A write based on an old revision is refused. |
| `stage_proposal(proposal)` | Saves a suggested edit or lesson in a place for drafts. | Live files stay as they are until you approve. |
| `commit_approved(id, rev)` | Applies a change that a person approved, after checking the revision, and reads it back. | It reports only what it could verify (`CLAIM_STRENGTH <= EVIDENCE_STRENGTH`). |
| `sync_cache(dir)` | Copies read-only exports into `.wayslate-state/`. Then register the copy as a [search root](knowledge.md), and `wayslate ask` finds its text. Needs `capabilities.offline_cache: true`. | It removes only the copies it made itself and nobody edited. |

## MCP convergence and storage analogues

Many AI clients (OpenCode, GitHub Copilot, OpenRouter agents, web/desktop chats, IDE assistants, and local MCP hosts) can already reach your storage through the **Model Context Protocol (MCP)** or through local file tools. The details depend on the client and the connector. Wayslate uses those connectors and adds none of its own for each cloud. Any storage works if it can play these five roles:

| Role | Git (reference) | Cloud drives (Drive / Dropbox / SharePoint) | Wikis (Notion / Confluence) | Tables (Airtable) |
| --- | --- | --- | --- | --- |
| **Entry**<br>What an AI reads first | `AI_BOOTSTRAP.md` | `AI_BOOTSTRAP.md` / pinned Doc | Pinned root page | `meta` table |
| **Router**<br>The map of projects | `CONTEXT.toml` | Folder index / `CONTEXT.toml` | Root database / page tree | Registry table |
| **Freshness**<br>How to notice a change | `git_commit_sha` | `drive_revision_id` / `ETag` | `wiki_page_version` | `record_modified_time` |
| **Staging**<br>Where drafts wait | Branch + PR / `proposals/` | `proposals/` folder or draft copy | Draft page (`Candidate`) | `proposals` table |
| **Human apply**<br>How you accept one | Merge PR / `wayslate apply` | Accept or move into live file | Flip `Candidate → Canonical` | Approve row to live table |

## Standard connector bindings

- `git`: Native `git` CLI and GitHub/GitLab MCP across any client.
- `google_drive`: Official Drive MCP (`drivemcp.googleapis.com/mcp/v1`) or hosted/stdio Drive connectors.
- `dropbox` and `sharepoint_onedrive`: Vendor MCP/app connectors (`mcp.dropbox.com/mcp`, SharePoint connector).
- `notion`, `confluence`, and `airtable`: Vendor Streamable HTTP MCP endpoints (`mcp.notion.com/mcp`, `mcp.atlassian.com`, `mcp.airtable.com/mcp`).
- `local_fs`, `obsidian_vault`, `nextcloud_webdav`, `s3_compatible`: Local filesystem tools or stdio MCP servers with SHA-256, ETag, or VersionId checks.
