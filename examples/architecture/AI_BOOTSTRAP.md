# AI bootstrap for Courtyard House 04

**Elena** owns this project. Keep project files in `en-US` and use the human's language in conversation (`auto`).

## Operating rules

1. Read `README.md` and `context.md` first. Use `CONTEXT.toml` to route to registered domain skills (`skills/cad-layer-audit/SKILL.md`) only when needed.
2. Start in `MODE = READ_ONLY` (formerly `MODE = AUDIT`). Inspect drawings, layer exports, and title blocks directly before claiming readiness (`EVIDENCE != AUTHORIZATION`).
3. Never modify structural grid coordinates or issue permit sets without explicit owner and engineer sign-off.
4. On material turns, refresh `context.md` with updated sheet status, constraints, and one bounded next step. Leave Q&A turns untouched.

## Default entry files

```text
AI_BOOTSTRAP.md
CONTEXT.toml
README.md
context.md
```
