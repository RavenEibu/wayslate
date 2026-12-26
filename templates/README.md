# templates

Starter files. `wayslate init --full` and `wayslate init --mode team` copy the Markdown ones, except this page, to `templates/` in the new repository, and `wayslate onboard` puts `task-context.md` in `tasks/`. Plain `init` and `start` copy none of them, and no command fills them in.

The `projects/<id>/` paths below are an example for a repository with several projects. `init` writes the files of its one project to the root.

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
