---
name: tune-prompt
description: Rewrite a prompt or request so that it is deeper and more precise before anyone runs it (real technical terms, raw material, method, outside check). Only when the user asks, for example "improve this prompt" or /tune-prompt.
disable-model-invocation: true
---

# Tune a prompt

Build a deeper, more precise version of the task before executing it (do not enlarge it or do the task yet).

## Steps

1. **Translate terms if needed.** If the problem description is fuzzy, propose 5 to 8 exact technical terms from the field that change the design and say where each one applies.
2. **Analyze the request on four points:**
   - What a senior professional in this field would do that the original request did not mention.
   - The rawest material available in the repo/environment to start from (instead of intermediate summaries).
   - Which concrete methods and tools to use.
   - Which verification, external to both the agent and the user, proves the result is correct.
3. **Rewrite the prompt** ready to copy and run, asking to prototype or measure any empirical decision and leaving to the user only product or preference decisions. Write it in the language the user will paste it into. When targeting cloud web chats that need repository documentation, list every required raw URL explicitly rather than relying on HTML pages or recursive fetches of secondary links.

Adapted from `sharpen` and `reframe` (cursor/plugins, pstack, MIT).
