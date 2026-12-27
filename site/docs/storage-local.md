# Local folders, NAS and S3

> Use plain folders, Obsidian vaults, CAD project folders, Nextcloud (WebDAV) or S3 buckets with versions. No Git needed.

- **For:** People who keep files on a computer, a home server or a bucket.
- **You get:** A connector file that passes `wayslate doctor`.

HTML page: `storage-local.html`

## Choosing a non-Git storage backend

The three kinds differ in how Wayslate notices that a file changed and how you approve an edit:

| Backend type | Freshness token | Approval mode | Best for |
| --- | --- | --- | --- |
| `local_fs` / `obsidian_vault` | `mtime_and_sha256` | `human_diff_review` | Local writing folders, Obsidian vaults, CAD/architecture studios, air-gapped hosts. |
| `nextcloud_webdav` | `http_etag` | `versioned_snapshot` | Self-hosted NAS or family/team Nextcloud servers. |
| `s3_compatible` | `s3_version_id` | `proposal_folder` | AWS S3, MinIO, or Cloudflare R2 buckets with object versioning enabled. |

## Example: local folder or Obsidian vault

A folder of your own or an Obsidian vault needs no sign-in (`auth.mode: "none"`). Wayslate compares a fingerprint of each file (SHA-256), so it notices an outdated copy even without Git:

```text
{
  "schema_version": "wayslate-storage-connector/v1",
  "connector_id": "studio-local",
  "backend_type": "local_fs",
  "domain": "architecture",
  "root_locator": "~/Documents/studio-context",
  "approval_mode": "human_diff_review",
  "write_policy": "propose_only",
  "freshness_token_kind": "mtime_and_sha256",
  "capabilities": {
    "versioning": false,
    "atomic_cas": false,
    "offline_cache": true,
    "branch_review": false,
    "binary_attachments": true
  },
  "auth": { "mode": "none" }
}
```

## Validating any connector manifest

```text
# Save the JSON above as storage-connector.json in the studio-context folder
wayslate doctor ~/Documents/studio-context
```

**Security note:** Never embed passwords, WebDAV tokens, or S3 secret keys inside `storage-connector.json`. Reference an OS keyring entry or environment variable via `auth.credential_ref`; inline secrets fail `wayslate doctor` automatically.

## Search an Obsidian vault

For a vault on this computer you need no connector. `wayslate start` knows a vault by its `.obsidian` folder. It writes nothing into the vault, puts its own files in a folder next to it, and registers the vault as a place to search. So no `AI_BOOTSTRAP` or `RULES` note shows up in your Graph View.

### 1. Create the companion folder

```text
# Creates ~/Notes-context next to the vault and writes nothing into the vault
wayslate start ~/Notes
```

The folder next to it is the default for a vault, also when the vault holds scripts. `--layout inline` puts the files into the vault instead.

The new folder has a `CONTEXT.toml` that names the vault as a source:

```text
[[sources]]
id = "notes-vault"
project = "notes"
repository = "Notes"
path = "../Notes"
role = "obsidian_vault"
```

### 2. Choose what stays out

The source above only names the folder. What makes it searchable is a table in `config/knowledge.toml` of your Wayslate home, and `start` writes that too. Add `exclude_tags` to it if you want to keep some notes out:

```text
[roots.notes-vault]
path = "/home/sam/Notes"
visibility = "private"
owner = "sam"
include = ["*.md"]
exclude = [".obsidian/*", ".trash/*"]
exclude_tags = ["private", "draft"]
```

- **`.obsidian/` and `.trash/` stay out by themselves.** Wayslate skips every folder whose name starts with a dot.
- **`exclude_tags`** leaves out notes with one of these tags in their properties (`tags` in the frontmatter). `private` also covers `private/diary`. A `#private` in the text of a note does not count. Wayslate `0.25.0` and older ignore this key, so upgrade every copy that uses the same home first.
- **To leave out a folder,** add it to `exclude`, such as `"Templates/*"`.

### 3. Ask from the vault or from the companion

```text
cd ~/Notes
wayslate index update
wayslate ask "When do we plant the tomatoes?"
wayslate ask "What did I decide about the garden?" --since 7d
```

An answer can use the vault, the companion folder and your home. Each passage names its note and its lines, such as `notes-vault:Garden%20plan.md:L5-L7`.

### How it reads your links

- **`[[Suppliers]]`, `[[garden/Suppliers]]` and `[[Suppliers#Seeds]]`** bring the linked note or the passage below that heading along with a hit. `[[Suppliers|our shops]]` and `![[Suppliers]]` work too.
- **An alias counts as a name.** With `aliases: [Spring plan]` in the properties of a note, `[[Spring plan]]` leads there.
- **Backlinks:** up to two notes that link to a hit come along, marked `BACKLINK`, when the budget has room.
- **Two notes with the same name** are no link. Write the folder, as in `[[garden/Suppliers]]`.

Wayslate only reads the vault. It does not edit notes, and it does not run plugins or Dataview queries. [Local search and citations](knowledge.md) has the details, and [the MCP guide](mcp-integration.md#reach-your-files-from-other-devices) shows how to reach the vault from your other devices. A server with `--shared-only` serves the vault only after you change its table to `visibility = "shared"` and run `wayslate index update`. The notes with an excluded tag stay out there too.
