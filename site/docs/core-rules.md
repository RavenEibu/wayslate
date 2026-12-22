# Core rules vs. personal rules

> A compact universal baseline ships out of the box, while your personal working rules accumulate from approved lessons.

HTML page: `core-rules.html`

**In plain words: what is a rule vs. a skill?**

A **rule** is an “always or never” boundary checked in every conversation (for example, “explain simply” or “never edit my original sheet without asking”). A **skill** is a step-by-step recipe loaded only when a specific recurring task comes up. Long chats can lose track of rules read only at startup, so Wayslate workspaces also keep a short action-time rules card that agents re-check right before writing or sharing. New to Wayslate? See [New to AI? Start here](new-to-wayslate.md).

## Three-tier rule precedence

| Layer | File | Owner | Scope |
| --- | --- | --- | --- |
| **1. Core Rules** | `$WAYSLATE_HOME/rules/core.md` | Wayslate baseline | Universal invariants for any person, domain, and model. |
| **2. User Rules** | `$WAYSLATE_HOME/rules/user.md` | You | Standing habits distilled from verified lessons and approved by you. |
| **3. Project Rules** | `AI_BOOTSTRAP.md` | Each workspace | Domain or team constraints. Stricter project rules override lower tiers. |

## The 9 universal core rules

1. **Language:** Global rules, skills, and inter-agent briefs stay in English. Default to `auto` language detection so the AI replies in whatever language you write. Leave workspace files in their declared language.
1. **Route before loading:** Read `AI_BOOTSTRAP.md` and `CONTEXT.toml` (or `CONTEXT`) first, then load the smallest sufficient scope.
1. **Evidence vs. authorization:** Start technical tasks in `MODE = READ_ONLY`. Enter `MODE = IMPLEMENT` only with bounded human approval, and keep `CLAIM_STRENGTH <= EVIDENCE_STRENGTH`.
1. **Plan before state changes:** Verify facts, classify risk, dry-run when possible, and ask for human approval before high-risk or irreversible mutations.
1. **Proactive turn-by-turn continuity:** On every material turn (decision, status, blocker, artifact, next step), update `CONTEXT` before closing so tomorrow’s chat in any AI resumes cleanly. Write nothing on trivial Q&A.
1. **Proactive self-learning and auto-skills:** Surface lessons, preferences, and repeated workflows (2+ times) directly in conversation (`SHADOW != HIDDEN`). In easy solo default, confirm in plain language; in advanced or team mode, stage proposals and apply via `wayslate apply` or PR.
1. **Privacy and secret hygiene:** Keep credentials and personal identifiers out of shared or public storage. Run `wayslate privacy-check` before exporting evidence.
1. **Independent verification:** Run deterministic tools (`wayslate check`, `wayslate replay`, project tests) first, and cross-review changes with an independent model when risk justifies it.
1. **Model routing discipline:** Pick the lowest sufficient layer and model (`wayslate plan`). Ask before escalating to a more expensive tier.
