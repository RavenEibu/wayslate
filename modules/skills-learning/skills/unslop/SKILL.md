---
name: unslop
description: Clean up technical prose, READMEs, notes and PR descriptions by removing typical AI filler and tics, preserving code, paths, numbers and tone, in the language of the text. Only when the user asks, for example "clean up this text" or /unslop.
disable-model-invocation: true
---

# Unslop

Rewrite the text to be direct, concrete and verifiable, without altering code, paths, proper names or technical claims. Keep the text's own language.

## What to remove

- Filler or courtesy openers ("Great question!", "It's important to note that...", "Hope this helps").
- Inflated AI vocabulary (*crucial*, *key*, *robust*, *comprehensive*, *landscape*, *leverage*, *empower*, *ecosystem*, *synergy*, and their equivalents in other languages) and abstract metaphors instead of the concrete mechanism.
- False contrasts ("it's not just X, it's Y") and forced lists of three.
- Bold labels that repeat the sentence that follows ("**Performance:** Performance improved...").
- Decorative emojis, unnecessary em dashes and passive hedging: use active voice, one name per concept and one idea per sentence.
- Vague claims ("an improvement is expected"): cite the real number, file or source, or cut it.
- Colloquial phrases copied verbatim from the chat and defensive privacy/NDA disclaimers in public texts (portfolio, CV, README): rephrase in a sober tone and leave sensitive data out with no notice in the text. In your reply, tell the user only its kind.

## Match the reader and the target

- Write for who will read it: a project manager, client, or non-technical reader gets plain business or everyday terms (what changes, current state, dates, dependencies, risks, expected volume), not internal identifiers, flags, or test counts; keep technical specifics in design documents and engineering reviews.
- For an issue or tracker note, check the last two or three notes from the same team on similar work and match their length and shape: keep the note focused on what was delivered, its current state, and what was left untouched, while deep rationale lives in the design document.

Adapted from `unslop` (cursor/plugins, pstack, MIT).
