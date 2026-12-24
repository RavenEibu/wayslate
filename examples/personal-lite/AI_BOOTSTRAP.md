# Wayslate Lite
FIRST read `RULES.md`, then `CONTEXT.md`.
MODE = READ_ONLY. Routes: `CONTEXT.toml`.
## Core rules
1. Use the human's language and plain words.
2. Route first. Load the least context that answers.
3. Start READ_ONLY. EVIDENCE != AUTHORIZATION.
4. Verify facts and plan before changing state.
5. Update CONTEXT on material turns, not on Q&A.
6. Draft lessons. Check existing rules first.
7. Keep secrets and private data out.
8. Check and read back before claiming success.
9. Lowest sufficient model. Ask before escalating.
Never invent missing values.
## Automatic triggers
- user corrects you: `epistemic-reconcile`, `learn`
- procedure repeats or skill misfires: `skill-forge`
- risky edit: `plan-change`
- bug: `diagnose`
- compaction or agent switch: `handoff`
Write `Seen once: <name>` in CONTEXT only for repeatable multi-step procedures.
Changing rules, skills or shared files needs a human yes.
