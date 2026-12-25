# templates

Starter files. `init` and project setup workflows copy the Markdown ones into a new repository or project.

## Files

| File | Purpose |
|---|---|
| `project-readme.md` | Stable agent profile, priorities, evidence discipline, and safety boundaries for a project (`projects/<id>/README.md`) |
| `project-context.md` | Compact dynamic state and next actions for a project (`projects/<id>/context.md`) |
| `task-context.md` | Compact durable resume capsule for an active task (`projects/<id>/tasks/<task>.md`) |
| `cards.toml` | Starter [rule cards](../docs/cli.md#rule-cards) for small and local models. Copy it by hand to `rules/cards.toml` in a workspace or in your Wayslate home |
| `pr-check/github.yml`, `pr-check/gitlab.yml` | Example CI files that ask a person before a rule change merges. Print one with [`wayslate pr-check --workflow github`](../docs/cli.md#rule-changes-in-a-pull-request), which fills in the version and the paths |
| `task-artifacts.md` | External artifact identity and SHA-256 provenance index (`projects/<id>/tasks/artifacts/<task>.md`) |

For the repository-root bootstrap template written on `init`, see `core/AI_BOOTSTRAP.template.md`.
