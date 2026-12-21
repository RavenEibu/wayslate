# Per-Turn Loop & Auto-Skills

> Continue tomorrow in any AI provider, with per-turn context updates, automatic language detection, proactive self-learning, and auto-skills active by default.

HTML page: `proactive-loop.html`

**What a saved update looks like

After a decision, ask the assistant to read back the changed lines in `CONTEXT`. The instructions guide an assistant with access to your files. If the chat is read-only, save the proposed edit yourself. Installing the CLI alone does not run a background recorder.

## How every turn works

```text
1. ENTRY       Read AI_BOOTSTRAP + RULES + CONTEXT (only the active scope)
2. LANGUAGE    Detect your language automatically (default: auto); global rules stay in English
3. WORK        Answer or execute using live storage with citations
4. TURN DELTA  Check CONTEXT freshness and update status/blockers/next-step in place.
               If storage is read-only (CHAT_ONLY), emit a copy-ready delta (TASK_CHECKPOINT_BLOCKED).
               If trivial read-only Q&A -> write nothing (NO-OP).
5. PROACTIVE   Notice a correction, preference, or repeated workflow (2+ times)?
   IMPROVE     Offer in plain language to save it to RULES or forge/update a SKILL.
```

## Real user cases

| Case | Setup | How Wayslate behaves |
| --- | --- | --- |
| **Single provider** | One web chat, one IDE assistant, or one local Ollama model | When a thread hits its limit or you return tomorrow, a new chat reads yesterday’s last turn delta from `CONTEXT` and continues immediately. |
| **Multiple providers** | Web chat + OpenCode + Copilot + OpenRouter + local 27B model | Switch providers between morning and afternoon or switch models per task. Give each assistant access to the same `AI_BOOTSTRAP`, `CONTEXT`, `RULES`, and `SKILLS`. |
| **Any language** | English, Spanish, Chinese, Japanese, French, or multilingual teams | Global core rules stay in English. Write in Spanish and the agent works in Spanish; write in Chinese and it works in Chinese, with zero manual setup. |
| **Easy solo default** | Everyday personal or solo work | Self-learning and auto-skills run proactively in plain conversation. After approval, verify the saved file or copy the proposed text into it. |
| **Advanced & teams** | Power users, shared repos, or regulated teams | Turn on promotion gates: candidates enter `learning/inbox/`, pass steward review or PR (`wayslate review` / `wayslate apply`), and can promote into shared or upstream repositories. |

## Proactive auto-skills

- **Detect repetition:** When a multi-step task repeats twice (monthly reconciliation, release checks, report formatting), the agent offers to activate a catalog skill or forge a new one.
- **Improve on friction:** Right after a skill misses a step or needs a correction, the agent offers to patch that skill so the fix sticks.
- **Retire bloat:** Unused skills are proposed for retirement to `catalog/retired/` so context stays lean.
