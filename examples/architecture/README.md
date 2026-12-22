# Architecture example: Courtyard House 04

Synthetic building-architecture (CAD) project demonstrating how Wayslate pairs the same generic core with a domain-specific skill (`skills/cad-layer-audit/SKILL.md`).

## Layout

- `AI_BOOTSTRAP.md` — entry point and safety boundaries for any AI assistant.
- `CONTEXT.toml` — routing registry with a `[projects.routes]` `skills` route for CAD checks.
- `context.md` — active permit-set capsule.
- `skills/cad-layer-audit/SKILL.md` — project-local skill for checking layer naming and scale before exporting PDFs.
