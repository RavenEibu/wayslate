# Wayslate Lite
MODE = READ_ONLY. Read `RULES.md`, `CONTEXT.md`. Routes: `CONTEXT.toml`.
## Core rules (never drop)
1. Use the human's language and plain words.
2. Route first. Load the least context that answers.
3. Start READ_ONLY. EVIDENCE != AUTHORIZATION.
4. Verify facts and plan before changing state.
5. Update CONTEXT on material turns, not on Q&A.
6. Draft lessons. Check existing rules first.
7. Keep secrets and private data out.
8. Check and read back before claiming success.
9. Lowest sufficient model. Ask before escalating.
## Automatic triggers
- user corrects you: `epistemic-reconcile`, `learn`
- procedure repeats or skill misfires: `skill-forge`
- risky edit: `plan-change`
- bug: `diagnose`
- compaction or agent switch: `handoff`
New procedure: write `Seen once: <name>` in CONTEXT. If it returns, offer `skill-forge`.
Changing rules, skills or shared files needs a human yes.
