# Adaptive Context Compiler

> **What this is:** a deterministic Python library for people who build their own AI host or client. No `wayslate` command, MCP tool or profile runs it, and it does not call or compress text with a model. To choose what an assistant reads in daily work, use `CONTEXT.toml` routing, `wayslate ask` and `wayslate slice`.

`tools/context_compiler.py` is a pure, non-authorizing context planner over host-bound snapshots. It validates a bounded dependency graph and typed intent parameters, closes mandatory dependencies in deterministic topological order, selects optional dependency groups atomically within a budget envelope, and optionally attaches contextual **Rule Cards** and **rules-only recovery** guidance when mandatory context overflows.

## Contract

1. **Pure and side-effect free:**
   - No filesystem I/O, network calls, subprocess execution, credentials, persistence, or dispatch.
   - The trusted host supplies the `Registry`, `allowed_sources`, `reader` callback, optional `counter`, and optional `RuleCard` entries.
   - Source keys are logical handles (`scope`, `key`, `revision`, `sha256`), never filesystem paths.

2. **Mandatory closure and atomic optional selection:**
   - Required modules are the topological closure of `registry.kernel`, `intent.required`, and `explicit`.
   - Missing, stale, digest-mismatched, non-UTF-8, oversized (`MAX_BYTES`), or out-of-scope required sources fail closed with `status="BLOCKED"`.
   - Optional dependency groups are evaluated atomically: if a group exceeds the available budget or fails scope/availability checks, the entire group is deferred with a diagnostic reason without mutating the required selection.

3. **Budget envelope and measurement:**
   - `Budget.default` is a recommendation floor (`suggested_budget = max(default, mandatory_cost)`), never an authority grant.
   - In automatic mode (`requested is None`), if a host-confirmed `hard_limit` is supplied, `available_budget = hard_limit - reserve` so relevant optional groups can use confirmed capacity. Explicit `requested` budgets are never inflated and are clamped by `hard_limit - reserve`.
   - Byte mode (`unit="bytes"`, `measurement_id="utf8-framed-v1"`) measures exact UTF-8 framed length without allocating the rendered prompt during planning.
   - Token mode (`unit="tokens"`) requires both an injected host `counter` and a `hard_limit`, measuring the complete framed selection rather than isolated sums.
   - Local resource safety bounds (`MAX_BYTES = 2_000_000`, `MAX_CONTEXT_BYTES = 8_000_000`) emit `SOURCE_BYTES_LIMIT` / `CONTEXT_BYTES_LIMIT` and are independent of model context windows.

4. **Contextual Rule Cards (pure, non-authorizing):**
   - `RuleCard` carries declarative constraints (`id`, `title`, `rules`, `applies_to_intents`, `priority`, optional `source`).
   - Cards are validated, filtered by resolved intent, scope-checked against `allowed_sources` when bound to a `Source`, and ordered deterministically by `(priority, id)`.
   - Rule cards never grant permissions, never modify `authority_status`, and never alter `operation_route`.

5. **Strict vs. Assisted Fidelity (`check_fidelity`):**
   - `fidelity="strict"` (default): verifies verbatim framed module integrity, exact byte-cost match against `selected_cost`, module ordering, non-execution flags, and forbids substituting a rules-only recovery payload for required context.
   - `fidelity="assisted"`: enforces the same non-authorizing and blocked-plan invariants while permitting host-assisted recovery guidance (`RULES_ONLY`) to be verified against `render_rule_cards`.

6. **Rules-Only Recovery on Mandatory Overflow:**
   - When `mandatory_cost > available_budget` and `allow_rules_only_recovery=True`, the compiler **still returns `status="BLOCKED"`, `reason="BUDGET_INSUFFICIENT"`** with `route_ready=False`, `operation_route=None`, and `selected=()`.
   - A blocked operation is **never** advanced. `materialize()` always refuses a blocked plan (`PLAN_BLOCKED_OR_STALE`).
   - Applicable `RuleCard` entries that fit within `available_budget` are attached as `recovery_rule_cards` (`recovery_mode="RULES_ONLY"` or `"RULES_ONLY_EMPTY"`) and can be rendered separately via `materialize_recovery(plan)` so the host can guide narrowing or re-scoping.

## Boundaries and Non-Goals

- `ContextPlan` is an immutable local data record, not a security token or proof of authorization (`authority_status == "NOT_EVALUATED"`, `executed == False`, `checkpoint_persisted == False`).
- A ready plan is labeled `PLAN_REQUIRES_AUTHORIZATION`. Only a trusted host adapter may translate `operation_route` into an allowlisted operation after independent identity, ACL, freshness, and grant verification.
- Never deserialize an untrusted or model-supplied plan as trusted host state.
- `materialize()` re-reads selected bytes and verifies pinned revision, digest, registry revision, and measured cost; remote freshness and response-checkpoint CAS publication remain host responsibilities.
- Gen10 tools, schemas, and default client behavior remain independent and unchanged.
