# Audit playbook: AI Workspaces, Rules, Skills & Prompts

Load when auditing `AI_BOOTSTRAP.md`, `RULES.md`, provider adapters (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`), skill packs, hooks, or MCP configs under `MODE = READ_ONLY`.

## Promise inventory

- List every declared invariant (read-only defaults, privacy boundaries, approval gates, language rules, citation requirements, handoff guarantees).
- List every referenced skill, tool, CLI command, schema enum, hook, and storage path.

## Cold-start walkthrough

1. Simulate a fresh session with zero chat history: read only the entry bootstrap and linked files an assistant actually receives at startup.
2. Check whether a new assistant can locate current state, active rules, and the right skill without scanning the whole repo or guessing hidden paths.
3. Trace one full loop: capture a rule/lesson -> review/approve -> persist -> reload in a fresh session and confirm it takes effect.

## Cross-surface join checks

- Verify every CLI subcommand, flag, enum value, file path, and MCP tool name mentioned in rules or skills exists verbatim in the live toolset.
- Check whether skills invoke manual-only skills (`disable-model-invocation: true`) or contradict another active skill's protocol.
- Verify provider neutrality: confirm instructions do not silently assume one vendor's paths, models, or hooks unless explicitly scoped.

## Disconfirmation pass

- Hunt rule contradictions across global rules, project rules, adapters, and skills.
- Hunt dead triggers, stale counts, dangling file pointers, and bloat that pushes critical rules below attention limits.
- Test negative controls: confirm unapproved proposals, inbox drafts, or private files cannot silently surface as authoritative truth.
