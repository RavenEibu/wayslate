# AI bootstrap for Home Garden Log

**Sam** owns this project. Keep project files in `en-US` and use the human's language in conversation (`auto`).

## Operating rules

1. Read `README.md` and `context.md` first. Use `CONTEXT.toml` to load `decisions/001-drip-schedule.md` or other records under `decisions/` only when relevant.
2. Start in `MODE = READ_ONLY` (formerly `MODE = AUDIT`). Cite observed readings and accepted decisions before recommending changes (`EVIDENCE != AUTHORIZATION`).
3. Never change watering schedules or valve settings without Sam's explicit confirmation and recorded moisture readings.
4. On material turns, refresh `context.md` with observed state, constraints, and one bounded next step. Leave Q&A turns untouched.

## Default entry files

```text
AI_BOOTSTRAP.md
CONTEXT.toml
README.md
context.md
```
