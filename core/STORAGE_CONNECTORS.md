# Storage Connectors (BYO-Storage)

Wayslate is **BYO-AI and BYO-Storage**. Your knowledge, rules, decisions, and learning history live in storage **you own**.

**When you need this guide:** you want your workspace in a cloud drive, wiki or bucket, or you are writing a driver. **Without commands** (in a chat), the assistant opens it only then, and uses the storage tools your chat already has. With commands, **Wayslate Lite** works on a plain local folder and needs no connector, and **Wayslate Full** adds the `storage-connector.json` manifest, its checks and the reference drivers below. The files are the same in every case.

- **Git** is the default reference backend for software, infrastructure, and multi-user PR-reviewed workflows.
- **Other storage backends** (local folders, **Google Drive** for personal finance spreadsheets and receipts, Dropbox, SharePoint, Notion, Confluence, Airtable, Nextcloud/WebDAV, S3-compatible buckets, Obsidian vaults, or custom MCP/CLI drivers) connect to the same Wayslate core through the **Storage Connector Contract** (`contracts/storage-connector.schema.json`).

```text
ANY AI (Web Chats · OpenCode · Copilot · OpenRouter · Local models)
        │
        ▼
  WAYSLATE CORE (AI_BOOTSTRAP · CORE_RULES · Router · Gates · Learn/Ask)
        │
        ▼
  STORAGE CONNECTOR CONTRACT (wayslate-storage-connector/v1)
   ├── git              (reference backend: commit SHA, branches, PR merges)
   ├── local_fs         (plain folder or Obsidian vault: sha256 + proposal folder)
   ├── google_drive     (Drive folder + Sheets/PDFs/Markdown: revisionId + staging)
   ├── nextcloud_webdav (self-hosted NAS/WebDAV: ETag + versioned snapshots)
   └── s3_compatible    (object storage / buckets: VersionId + immutable receipts)
```

## 1. Connector Primitives

Every storage connector implements six minimal, deterministic operations so Wayslate's core invariants (`FRESHNESS`, `SAFE_WRITE`, `EVIDENCE`, and human-governed learning) hold regardless of where files live:

| Primitive | Purpose | Invariant preserved |
|---|---|---|
| `list(root, filter)` | Bounded enumeration of declared surfaces (`CONTEXT.toml`, rules, data artifacts). | No unbounded whole-drive scans. |
| `read(locator)` | Read text or export structured representation (for example CSV/Markdown view of a Google Sheet) with exact locator and revision token. | Citations carry locator + revision token. |
| `stat_revision(locator)` | Return current revision token (`git_commit_sha`, `drive_revision_id`, `http_etag`, `s3_version_id`, or `content_sha256`). | Freshness gate blocks stale writes fail-closed. |
| `stage_proposal(proposal)` | Write a candidate lesson, rule edit, or data patch into the staging surface (`proposals/` in the reference drivers, or a draft branch/folder) without mutating live canonical truth. | `CANDIDATE != ACCEPTED`; human approves before apply. |
| `commit_approved(proposal_id, target, expected_revision)` | Apply a human-approved change to the target path with compare-and-swap on `expected_revision` and read back the new revision token. | `CLAIM_STRENGTH <= EVIDENCE_STRENGTH`. |
| `sync_cache(local_cache_dir)` | Optional read-only mirror into `.wayslate-state/`. Register the copy as a search root in `config/knowledge.toml`, and `wayslate ask` finds its text offline with deterministic BM25/FTS5 citations. | Derived index stays rebuildable and disposable. |

### Included reference drivers

`tools/storage_connector.py` contains the manifest validator and two hardened Python **reference drivers**: `LocalFsConnector` (`local_fs`, `obsidian_vault`, a checked-out `git` folder) and `WebDavConnector` (`nextcloud_webdav`). Use them from Python or as a model for your own. They are not a sync service, no `wayslate` command writes through them, and every other backend needs your own client or MCP server.

> In `0.27.0` the two drivers and the `approve` command move to an example in the repository, and no package carries them any more. They stay here in every `0.26.x`. The manifest validator stays, because `wayslate doctor` uses it.

- **Operator approval:** `commit_approved` writes nothing without a receipt for the exact connector, storage root, operation, target path, expected target revision, proposal SHA-256 and decision. Each receipt works once and expires after five minutes. An operator issues it from a terminal with `python3 tools/storage_connector.py approve MANIFEST PROPOSAL TARGET`, or a trusted adapter calls `issue_approval_receipt`. Both refuse to run inside a detected agent session.
- **Approval state:** receipts live outside the storage root, in `--state`, `$WAYSLATE_STORAGE_APPROVALS` or `.wayslate-state/storage-approvals` under the Wayslate home. This is a file, not a signature: a process with write access to that directory can forge one. Run agents under an account without that access when the approval must hold against them.
- **Recovery:** the driver archives the approved bytes under `applied/` after reading the target back. If it stops in between, the same call finishes the archive without writing the target again. A proposal edited after approval is kept.
- **WebDAV:** writes use strong ETags. Listing walks one level at a time within limits for depth, collections, bytes and time, and fails rather than return a partial result.
- **Cache:** `sync_cache` requires `capabilities.offline_cache: true`. It removes files that disappeared from the source only when it copied them itself and nobody edited the copy.

### Storage boundary policy

The optional `storage_boundary` field declares where content handled by a connector may physically reside:

| Value | Content may be persisted | Conflicts to reject |
|---|---|---|
| `CLOUD_ONLY` | Only in the remote backend; transient in-memory processing is allowed | `local_cache_dir`, `capabilities.offline_cache: true`, `local_fs` or `obsidian_vault` backends |
| `LOCAL_ONLY` | Only on the local device; no upload or sync to a remote service | Hosted backends, remote `root_locator` or push targets |
| `NO_REMOVABLE_MEDIA` | Local fixed disks and remote backends; never removable media | Root or cache paths on removable devices |
| `UNRESTRICTED` | No boundary declared (same as omitting the field) | None |

The field is a declarative policy, not an enforcement mechanism or data-loss prevention. Tooling that detects a conflict with the declared value must fail closed; absence of a detected conflict does not prove compliance. It governs storage only: what may be sent to a model for inference is a separate decision (see `PRIVACY_PROJECTION.md`).

## 2. Example: Personal Finance on Google Drive

Many personal workflows live outside Git, such as **personal finance** stored on **Google Drive**:

- **Live artifacts on Drive:** monthly budget Google Sheets, exported bank CSVs, tax PDFs, and Markdown decision logs (`context.md`, `AI_BOOTSTRAP.md`, `CONTEXT.toml`).
- **Connector config (`storage-connector.json`):**
  - `backend_type: "google_drive"`
  - `root_locator: "gdrive://folder/personal-finance-root"`
  - `approval_mode: "proposal_folder"` (agents stage suggested budget updates, category rules, or lessons under `proposals/` instead of overwriting live spreadsheets)
  - `freshness_token_kind: "drive_revision_id"`
  - `auth.mode: "oauth_external_connector"` (OAuth lives in the Drive MCP runtime; zero tokens inside Wayslate files)
  - `local_cache_dir: "~/.wayslate/.wayslate-state/cache/finance-gdrive"` (optional local mirror for `wayslate ask`)
- **Daily flow:**
  1. The user asks any AI (*"How much did fixed expenses grow this quarter?"*).
  2. Wayslate routes to the `finance-gdrive` connector, checks the current Drive `revisionId`, reads the relevant sheets/CSV exports, and answers with exact file + revision citations.
  3. On any material turn, the agent updates the working `CONTEXT` doc in place (keeping `data_artifacts` read-only and live spreadsheets untouched; if the whole Drive mount is `read_only`, it emits a copy-ready delta).
  4. If a new categorization rule or recurring procedure appears, the agent proactively asks in natural language whether to save it to `RULES`/`SKILLS` (or stages it under `proposals/` when `write_policy` is `propose_only`).

## 3. Cross-Client Connector Convergence (MCP & Native Tools)

Wayslate does **not** need to re-implement proprietary API clients for every cloud service. Modern AI clients (OpenCode, GitHub Copilot, OpenRouter-backed agents, desktop/web AI apps, IDE agents, and local MCP hosts) converge on the **Model Context Protocol (MCP)** (`stdio` and Streamable HTTP + OAuth) alongside local filesystem tools:

| Storage Backend | Standard Connector / Transport | Example Endpoint or Driver |
|---|---|---|
| **Git / GitHub / GitLab** | Native `git` CLI + forge MCP servers | GitHub MCP, GitLab MCP, local `git` |
| **Google Drive / Docs / Sheets** | Hosted OAuth connector or Drive MCP | `drivemcp.googleapis.com/mcp/v1` or stdio Drive MCP |
| **Dropbox / SharePoint / OneDrive** | Vendor MCP or OAuth app connector | `mcp.dropbox.com/mcp`, SharePoint connector |
| **Notion / Confluence** | Vendor Streamable HTTP MCP | `mcp.notion.com/mcp`, `mcp.atlassian.com` |
| **Airtable / Structured Bases** | Vendor MCP or REST/stdio bridge | `mcp.airtable.com/mcp` |
| **Local Folder / Obsidian / NAS / S3** | Native filesystem tools or stdio MCP | Local FS, WebDAV/Nextcloud, S3 MCP |

Because any MCP-capable client or local agent can expose the same storage, **any storage works with Wayslate as long as it maps Wayslate's six structural analogues**:

| Wayslate Surface | Git (reference) | Cloud Drives (Google Drive, Dropbox, SharePoint) | Wikis (Notion, Confluence) | Structured Tables (Airtable) | Local / Obsidian / NAS |
|---|---|---|---|---|---|
| **Entry (`AI_BOOTSTRAP`)** | `AI_BOOTSTRAP.md` | `AI_BOOTSTRAP.md` or pinned Doc | Pinned root page `AI_BOOTSTRAP` | `meta` table / readme view | `AI_BOOTSTRAP.md` |
| **Router (`CONTEXT.toml`)** | `CONTEXT.toml` | `CONTEXT.toml` or folder index doc | Root index database / page tree | Registry table | `CONTEXT.toml` |
| **Freshness token** | `git_commit_sha` | `drive_revision_id` / `content_sha256` / `http_etag` | `wiki_page_version` | `record_modified_time` | `mtime_and_sha256` |
| **Citation format** | `path#L10-L20@SHA` | `fileId#sheet!A1:D20@rev` | `pageId#block@vN` | `base/table/recId@ts` | `relpath#L10-L20@sha256` |
| **Safe staging** | Branch + PR / `proposals/*.patch` | `proposals/` folder or draft/suggestion copy | Draft child page (`status = Candidate`) | `proposals` table (`Pending`) | `learning/proposals/` + diff |
| **Human apply** | Merge PR / `wayslate apply` | Human accepts/moves proposal into live file | Human flips `Candidate -> Canonical` | Human approves row into live table | Human applies patch/diff |

## 4. Security and Privacy Boundaries

- **Zero inline credentials:** `storage-connector.schema.json` enforces a symbolic-reference pattern (`env:`, `keyring:`, `mcp:`, `oauth:`, `ssh:`) on `auth.credential_ref`. Raw API keys, OAuth tokens, and passwords fail schema validation.
- **No silent mutations:** Backends without native Git pull requests (`local_fs`, `google_drive`, `nextcloud_webdav`, `notion`, `airtable`) enforce human review through `proposal_folder`, `draft_page_status`, `versioned_snapshot`, or `human_diff_review` before `commit_approved` mutates live `data_artifacts` or canonical records. Working `CONTEXT` updates are scoped only to the `context_state` surface when writable.
- **Swappable storage:** Moving a project from a local folder to Google Drive or Git changes only the connector manifest, leaving your rules, skills, and AI provider adapters untouched.
