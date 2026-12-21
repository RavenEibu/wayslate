# AI bootstrap: {{project_name}}

Provider-neutral entry point for any authorized model, human, or tool in **{{project_name}}** (owner: **{{owner}}**).
Adapters (`AGENTS.md`, `GEMINI.md`, `CLAUDE.md`, `.github/copilot-instructions.md`) stay thin shims pointing here.

## Language

- **Project files:** {{language}} (never force translation of existing files).
- **Generic framework rules and lessons:** English.
- **Conversation:** user's configured `language` (BCP 47 tag or `auto`, matching the language the human writes in).

## Default entry files

Read only the smallest sufficient context for the active request:

```text
{{entry_files}}
```

## Action-time rules card (re-check before acting)

Re-read right before any write, commit, push, PR, external message, or closing step:

1. Language: match the human's language in plain words (`CORE_RULES` #1).
2. Route first: load active scope only; search docs before blocking (`CORE_RULES` #2).
3. Evidence != authorization: start in `MODE = AUDIT`; mutate only with bounded approval (`CORE_RULES` #3).
4. Plan & bundle: verify facts, group human confirmations, no blind destructive steps (`CORE_RULES` #4).
5. Continuity: update `context.md` on material turns only; zero commits on Q&A (`CORE_RULES` #5).
6. Learning: draft `save / tweak / skip`; check existing rules first (`CORE_RULES` #6).
7. Privacy: scan outgoing diffs for secrets or forbidden markers (`CORE_RULES` #7).
8. Verify: run deterministic checks and read back outputs before claiming done (`CORE_RULES` #8).
9. Routing: pick the lowest sufficient model tier; ask before escalating (`CORE_RULES` #9).

## 1. Route before loading

Normal work is **not** a repository-wide audit.

1. Identify the active project/scope; if uncertain, read `CONTEXT.toml` or run `wayslate route`.
2. Resolve by explicit project ID/name, exact source, then aliases; clarify ties instead of guessing.
3. Read only the active project's startup files (`README.md`, `context.md`) and, when active, its single task file.
4. Use registered routes (`quickref`, `sources`, `architecture`, `commands`, `docs`, `data`) and any workspace capability map (`need -> documented route -> constraint`) before broad search or declaring a blocker.
5. Load decisions, indexes, live source, or runtime evidence only when needed, and stop once grounded.

```text
ROUTE BEFORE SEARCH -> KNOWN ROUTE BEFORE DISCOVERY -> NARROW BEFORE BROAD -> RUNTIME LAST
```

## 2. Progressive context and re-entry

```text
Tier 0  adapter        -> AGENTS.md / GEMINI.md / CLAUDE.md / client adapter
Tier 1  route + state  -> AI_BOOTSTRAP.md, CONTEXT.toml (if needed), startup files
Tier 2  exact task     -> projects/<project>/tasks/<task>.md (when active)
Tier 3  evidence       -> registered route, decisions, exact doc/index, live source/runtime
Tier 4  history        -> history/, dated artifacts, superseded records (last)
```

Recover work from canonical state, never chat history:

```text
MODEL MEMORY != PROJECT MEMORY
CHAT HISTORY != CURRENT WORK STATE
KNOWLEDGE_OF_ROUTE != EXECUTION_CAPABILITY
CAPABILITY_IN_ENVIRONMENT_A != CAPABILITY_IN_ENVIRONMENT_B
```

Keep resume state compact (objective, current truth, decisions, blockers, do-not-repeat boundary, identities/freshness, capability handoff state, one bounded next action).

## 3. Freshness and response checkpoints

- Verify freshness against the authoritative source/revision required by the task.
- Persist only material changes to the single canonical owner with safe-write readback; leave Q&A turns with zero commits.
- Disclose `TASK_CHECKPOINT_BLOCKED` or `TASK_CONTEXT_FRESHNESS_UNVERIFIED` when persistence or freshness cannot be verified.
- Report host enforcement honestly: written rules are not runtime hooks; without verified interception and readback, host enforcement is `NOT_ENFORCED`.

## 4. Default safety

Technical work starts in `MODE = AUDIT` (bounded read/diagnose; no mutation).

```text
EVIDENCE != AUTHORIZATION
```

Enter `MODE = IMPLEMENT` only after explicit human authorization for a bounded change (bounded per-turn `context.md` updates in Section 8 are exempt unless read-only). Stricter project limits always win.

## 5. Authority and evidence boundaries

Scope order: `root bootstrap -> project README -> relevant ACTIVE decisions -> task-local state`.
`PENDING` decisions are not execution authority; on conflicts, stay read-only and surface them.

```text
requirement/design != source code != Git topology != deployed runtime != history
```

Use `CONFIRMED`, `INFERENCE`, `PENDING_VALIDATION`, and `UNKNOWN` conservatively.

## 6. Project and task isolation

Stay inside the active project; cross-project reads need a concrete dependency and minimum read. Never absorb unrelated task state or preload all task files.

## 7. Safe change cycle

```text
OBSERVE/DIAGNOSE -> establish facts -> confirm intent & authorization
  -> follow SAFE_WRITE.md -> minimum bounded change -> validate -> persist state
```

Keep unresolved points `PENDING_VALIDATION`; never invent missing behavior.

## 8. Proactive continuity, self-learning, and auto-skills

- **Per-turn context update:** on material turns (decisions, status, blockers, next action), verify freshness and update `context.md` before closing. Read-only turns are `NO-OP`; on read-only storage, print a copy-ready delta and report `TASK_CHECKPOINT_BLOCKED`.
- **Proactive self-learning:** surface reusable improvements in the user's language (`SHADOW != HIDDEN`). In solo mode, confirm in conversation (`save / tweak / skip`, batched at close); in team mode, stage candidates with evidence pointers and steward dispositions (`KEEP_LOCAL`, `DOMAIN_SPECIFIC`, `ALREADY_SOLVED_UPSTREAM`, `NEEDS_MORE_EVIDENCE`, `REWORK_GENERALIZATION`, `REJECT`, `APPROVE_FOR_PROMOTION`).
- **Proactive auto-skills:** when a workflow repeats (2+ times) or a skill causes friction, offer to activate, forge/patch, or retire skills.
- **Human promotion & privacy:** nothing becomes canonical policy or active skill without human approval; never leak private data or secrets into shared candidates.

## 9. Durable-memory rule

Persist durable session conclusions (state, next action, accepted decisions, exact IDs/paths/revisions, known-good/bad behavior, blockers/`PENDING_VALIDATION`, handoff state), never chat transcripts, secrets, or stale plans.

## 10. On-demand references

- `CONTEXT.toml`: machine-readable project, source, and index registry.
- `core/DISCOVERY_ROUTING.md`, `core/SAFE_WRITE.md`, `core/CONVENTIONS.md`.

## Personal methods (optional)

After loading accepted project rules, query the authenticated seat adapter for optional `rules/personal.toml` (never scan other seats). Run `wayslate rules explain --project CONTEXT.toml --private FILE` locally against the accepted revision; apply only choices permitted by project rules, warn the owner privately on rejections, fall back to project defaults if invalid, and revalidate on revision or user change.
