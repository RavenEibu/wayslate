# Framework History and Lineage

This directory records sanitized historical milestones leading up to Wayslate's extracted kit architecture. Current normative contracts live under `core/`, `contracts/`, `tools/`, and `modules/`.

It also keeps plans that were applied and texts that no longer guide the kit, for their reasons and their evidence:

- [Say clearly who can run Wayslate commands](variants-clarity-plan.md) (after `0.24.0`): why *portable* means only `wayslate.pyz`, and the runs and official pages behind the guide for cloud agents.
- [Open points after 0.25.0](open-points-0.25.0.md): what nobody has tried in the real place yet, the known limits, and what was looked at without a finding. The [changelog](../../CHANGELOG.md) of `0.26.0` names those that it closed.
- [Framework evolution channel](EVOLUTION.md) (`core/EVOLUTION.md` until `0.26.0`): how a repository told upstream progress from what it had adopted, before `wayslate rollout`.

## Pre-extraction Architecture Milestones

- **Foundation and Control Plane:** Established manifest-first discovery (`deployment-v2.schema.json`), `WorkContext` canonical task state, append-first durable deltas, the semantic `framework-evolution` observation channel (separating observed upstream progress from explicit local adoption), the mechanical evidence-layer claim ceiling (`tools/evidence_claim_gate.py`), source/remote/mirror coherence preflight (`tools/source_coherence.py`), and exact-match WorkContext freshness gating (`tools/work_context_freshness.py`).
- **Progressive Context and Source-Bound Evidence:** Introduced phase-bounded context planning (`phase_context_plan.py`), deterministic context routing (`tools/route_context.py`), bounded evidence contracts (`tools/evidence_contracts.py`), synthetic answer citation gating (`tools/synthetic_answer_citation_gate.py`), and reproducible context-budget probing (`context_budget_probe.py`).
- **Authority-First Workspace and Response Continuity:** Added authority-first operation routing and capability-driven executor selection (`tools/authority_workspace.py`, `core/AUTHORITY.md`) alongside mandatory response-boundary continuity with CAS and pinned readback (`tools/response_checkpoint.py`, `core/RESPONSE_CHECKPOINT.md`).
- **Initial Reference Terminal Client:** Delivered an early standalone reference terminal client and predisplay gate, establishing the baseline cut into Wayslate via `MANIFEST.toml` (archived at tag `v0.27.0` and superseded by `wayslate connect`, `wayslate mcp`, and `wayslate hooks`).
- **Adaptive Context Compiler and Monotonic Context Epochs:** Added the pure, non-authorizing adaptive context compiler (`tools/context_compiler.py`, `core/CONTEXT_COMPILER.md`) with contextual Rule Cards, strict vs. assisted fidelity verification, and non-advancing rules-only overflow recovery, plus the uint64 context epoch codec/verifier (`tools/context_epoch.py`) and optional `epoch` field in `contracts/work-context.schema.json`.

Some of these early parts left the kit in `0.27.0`, because no command used them: `framework_setup.py`, `workspace_mapper.py`, `seat_state.py`, `local_state.py`, `capability_action.py`, `phase_context_plan.py` and `context_budget_probe.py`. The tag `v0.26.0` still has them, and [the architecture page](../ARCHITECTURE.md#what-left-in-0270) says what to use instead.

## Multi-Seat to Cooperative Model Evolution

Earlier designs explored a seat-first multi-user model (`multi-seat-seat-context`) where each contributor maintained an independent private seat cursor alongside shared project state. Operational experience showed that shared project/task work should default to a **cooperative model** (`modules/team/`) centered on accepted `WorkContext` and proposal branches, without requiring a private seat checkout for ordinary shared reads or proposals. The owner-private portion of the earlier seat design is retained as an optional adapter (`modules/private-state/`) for personal agendas and role preferences.
