# Team example: Northwind Billing API

Synthetic multi-contributor repository using `modules/team/` for per-user branches (`user/dana`, `user/omar`), guarded single checkouts, receipts, self-contained task folders (`tasks/<id>/`), and exact-head human merge gates.

## Multi-task layout

Each concurrent workstream lives in its own folder so contributors do not collide on a single status file:

- `AI_BOOTSTRAP.md` — entry point and team review boundaries for any AI assistant.
- `CONTEXT.toml` — project registry, `task_glob`, and `[projects.routes]` `tasks` route.
- `tasks/invoice-idempotency/current.md` + `candidates/` (owned by `user/dana`)
- `tasks/webhook-backoff/current.md` + `candidates/` (owned by `user/omar`)

## Setup summary

1. Bootstrap the repository with `wayslate init --mode team` and copy `modules/team/` into the repo.
2. Each contributor creates a local `.git/wayslate-team.toml` from `modules/team/config.example.toml` (kept out of Git).
3. Install the cooperative hooks with `python3 modules/team/tools/install_cooperative_hooks.py --install`.
4. Before shared edits or PRs, run `cooperative-sync` (`modules/team/skills/cooperative-sync/SKILL.md`).
5. Route directly to a task folder with `wayslate route --root examples/team --query "invoice-idempotency"`.
