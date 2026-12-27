# examples

Synthetic examples only (no real people, companies or hosts):

- `individual/`: one person, personal notes and decisions (Git-backed).
- `personal-lite/`: a personal agenda and weekly tasks in the Lite profile, four short files with an `AI_BOOTSTRAP.md` under 1,000 bytes. For a small local model, add the starter [`templates/cards.toml`](../templates/cards.toml) as `rules/cards.toml`.
- `personal-gdrive/`: non-Git personal workspace on Google Drive with the 5 zero-CLI starter files, `Tasks/`, and a validated `storage-connector.json` manifest.
- `creative/`: a creative project (music, writing).
- `team/`: several users with per-user branches, human-approved merges, and self-contained multi-task folders (`tasks/<id>/current.md` + `candidates/`).
- `architecture/`: building architecture (CAD) work with domain skills.
- `storage-connector/`: no workspace, but a Python script with drivers for a local folder and WebDAV that write only what a person approved. See its [README](storage-connector/README.md).
