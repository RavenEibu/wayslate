# Personal Google Drive example: Household Budget and Operations (No Git)

Synthetic non-Git workspace showing how any person can run Wayslate in Google Drive (or Dropbox, Notion, OneDrive, or a local folder) with zero terminal setup.

## Structure

- `AI_BOOTSTRAP.md`: Single entry point for any AI client (web chat, OpenCode, GitHub Copilot, OpenRouter client, or local model).
- `RULES.md`: Standing personal rules confirmed by the owner.
- `CONTEXT.md`: Compact current state updated after every material turn.
- `SKILLS.md`: Reusable checklists and workflows grown from repeated tasks.
- `PROPOSALS.md`: Pending rule, skill, or canonical edits awaiting explicit human confirmation.
- `storage-connector.json`: Optional `wayslate-storage-connector/v1` manifest binding Google Drive mounts and provider connectors with zero inline secrets.
- `Tasks/<task-slug>/current.md`: Self-contained task capsules for focused workstreams.
- `Tasks/<task-slug>/candidates/`: Draft artifacts proposed by AI before owner approval.

## How to test locally

```sh
wayslate check examples/personal-gdrive
wayslate doctor examples/personal-gdrive
wayslate slice examples/personal-gdrive/CONTEXT.md --outline
```

`check` passes and warns that `AI_BOOTSTRAP.md` does not mention `CONTEXT.toml` (`CRITICAL_MARKER_MISSING`). That is expected: a chat workspace has no such file.
