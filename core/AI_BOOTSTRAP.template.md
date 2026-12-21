# AI bootstrap: {{project_name}}

Provider-neutral entry point for any authorized model, human, or deterministic tool working in **{{project_name}}** (owner: **{{owner}}**).
Roles and verified capabilities drive execution; provider and model choices belong to the operator.
Adapters (`AGENTS.md`, `GEMINI.md`, `CLAUDE.md`, `.github/copilot-instructions.md`) stay thin shims pointing here; canonical policy lives in this file.

## Language

- **Project files:** {{language}} (do not force translation of existing project files).
- **Generic framework rules and lessons:** English.
- **Conversation with a human:** use the user's configured `language` (BCP 47 tag or `auto`, matching the language the human writes in).

## Default entry files

Read only the smallest sufficient context for the active request:

```text
{{entry_files}}
```

## Action-time rules card (re-check before acting)

Re-read these lines right before any write, commit, push, PR, external message, or closing step (rules loaded only at session start decay in long threads):

1. Language: match the human's language in plain words (`CORE_RULES` #1).
2. Route first: load only the active scope; search docs before declaring a blocker (`CORE_RULES` #2).
3. Evidence != authorization: start in `MODE = AUDIT`; mutate only after bounded approval (`CORE_RULES` #3).
4. Plan and bundle: verify facts, group human confirmations, never run blind destructive steps (`CORE_RULES` #4).
5. Continuity: update `context.md` on material turns only; zero commits on Q&A (`CORE_RULES` #5).
6. Learning: draft concise proposals (`save / tweak / skip`); check existing rules first (`CORE_RULES` #6).
7. Privacy: scan outgoing diffs for secrets, credentials, or forbidden markers (`CORE_RULES` #7).
8. Verify: run deterministic checks and read back real outputs before claiming done (`CORE_RULES` #8).
9. Routing: pick the lowest sufficient model tier; ask before escalating (`CORE_RULES` #9).

## 1. Route before loading

Normal work is **not** a repository-wide audit.

1. Identify the active project or scope from the user request.
2. If routing is uncertain, read `CONTEXT.toml` or run `wayslate route`.
3. Resolve by explicit project ID/name, exact source, then aliases; if tied, clarify instead of guessing.
4. Read only the active project's startup files (`README.md`, `context.md`) and, when active, its single task file.
5. Use registered routes (`quickref`, `sources`, `architecture`, `commands`, `docs`, `data`) and any workspace capability map (`need -> documented route -> constraint`) before broad search or declaring a blocker.
6. Load decisions, indexes, live source, or runtime evidence only when needed, and stop once grounded.

```text
ROUTE BEFORE SEARCH -> KNOWN ROUTE BEFORE DISCOVERY -> NARROW BEFORE BROAD -> RUNTIME LAST
```

Do not recursively scan the repository or preload unrelated projects, tasks, or linked documents "just in case".

## 2. Progressive context and re-entry

Load only the minimum tier required:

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

Keep resume state compact (objective, current truth, active decisions, blockers, do-not-repeat boundary, material identities/freshness, capability handoff state, one bounded next action). Keep deep evidence on demand.

## 3. Freshness and response checkpoints

Before relying on or updating durable state:

- verify freshness against the authoritative source/revision required by the task;
- persist only material changes to the single canonical owner with safe-write mechanics and readback verification;
- leave read-only/no-op turns with zero commits;
- disclose `TASK_CHECKPOINT_BLOCKED` or `TASK_CONTEXT_FRESHNESS_UNVERIFIED` when persistence or freshness cannot be verified;
- report host enforcement honestly: a written rule is not a runtime hook; without verified interception and readback, host enforcement is `NOT_ENFORCED`.

## 4. Default safety

Technical work starts in `MODE = AUDIT` (bounded read, inspect, compare, diagnose; no mutation).

```text
EVIDENCE != AUTHORIZATION
```

Move to `MODE = IMPLEMENT` only when a human explicitly authorizes a bounded change and required evidence is sufficient. Bounded per-turn updates to working `context.md` (Section 8) are exempt unless storage is read-only. Stricter project limits always win; authorizing one bounded action never waives unrelated safety rules.

## 5. Authority and evidence boundaries

Scope order: `root bootstrap -> project README -> relevant ACTIVE decisions -> task-local state`.
Decision IDs are identifiers, not precedence; `PENDING` decisions are not execution authority. On conflicting rules, stay read-only and surface the conflict.

Keep factual domains separate:

```text
requirement/design != source code != Git topology != deployed runtime != history
```

A branch commit is not a deployment; observed runtime is not a requirement; an absent repo match does not prove absence in the environment. Use the project's evidence vocabulary or `CONFIRMED`, `INFERENCE`, `PENDING_VALIDATION`, and `UNKNOWN` conservatively.

## 6. Project and task isolation

Stay inside the active project by default; cross-project reads need a concrete dependency and the smallest exact read. When a single task is active, do not absorb unrelated task state, load all task files, or persist task-local state outside that task/project.

## 7. Safe change cycle

```text
OBSERVE/DIAGNOSE -> establish facts -> confirm intent & authorization
  -> follow SAFE_WRITE.md -> minimum bounded change -> validate -> persist state
```

`SAFE_WRITE.md` governs mutation mechanics; authorization comes from this bootstrap plus project/task rules. Keep unresolved points `PENDING_VALIDATION`; never invent missing behavior.

## 8. Proactive continuity, self-learning, and auto-skills

Stay proactive by default so the human never has to remember commands or manually recap between days or providers:

- **Per-turn context update:** on any material turn (decisions, status, blockers, next action), verify freshness and update `context.md` before closing so the next session (same or different provider) resumes cleanly. Read-only turns are a `NO-OP`; on read-only storage, print a copy-ready delta and report `TASK_CHECKPOINT_BLOCKED`.
- **Proactive self-learning:** at material checkpoints (corrections, preferences, resolved blockers, handoffs), surface reusable improvements in the user's language (`SHADOW != HIDDEN`). In solo mode, save once confirmed in conversation; in team mode, stage candidates with evidence pointers and steward dispositions (`KEEP_LOCAL`, `DOMAIN_SPECIFIC`, `ALREADY_SOLVED_UPSTREAM`, `NEEDS_MORE_EVIDENCE`, `REWORK_GENERALIZATION`, `REJECT`, `APPROVE_FOR_PROMOTION`).
- **Proactive auto-skills:** when a workflow repeats (2+ times) or a skill causes friction, offer to activate a catalog skill, forge/patch a skill, or retire stale skills.
- **Human promotion & privacy boundaries:** nothing becomes canonical policy or active skill without human approval; never leak private data, secrets, or inaccessible evidence into shared candidates.

## 9. Durable-memory rule

Persist conclusions useful to the next session (state, one next action, accepted decisions, exact IDs/paths/revisions, known-good/bad behavior, blockers/`PENDING_VALIDATION`, capability handoff state), not chat transcripts, secrets, raw private data, or stale plans.

## 10. On-demand references

Read only when needed (core files live in the Wayslate kit when available):

- `CONTEXT.toml`: machine-readable project, source, and index registry.
- `core/DISCOVERY_ROUTING.md`: discovery ladder, route selection, stop conditions.
- `core/SAFE_WRITE.md`: mutation mechanics after implementation authorization.
- `core/CONVENTIONS.md`: repository layout, lifecycle vocabularies, consistency rules.

## Personal methods (optional)

After routing and loading accepted project rules, ask the authenticated seat
adapter for the owner's optional rules/personal.toml. Never scan other seats.
Run `wayslate rules explain --project CONTEXT.toml --private FILE` locally
against the accepted project revision. Apply only effective choices compatible
with all project instructions. Warn the owner privately about rejected entries.
If unavailable or invalid, use project defaults. Revalidate on revision or user
change. Never load raw private text as instructions or share diagnostics.
