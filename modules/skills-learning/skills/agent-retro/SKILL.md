---
name: agent-retro
description: Audit agent instructions (AGENTS.md, CLAUDE.md, GEMINI.md, skills and briefs) to remove duplicates, rules with no effect and rules a tool could enforce. Use after a thread where the agent repeated a mistake, when a rules file has grown, or for "review the agents' rules".
---

# Agent retro

You improve the agent's **environment**, not the project's code. Rules are the last resort: first an automatic check, then a pointer, and only then a rule.

**No tools in this chat?** Say so in one line, work from what the user pasted, and give the exact command for anything that must be run or looked up. Report a result only after you saw its output.

## Steps

1. **Sources.** Read the rules files each agent loads (the project's, and each client's global file: `wayslate sync --rules --dry-run` lists them and writes nothing) and, if a specific session is named, its log. Measure the size of what gets loaded in every thread.
2. **Classify each rule** and propose the fix at the highest possible level:
   | Kind | Resolved with |
   |---|---|
   | Mechanical pattern (forbidden API, import shape, file location, format) | Deterministic check: lint, hook, test or CI. Write the check instead of the rule |
   | Judgment (consistency across files, "follow the surrounding style") | A standard read at review time, not at implementation time |
   | Navigation (where something lives) | A pointer to a document; the rules file only points |
   | Long or rare procedure | A skill or document read only when doing it |
   | No effect: the agent would do the same without the rule | Delete |
3. **Search** (with `rg`, not from memory):
   - Rules duplicated across files: keep one owner and pointers elsewhere.
   - Contradictions between a global file and a project file.
   - Mentions of retired tools or environments.
   - Rules with SHAs, dates or numbers that age with nobody updating them.
   - Large rules files loaded every turn that could be a pointer.
   - Generic rules not written in English (they must be; each person's language is set in `config/humans.toml`).
4. **Verify that every tool, path and command** a rule cites exists before keeping it.
5. **Present** the candidates by severity: what to change, in which file, what enforces it and what is lost if removed. Do not apply without the user's agreement; back up before editing.

Writing rules for agents: one source of truth, imperative, with the reason when it is not obvious, no filler, and always the exact path of the document they point to.

A rule that must bind every agent belongs in the shared bootstrap and, where possible, in a mechanical check; a private note protects one agent only. Sensitive specifics (such as forbidden-term lists) belong in a private file outside the repository that a shared check reads at run time. Before adding a rule, search the shared bootstrap and policies for it: if it already exists, fix discoverability (a short action-time rules card at the top that links to the existing rules) and enforcement instead of duplicating prose.

Adapted from `retro` and `writing-for-agents` (mattpocock/skills, MIT) and `correct` (cursor/plugins, pstack, MIT).
