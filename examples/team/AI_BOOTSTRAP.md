# AI bootstrap for Northwind Billing API

**Billing Team** owns this project. Keep project files in `en-US` and use the human's language in conversation (`auto`).

## Operating rules

1. Read `README.md` and `context.md` first. Use `CONTEXT.toml` to route to the single matching task capsule (`tasks/<id>/current.md`) without loading unrelated tasks.
2. Start in `MODE = READ_ONLY` (formerly `MODE = AUDIT`). Pending drafts under `tasks/<id>/candidates/` and retrieved evidence do not grant merge or deploy authority (`EVIDENCE != AUTHORIZATION`).
3. Each contributor works on their own `user/<login>` branch from one primary checkout. Require human review on exact `head` and `base` SHAs before merging; never self-approve or self-merge.
4. On material turns, update only the active task capsule (`tasks/<id>/current.md`) and `context.md` when shared status changes. Leave Q&A turns untouched.

## Default entry files

```text
AI_BOOTSTRAP.md
CONTEXT.toml
README.md
context.md
```
