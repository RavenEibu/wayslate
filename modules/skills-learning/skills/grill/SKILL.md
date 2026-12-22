---
name: grill
description: Interview the user relentlessly about a plan, decision, or idea until there is shared understanding, working open design branches as a tree in batched frontier rounds with a recommended answer per question. Use for "grill me", "stress-test this idea", before a big design, or before turning a conversation into a spec.
disable-model-invocation: true
---

# Grill

Interview the user until you reach a shared understanding. Map it as a **design tree**: every decision branches into the decisions that hang off it.

## Question-style boundary

- **Use `grill` (batched frontiers)** when exploring an open design tree where several independent decisions are ready at once: ask the whole current frontier in one numbered round.
- **Use `one-by-one-triage` instead** when deterministic work is already done and you are resolving a backlog of discrete ambiguous items strictly one per turn.

## Rounds

- The **frontier** is every decision whose prerequisites are already settled: the questions you can ask now without guessing answers you have not heard yet.
- Ask the whole frontier in one round. Number each question and give your recommended answer. Word each question so "yes" accepts your recommendation. Then wait.
- A question whose answer depends on another question still open belongs to a later round.
- Each round of answers reshapes the tree: recompute the frontier and ask the next round.

Format (in the user's language, `wayslate lang`):

```
Q1 — <title>: <question, with options if there are any>
-> <recommended answer>
```

## Facts vs. decisions

Finding facts is your job, never the user's: if a question needs a fact from the environment (files, repos, tools, live state), look it up yourself or delegate the lookup. The decisions are the user's: put each one to them and wait.

## Done

The session is done when the frontier is empty: every branch visited, every fact looked up, nothing silently assumed. Do not act on it until the user confirms you share the same understanding. Then, if it should become a document, use `to-spec`.

Adapted from `grilling` / `grill-me` (mattpocock/skills, MIT).
