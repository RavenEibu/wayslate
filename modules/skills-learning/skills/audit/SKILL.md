---
name: audit
description: Check, strictly read-only, whether a whole system, codebase, document, budget, contract or AI workspace keeps its explicit and implied promises, starting from zero with evidence for each. Use for "audit this", "verify every promise", or release and readiness checks.
---

# Audit

Strict read-only (`MODE = READ_ONLY`) adversarial audit for any domain (software, documents, finances, contracts, operations, or AI workspaces). Never mutate the audited target; run active probes only on isolated or synthetic copies.

**No tools in this chat?** Say so in one line, work from what the user pasted, and give the exact command for anything that must be run or looked up. Report a result only after you saw its output.

## Boundary

| Use this | When |
|---|---|
| `wayslate check` / `doctor` | Fast deterministic lint and structural health checks on a workspace |
| `review-change` | Auditing a bounded diff, commit range, or pull request against spec and standards |
| `diagnose` | Isolating the root cause of one known failing symptom |
| `deep-research` | Open-ended multi-source investigation to answer a question or compare options |
| `audit` | Testing whether a whole artifact, workflow, or workspace actually keeps its explicit and implied promises end-to-end |

## Steps

1. **Scope & stakeholders:** name the target, version/snapshot, audience, and what is explicitly out of scope. Load one playbook on demand if relevant (`references/software.md`, `references/documents.md`, `references/finance.md`, `references/agent-instructions.md`).
2. **Promise inventory:** extract every explicit and implied promise from docs, defaults, examples, formulas, contracts, and "next step" messages into a numbered list.
3. **Falsification criteria:** before testing, write the exact observable failure condition that would disprove each promise.
4. **Cold-start walkthrough:** execute the real workflow from scratch on isolated or synthetic data (first use, repeat use, upgrade/change, and failure/recovery) without relying on warm state or tribal knowledge.
5. **Cross-surface join verification:** verify every handoff boundary — confirm that Step N's actual output (format, paths, IDs, totals, exit codes) is accepted by Step N+1 and matches every secondary surface.
6. **Disconfirmation pass:** actively hunt counter-evidence against apparent passes (edge cases, negative controls, empty/invalid inputs, skipped checks, silent defaults).
7. **Evidence-calibrated verdict:** grade every promise with a status (`KEPT | PARTIAL | BROKEN | CONTRADICTED | UNTESTED`) and evidence tag (`reproduced | read | inferred`), backed by exact `file:line`, command + output, or calculation proof, plus the minimal remediation. Report in the user's language.

## Do not

- Edit the audited target, weaken falsification criteria after seeing a failure, or upgrade `UNTESTED` / `inferred` into `KEPT`.
- Treat a green happy-path check as proof when negative controls, joins, or error paths were never exercised.
