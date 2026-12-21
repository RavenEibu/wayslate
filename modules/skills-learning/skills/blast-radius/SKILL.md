---
name: blast-radius
description: Assess what a change can break outside its diff (beyond grep) and prove with executed code the key fact that makes it safe. Use before merging risky changes or for "what can this break".
---

# Blast radius

Listing callers with `grep` is trivial; the goal is to find what `grep` does not show and to prove with real code the fact the change's safety depends on.

## Steps

1. **Read the whole change.** Review the diff, the added/changed/removed symbols and what changes in effective behavior.
2. **Go where `grep` does not reach.** Follow wire/JSON formats, DB columns, initialization or teardown order, config flags, pinned dependency versions and consumers 2-3 hops downstream. A new optional CLI parameter can also break direct callers: `argparse` defaults apply only to parsed arguments, so code that builds a `SimpleNamespace` directly lacks the attribute; list direct `run()` callers, give the field a safe fallback (`getattr`) and add a test that omits it.
3. **Identify the key safety fact.** Many risky changes are safe because of a single verifiable fact (e.g. "this path only runs under an exclusive lock" or "this field is always normalized at the edge").
4. **Prove that fact by running code.** Explaining it in text is not enough: write a short script or test against the real code that fails loudly if the fact is false, and run it.
5. **Separate risks from dismissals.**
   - **Safety fact:** proven (with command and output) or marked **unproven**.
   - **Confirmed risks:** how it breaks, `file:line`, likelihood and impact.
   - **Dismissed:** what was checked and why it does not matter.
   - **Minimal pre-merge check:** the cheapest command or test that catches a real regression.

Adapted from `blast-radius` (cursor/plugins, pstack, MIT).
