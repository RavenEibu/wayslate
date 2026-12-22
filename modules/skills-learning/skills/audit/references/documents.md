# Audit playbook: Documents, Specs, Policies & Contracts

Load when auditing manuals, policies, proposals, contracts, onboarding guides, or knowledge bases under `MODE = READ_ONLY`.

## Promise inventory

- List every stated obligation, SLA, deadline, eligibility rule, exception, approval gate, and promised reader outcome.
- Extract implied promises: prerequisite skills/tools, ordering of steps, links, tables of contents, and glossary definitions.

## Cold-start walkthrough

1. Read from the perspective of the stated target reader with zero tribal knowledge.
2. Follow every procedure step-by-step in written order; flag any step that depends on a term, file, decision, or permission not yet introduced.
3. Trace how a reader handles an exception or failure branch (missing approval, outdated record, disputed clause).

## Cross-surface join checks

- Verify every cross-reference, section number, hyperlink, appendix, and summary table against the body text it cites.
- Compare executive summaries, checklists, and FAQs against the governing normative clauses; surface every silent divergence as `CONTRADICTED`.
- Verify terminology consistency: one name per concept across all sections and templates.

## Disconfirmation pass

- Hunt ambiguous modal verbs ("should", "may", "typically") where a binding rule or concrete threshold is required.
- Look for unstated edge cases (retroactive changes, conflicting authorities, expired dates, missing owners).
- Separate confirmed document contradictions (`read`) from legal/domain interpretations requiring a licensed specialist (`UNTESTED`).
