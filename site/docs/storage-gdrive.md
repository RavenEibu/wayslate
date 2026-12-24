# Google Drive

> Use Google Drive for personal finance, spreadsheets, receipts and documents, without Git.

- **For:** People who keep budgets, receipts and documents in Google Drive.
- **You get:** A Drive folder where the AI proposes changes and you accept them.
- **You need:** An AI client that can reach your Drive.

HTML page: `storage-gdrive.html`

## Personal finance on Google Drive

Monthly budgets, expense sheets, bank CSV exports, tax PDFs, and spending rules usually live in Google Drive so you can edit them from phone or desktop. Use a client with an authorized Drive connector. Check that it can read the intended folder and expose revisions. If it cannot, upload a dated export and review changes manually.

## Example finance connector manifest

```text
{
  "schema_version": "wayslate-storage-connector/v1",
  "connector_id": "finance-gdrive",
  "backend_type": "google_drive",
  "display_name": "Personal Finance (Google Drive)",
  "domain": "finance",
  "root_locator": "gdrive://folder/personal-finance-root",
  "local_cache_dir": "~/.wayslate/.wayslate-state/cache/finance-gdrive",
  "connector_driver": "mcp:google-drive",
  "provider_bindings": {
    "opencode": "mcp:google-drive",
    "copilot": "mcp:google-drive",
    "generic_mcp": "https://drivemcp.googleapis.com/mcp/v1"
  },
  "approval_mode": "proposal_folder",
  "write_policy": "propose_only",
  "freshness_token_kind": "drive_revision_id",
  "capabilities": {
    "versioning": true,
    "atomic_cas": false,
    "offline_cache": true,
    "branch_review": false,
    "binary_attachments": true,
    "change_feed": true
  },
  "auth": {
    "mode": "oauth_external_connector",
    "credential_ref": "keyring:wayslate/finance-gdrive"
  },
  "mounts": [
    { "surface": "bootstrap",      "path": "AI_BOOTSTRAP.md" },
    { "surface": "data_artifacts", "path": "ledgers/", "read_only": true },
    { "surface": "proposals",      "path": "proposals/" }
  ]
}
```

## Safety without Git branches

- Your Google sign-in stays in the Drive connector or in your computer's keyring (`oauth_external_connector`). A token written in the file fails the check of `wayslate doctor`.
- Before citing or staging an update, ask the connector for the current revision. Treat an unavailable revision as unverified.
- The assistant writes suggested budget changes, category rules and lessons in `proposals/` (or `PROPOSALS.md`). It does not edit your live spreadsheets.
- For local search, keep reviewed exports in a separate folder and [register it as a root](knowledge.md). Include `*.csv` explicitly for plain text CSV files. Local citations identify the exported bytes. Check the live revision in Drive before acting.

## Runnable synthetic example

Inspect `examples/personal-gdrive/` for a complete non-Git workspace with the 5 starter files, a self-contained `Tasks/2026-q4-tax-prep/` folder, and a validated `storage-connector.json`:

```text
wayslate doctor examples/personal-gdrive
wayslate slice examples/personal-gdrive/CONTEXT.md --outline
```
