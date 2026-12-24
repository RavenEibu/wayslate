---
name: to-spec
description: Turn the current conversation into a written spec (problem, solution, user stories, implementation and testing decisions, out of scope) without interviewing the user again. Only when the user asks, for example "write the spec", "turn this into an issue", or after a grill session.
disable-model-invocation: true
---

# To spec

Synthesize what was already discussed; do not interview the user again (suggest `grill` first if the understanding is not shared yet).

## Process

1. **Explore the repo** if you have not already. Use the project's own vocabulary and respect any ADRs in the area you are touching.
2. **Sketch the seams** where the feature will be tested. Prefer existing seams and the highest one possible; the fewer seams, the better. Check with the user that they match their expectations.
3. **Write the spec** with the template below and put it where the project keeps them (issue tracker, `docs/`, a task capsule). Write it in the project's language; if the project does not say, in English.

## Template

- **Problem statement:** the problem from the user's point of view.
- **Solution:** the solution from the user's point of view.
- **User stories:** a long, numbered list, `As a <actor>, I want <feature>, so that <benefit>`, covering every aspect of the feature.
- **Implementation decisions:** modules built or changed and their interfaces, architectural decisions, schema changes, API contracts, notable interactions. No file paths or code snippets (they age fast), except a snippet from a prototype that encodes a decision better than prose (state machine, schema, type shape), trimmed to the decision.
- **Testing decisions:** what makes a good test here (external behavior only), which modules get tested, prior art in the codebase.
- **Out of scope:** what this spec does not cover.

Adapted from `to-spec` (mattpocock/skills, MIT).
