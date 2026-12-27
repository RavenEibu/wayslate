# core

Provider-neutral core policies and templates for a Wayslate repository.

How the parts of the kit fit together is in [`docs/ARCHITECTURE.md`](../docs/ARCHITECTURE.md).

## Files

A text here does not enforce itself. The status says what does.

| File | Role | Status |
|---|---|---|
| `CORE_RULES.md` | The nine core rules, copied to `rules/core.md` | Followed by the model |
| `PROACTIVE_LOOP.md` | What to read, save and propose in each turn | Followed by the model |
| `AI_BOOTSTRAP.template.md` | Bootstrap that `init` and `start` write | Used by commands |
| `DISCOVERY_ROUTING.md` | Discovery ladder and stop conditions | Partly enforced by `wayslate route` |
| `STORAGE_CONNECTORS.md` | Storage of your own | Manifest checked by `wayslate doctor` |
| `PRIVACY_PROJECTION.md` | Sharing evidence without private values | Enforced by `wayslate privacy-check` |
| `SAFE_WRITE.md` | How to write after authorization | Partly enforced by `wayslate check` |
| `EVIDENCE.md`, `FRESHNESS.md` | Limits on claims, and on old state | Checked only in `wayslate replay` |
| `AUTHORITY.md`, `CONVENTIONS.md`, `EXECUTION_TOPOLOGY.md`, `TOOLING_BASELINE.md`, `FRAMEWORK.md` | Reference texts | Guidance |
| `RESPONSE_CHECKPOINT.md` | Saving state before an answer is shown | Library only (`tools/response_checkpoint.py`) |
| `SOURCE_COHERENCE.md`, `BENCHMARK_INTEGRITY.md`, `CONTEXT_COMPILER.md` | Rules with a script, and no command | Library only |

## `AI_BOOTSTRAP.template.md` placeholders

When initializing a repository, replace these placeholders:

- `{{project_name}}` — display name of the repository or workspace
- `{{owner}}` — human or team owning the repository
- `{{language}}` — language of the repository's project files (for example `en`, `es-AR`, or `auto`; generic framework rules remain English)
- `{{entry_files}}` — default startup files loaded after the bootstrap (for example `README.md` and `context.md`, or `CONTEXT.toml`)
