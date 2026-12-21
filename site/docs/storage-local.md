# Local folders, NAS and S3

> Run Wayslate over plain local directories, Obsidian vaults, CAD studios, Nextcloud/WebDAV, or versioned S3 buckets without Git.

HTML page: `storage-local.html`

## Choosing a non-Git storage backend

| Backend Type | Freshness Token | Approval Mode | Best For |
| --- | --- | --- | --- |
| `local_fs` / `obsidian_vault` | `mtime_and_sha256` | `human_diff_review` | Local writing folders, Obsidian vaults, CAD/architecture studios, air-gapped hosts. |
| `nextcloud_webdav` | `http_etag` | `versioned_snapshot` | Self-hosted NAS or family/team Nextcloud servers. |
| `s3_compatible` | `s3_version_id` | `proposal_folder` | AWS S3, MinIO, or Cloudflare R2 buckets with object versioning enabled. |

## Example: Local folder or Obsidian vault

Single-user folders and Obsidian vaults need zero authentication (`auth.mode: "none"`). Wayslate hashes file bytes with SHA-256 so stale reads are still detected without Git:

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
