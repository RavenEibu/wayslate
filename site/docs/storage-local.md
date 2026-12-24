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
