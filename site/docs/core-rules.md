# Core rules vs. personal rules

> Nine core rules come with Wayslate. Your own rules grow from the corrections you approve.

- **For:** Anyone who wants to know which rule wins and what has no off switch.
- **You get:** The nine rules in full, and where yours live.

HTML page: `core-rules.html`

**In plain words: what is a rule vs. a skill?**

A **rule** is an “always or never” boundary checked in every conversation (for example, “explain simply” or “never edit my original sheet without asking”). A **skill** is a step-by-step recipe loaded only when a specific recurring task comes up. Long chats can lose track of rules read at the start, so each workspace has a short card the assistant checks again right before it writes or shares something. New to Wayslate? See [New to AI? Start here](new-to-wayslate.md).

## Three-tier rule precedence

Rules live in three places. The core rules come with Wayslate, and the other two belong to you:

| Layer | File | Owner | Scope |
| --- | --- | --- | --- |
| **1. Core Rules** | `$WAYSLATE_HOME/rules/core.md` | Wayslate baseline | Universal invariants for any person, domain, and model. |
| **2. User Rules** | `$WAYSLATE_HOME/rules/user.md` | You | Your habits and preferences, for every project. You approve each one. |
| **3. Project Rules** | `RULES.md` and `AI_BOOTSTRAP.md` | Each workspace | Rules for one project or team. When two rules conflict, the stricter one wins. |

An upgrade refreshes the core rules and never touches yours. To see all three at once, run `wayslate rules list` (it also shows which skills start on their own), or ask your assistant, “Which rules are active?” To add one, see [Self-learning and review](learning.md).

You can [turn automatic skills off](proactive-loop.md#choose-what-runs-on-its-own) one by one. The core rules, your own rules and your approval have no off switch, in every [profile](quickstart.md#choose-a-size-and-a-way-to-run-it).

## The 9 universal core rules

1. **Language:** Global rules, skills, and inter-agent briefs stay in English. Default to `auto` language detection so the AI replies in whatever language you write. Leave workspace files in their declared language.
1. **Route before loading:** Read `AI_BOOTSTRAP.md` and `CONTEXT.toml` (or `CONTEXT`) first, then load the smallest sufficient scope.
1. **Evidence vs. authorization:** Start technical tasks in `MODE = READ_ONLY`: look, compare and explain, but change nothing. Enter `MODE = IMPLEMENT` only with bounded human approval, and keep `CLAIM_STRENGTH <= EVIDENCE_STRENGTH`. An assistant with no tools answers in words and never writes a tool call as text.
1. **Plan before state changes:** Verify facts, classify risk, dry-run when possible, and ask for human approval before high-risk or irreversible mutations.
1. **Proactive turn-by-turn continuity:** On every material turn (decision, status, blocker, artifact, next step), update `CONTEXT` before closing so tomorrow’s chat in any AI resumes cleanly. Write nothing on trivial Q&A. An assistant that cannot write prints the update and says `TASK_CHECKPOINT_BLOCKED`.
1. **Proactive self-learning and auto-skills:** Surface lessons, preferences, and repeated workflows (2+ times) directly in conversation (`SHADOW != HIDDEN`). Working alone, a plain “yes” saves the exact line. In a team, stage a proposal and apply it with `wayslate apply` or a pull request.
1. **Privacy and secret hygiene:** Keep credentials and personal identifiers out of shared or public storage. Run `wayslate rules scan-output --staged` before a commit, and `wayslate rules review-draft --file FILE` before you share a text. When the assistant withholds a value, it names the kind and where it is kept, and never repeats the value, not even to explain.
1. **Independent verification:** Run deterministic tools (`wayslate check`, `wayslate replay`, project tests) first, and cross-review changes with an independent model when risk justifies it.
1. **Model routing discipline:** Pick the lowest sufficient layer and model (`wayslate plan`). Ask before escalating to a more expensive tier.

## Read-only mode and the audit skill

Two names that are easy to mix up:

- **`MODE = READ_ONLY`** is how every workspace starts. Before `0.20.0` it was written `MODE = AUDIT`. Older files still work.
- **[audit](skills-active.md#audit)** is a skill you ask for. It tests whether software, a document, a budget or a set of agent instructions keeps its promises. It stays read-only and shows evidence for each verdict.
