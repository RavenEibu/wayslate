# Storage overview

> Store Wayslate context, documents, spreadsheets, and rules in any storage backend your assistant can access.

HTML page: `storage-overview.html`

**ARCHITECTURAL PRINCIPLE // BYO-STORAGE**

Git is Wayslate’s reference backend for code and pull requests. Personal finance on Google Drive, CAD folders on a local NAS, Obsidian vaults, Dropbox, SharePoint, Notion, Confluence, Airtable, and S3 buckets plug into the same Wayslate core.

**Do you need this page?** With **Wayslate Portable**, your chat uses the storage tools it already has. **Wayslate Lite** works in a plain local folder. Connectors and their checks belong to **Wayslate Full**. The files are the same in all three.

## What works with the included drivers?

The Python `open_connector` function handles `local_fs`, `obsidian_vault` and checked-out `git` folders as local files. It also supports `nextcloud_webdav`. A Git URL can describe the project, but the local driver needs a directory on disk. For Drive, S3 and other services, connect your own client or provide an export.

A manifest describes intended behavior. Saving one does not sign you in, grant file access or sync documents. Test with a synthetic document first. Read its current revision, propose an edit and check that the original stays unchanged until approval. If the source changed in the meantime, read it again before applying anything.

These drivers are hardened Python reference code, not a background sync service. No `wayslate` command writes through them. `commit_approved` refuses to write until an operator records a single-use receipt from a terminal:

```text
python3 tools/storage_connector.py approve storage-connector.json update-01.md context.md
```

The receipt covers those exact proposal bytes, that target and its current revision. It expires after five minutes and lives outside the storage folder. An agent running under your own account could still write files there, so deny it access to the approval directory when the approval must hold against the agent itself.

## Six connector primitives

Every storage backend is declared with `contracts/storage-connector.schema.json` (`wayslate-storage-connector/v1`) and maps six deterministic operations:

| Primitive | Responsibility | Guarantee |
| --- | --- | --- |
| `list(root, filter)` | Enumerate declared surfaces within explicit bounds. | No unbounded whole-drive scans. |
| `read(locator)` | Read Markdown or structured exports (CSV/Sheet view) with exact locator. | Citations include locator and revision token. |
| `stat_revision(locator)` | Return backend revision token (`SHA`, `revisionId`, `ETag`, `sha256`). | Freshness gate blocks stale writes. |
| `stage_proposal(proposal)` | Write candidate edits or lessons into a staging surface. | Live files stay untouched until approved. |
| `commit_approved(id, rev)` | Apply a human-approved change with expected revision check and readback. | `CLAIM_STRENGTH <= EVIDENCE_STRENGTH`. |
| `sync_cache(dir)` | Mirror read-only exports into `.wayslate-state/` for local FTS5 search. Needs `capabilities.offline_cache: true`. | Removes only unedited copies it made itself. |

## MCP convergence and storage analogues

Many modern AI clients (OpenCode, GitHub Copilot, OpenRouter agents, web/desktop chats, IDE assistants, and local MCP hosts) support the **Model Context Protocol (MCP)** alongside local filesystem tools (exact transport and authentication depend on the client and connector). Wayslate uses those existing connectors instead of bundling custom cloud SDKs. Any storage works as long as it maps these workspace roles:

| Wayslate Surface | Git (Reference) | Cloud Drives (Drive / Dropbox / SharePoint) | Wikis (Notion / Confluence) | Tables (Airtable) |
| --- | --- | --- | --- | --- |
| **Entry** | `AI_BOOTSTRAP.md` | `AI_BOOTSTRAP.md` / pinned Doc | Pinned root page | `meta` table |
| **Router** | `CONTEXT.toml` | Folder index / `CONTEXT.toml` | Root database / page tree | Registry table |
| **Freshness** | `git_commit_sha` | `drive_revision_id` / `ETag` | `wiki_page_version` | `record_modified_time` |
| **Staging** | Branch + PR / `proposals/` | `proposals/` folder or draft copy | Draft page (`Candidate`) | `proposals` table |
| **Human apply** | Merge PR / `wayslate apply` | Accept or move into live file | Flip `Candidate → Canonical` | Approve row to live table |

## Standard connector bindings

- `git`: Native `git` CLI and GitHub/GitLab MCP across any client.
- `google_drive`: Official Drive MCP (`drivemcp.googleapis.com/mcp/v1`) or hosted/stdio Drive connectors.
- `dropbox` and `sharepoint_onedrive`: Vendor MCP/app connectors (`mcp.dropbox.com/mcp`, SharePoint connector).
- `notion`, `confluence`, and `airtable`: Vendor Streamable HTTP MCP endpoints (`mcp.notion.com/mcp`, `mcp.atlassian.com`, `mcp.airtable.com/mcp`).
- `local_fs`, `obsidian_vault`, `nextcloud_webdav`, `s3_compatible`: Local filesystem tools or stdio MCP servers with SHA-256, ETag, or VersionId checks.
