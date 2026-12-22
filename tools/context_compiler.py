"""Gen11 adaptive context compiler: pure, non-authorizing planning over host-bound snapshots.

No filesystem, network, subprocess, credentials, persistence or dispatch. The
trusted caller supplies the registry, allowed source handles, optional rule
cards and snapshot reader; this module cannot attest that caller. Gen10
remains independent and unchanged.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import re
from typing import Callable

ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}\Z")
SHA = re.compile(r"[a-f0-9]{40}\Z")
DIGEST = re.compile(r"[a-f0-9]{64}\Z")
MAX_MODULES = 128
MAX_RULE_CARDS = 64
MAX_RULES_PER_CARD = 64
MAX_BYTES = 2_000_000
MAX_CONTEXT_BYTES = 8_000_000
SCOPES = {"framework", "work", "seat"}
FIDELITY_MODES = {"strict", "assisted"}


class PlanError(ValueError):
    pass


@dataclass(frozen=True)
class Source:
    scope: str
    key: str
    revision: str
    sha256: str


@dataclass(frozen=True)
class Module:
    id: str
    source: Source
    dependencies: tuple[str, ...] = ()


@dataclass(frozen=True)
class Intent:
    id: str
    operation: str
    required: tuple[str, ...]
    parameters: tuple[tuple[str, str], ...] = ()
    task_required: bool = False


@dataclass(frozen=True)
class Registry:
    revision: str
    kernel: tuple[str, ...]
    modules: tuple[Module, ...]
    intents: tuple[Intent, ...]


@dataclass(frozen=True)
class Snapshot:
    source: Source
    content: bytes


@dataclass(frozen=True)
class RuleCard:
    """Pure, non-authorizing contextual rule card supplied by the trusted host.

    A rule card carries declarative constraints or recovery guidance for an
    intent or all intents. It never grants permissions, never alters authority,
    and never executes or routes an operation.
    """
    id: str
    title: str
    rules: tuple[str, ...]
    applies_to_intents: tuple[str, ...] = ()
    priority: int = 0
    source: Source | None = None


@dataclass(frozen=True)
class Budget:
    default: int
    requested: int | None = None
    hard_limit: int | None = None
    reserve: int = 0
    unit: str = "bytes"
    measurement_id: str = "utf8-framed-v1"


@dataclass(frozen=True)
class FidelityResult:
    ok: bool
    mode: str
    violations: tuple[str, ...] = ()


@dataclass(frozen=True)
class ContextPlan:
    status: str
    reason: str | None = None
    registry_revision: str | None = None
    intent: str | None = None
    task: str | None = None
    required: tuple[str, ...] = ()
    selected: tuple[Module, ...] = ()
    deferred: tuple[tuple[str, str], ...] = ()
    budget: Budget | None = None
    mandatory_cost: int | None = None
    suggested_budget: int | None = None
    available_budget: int | None = None
    selected_cost: int | None = None
    operation_route: tuple[str, tuple[tuple[str, str | int | bool], ...]] | None = None
    rule_cards: tuple[RuleCard, ...] = ()
    fidelity: str = "strict"
    recovery_mode: str | None = None
    recovery_rule_cards: tuple[RuleCard, ...] = ()
    recovery_cost: int | None = None
    schema: str = "genx/context-plan-v1-candidate"
    authority_status: str = "NOT_EVALUATED"
    executed: bool = False
    checkpoint_persisted: bool = False
    measured_scope: str = "FRAMED_CONTEXT_ONLY_RESERVE_SUPPLIED_BY_HOST"
    # (rule card id, reason) for every applicable card that recovery could not keep.
    recovery_omitted: tuple[tuple[str, str], ...] = ()

    @property
    def route_ready(self) -> bool:
        return self.status == "PLAN_REQUIRES_AUTHORIZATION"


Reader = Callable[[Source], Snapshot]
Counter = Callable[[bytes], int]


def _id(x):
    return isinstance(x, str) and ID.fullmatch(x) is not None


def _ids(xs):
    return isinstance(xs, tuple) and len(xs) <= MAX_MODULES and all(_id(x) for x in xs)


def _source(s):
    return (isinstance(s, Source) and s.scope in SCOPES and _id(s.key)
            and isinstance(s.revision, str) and SHA.fullmatch(s.revision)
            and isinstance(s.sha256, str) and DIGEST.fullmatch(s.sha256))


def _validate_rule_cards(cards, intents, allowed_sources):
    if not isinstance(cards, tuple) or len(cards) > MAX_RULE_CARDS:
        raise PlanError("INVALID_RULE_CARDS")
    seen = set()
    for card in cards:
        if (not isinstance(card, RuleCard) or not _id(card.id) or card.id in seen
                or not isinstance(card.title, str) or not card.title.strip()
                or len(card.title) > 256 or "\x00" in card.title
                or not isinstance(card.rules, tuple)
                or not 1 <= len(card.rules) <= MAX_RULES_PER_CARD
                or any(not isinstance(r, str) or not r.strip() or len(r) > 1024 or "\x00" in r
                       for r in card.rules)
                or not _ids(card.applies_to_intents)
                or type(card.priority) is not int or card.priority < 0
                or (card.source is not None and not _source(card.source))):
            raise PlanError("INVALID_RULE_CARDS")
        if any(intent_id not in intents for intent_id in card.applies_to_intents):
            raise PlanError("UNKNOWN_RULE_CARD_INTENT")
        seen.add(card.id)
    # Return cards deterministically ordered by (priority, id).
    ordered = tuple(sorted(cards, key=lambda c: (c.priority, c.id)))
    return ordered


def _select_rule_cards(cards, intent_id, allowed_sources):
    applicable = []
    for card in cards:
        if card.applies_to_intents and intent_id not in card.applies_to_intents:
            continue
        if card.source is not None and card.source not in allowed_sources:
            raise PlanError("SOURCE_SCOPE_DENIED")
        applicable.append(card)
    return tuple(applicable)


def render_rule_cards(cards: tuple[RuleCard, ...]) -> bytes:
    """Deterministically render validated RuleCard entries as framed UTF-8 bytes."""
    if not isinstance(cards, tuple) or not all(isinstance(c, RuleCard) for c in cards):
        raise PlanError("INVALID_RULE_CARDS")
    parts = []
    for card in cards:
        body = f"# {card.title}\n" + "\n".join(f"- {rule}" for rule in card.rules)
        raw = body.encode("utf-8")
        parts.append(b"=== rule-card:" + card.id.encode("ascii") + b" ===\n" + raw + b"\n\n")
    rendered = b"".join(parts)
    if len(rendered) > MAX_CONTEXT_BYTES:
        raise PlanError("CONTEXT_BYTES_LIMIT")
    return rendered


def _measure_rule_cards(cards, budget, counter):
    if not cards:
        return 0
    rendered = render_rule_cards(cards)
    if budget.unit == "bytes":
        return len(rendered)
    try:
        n = counter(rendered)
    except Exception:
        raise PlanError("MEASUREMENT_FAILED") from None
    if type(n) is not int or n < 0 or (len(rendered) and n == 0):
        raise PlanError("INVALID_MEASUREMENT")
    return n


def _graph(reg):
    if (not isinstance(reg, Registry) or not isinstance(reg.revision, str)
            or not SHA.fullmatch(reg.revision) or not _ids(reg.kernel) or not reg.kernel
            or not isinstance(reg.modules, tuple) or not 1 <= len(reg.modules) <= MAX_MODULES
            or not isinstance(reg.intents, tuple) or not 1 <= len(reg.intents) <= MAX_MODULES):
        raise PlanError("INVALID_REGISTRY")
    mods, intents, sources = {}, {}, set()
    for m in reg.modules:
        if (not isinstance(m, Module) or not _id(m.id) or m.id in mods
                or not _source(m.source) or not _ids(m.dependencies)):
            raise PlanError("INVALID_MODULE")
        key = (m.source.scope, m.source.key)
        if key in sources:
            raise PlanError("DUPLICATE_SOURCE")
        sources.add(key)
        mods[m.id] = m
    for i in reg.intents:
        if (not isinstance(i, Intent) or not _id(i.id) or i.id in intents or not _id(i.operation)
                or not _ids(i.required) or type(i.task_required) is not bool
                or not isinstance(i.parameters, tuple) or len(i.parameters) > 32):
            raise PlanError("INVALID_INTENT")
        fields = set()
        for pair in i.parameters:
            if (not isinstance(pair, tuple) or len(pair) != 2 or not _id(pair[0])
                    or pair[0] in fields or pair[0] == "task" or pair[1] not in ("str", "id", "int", "bool")):
                raise PlanError("INVALID_PARAMETER_SCHEMA")
            fields.add(pair[0])
        intents[i.id] = i
    # Validate the entire trusted graph, without reading any source content.
    _closure(mods, (*reg.kernel, *(m for i in reg.intents for m in i.required), *mods))
    return mods, intents


def _closure(mods, roots):
    ordered, done, active = [], set(), set()

    def visit(key):
        if key in active:
            raise PlanError("DEPENDENCY_CYCLE")
        if key in done:
            return
        if key not in mods:
            raise PlanError("UNKNOWN_MODULE")
        active.add(key)
        for dep in mods[key].dependencies:
            visit(dep)
        active.remove(key)
        done.add(key)
        ordered.append(key)

    for root in roots:
        visit(root)
    return tuple(ordered)


def _read(module, allowed, reader):
    if module.source not in allowed:
        raise PlanError("SOURCE_SCOPE_DENIED")
    try:
        snap = reader(module.source)
    except Exception:
        raise PlanError("SOURCE_UNAVAILABLE") from None
    if (not isinstance(snap, Snapshot) or snap.source != module.source
            or not isinstance(snap.content, bytes) or not snap.content):
        raise PlanError("SOURCE_STALE_OR_INVALID")
    if len(snap.content) > MAX_BYTES:
        raise PlanError("SOURCE_BYTES_LIMIT")
    if hashlib.sha256(snap.content).hexdigest() != module.source.sha256:
        raise PlanError("SOURCE_STALE_OR_INVALID")
    try:
        snap.content.decode("utf-8", errors="strict")
    except UnicodeError:
        raise PlanError("SOURCE_NOT_UTF8") from None
    return snap.content


def _recover_rule_cards(cards, available, budget, counter):
    """Keep the cards that fit, by priority. Return (kept, omitted with reasons, cost).

    Cards arrive ordered by priority, where 0 matters most. Once one is left out, no card of a
    lower priority may take its place: a partial payload must not hide a more important rule.
    """
    kept, omitted, cost, blocked_at = (), [], 0, None
    for card in cards:
        if blocked_at is not None and card.priority > blocked_at:
            omitted.append((card.id, "HIGHER_PRIORITY_OMITTED"))
            continue
        card_cost = _measure_rule_cards((*kept, card), budget, counter)
        if card_cost <= available:
            kept, cost = (*kept, card), card_cost
        else:
            omitted.append((card.id, "RECOVERY_BUDGET"))
            blocked_at = card.priority
    return kept, tuple(omitted), cost


def _framed_size(keys, contents, prefix=b""):
    # Exact byte length of the framing emitted by _render. No prompt allocation
    # while accumulating sources or measuring in byte mode.
    size = len(prefix) + sum(len(k) + 11 + len(contents[k]) for k in keys)
    if size > MAX_CONTEXT_BYTES:
        raise PlanError("CONTEXT_BYTES_LIMIT")
    return size


def _render(keys, contents, prefix=b""):
    _framed_size(keys, contents, prefix)
    return prefix + b"".join(b"=== " + key.encode("ascii") + b" ===\n" + contents[key] + b"\n\n" for key in keys)


def _budget(b, counter):
    if (not isinstance(b, Budget) or b.unit not in ("bytes", "tokens") or not _id(b.measurement_id)
            or any(type(n) is not int or n < 0 for n in (b.default, b.reserve))
            or any(n is not None and (type(n) is not int or n < 0) for n in (b.requested, b.hard_limit))
            or (b.hard_limit is not None and b.reserve > b.hard_limit)):
        raise PlanError("INVALID_BUDGET")
    if b.unit == "tokens" and (not callable(counter) or b.hard_limit is None):
        raise PlanError("TOKEN_MEASUREMENT_UNAVAILABLE")
    if b.unit == "bytes" and (counter is not None or b.measurement_id != "utf8-framed-v1"):
        raise PlanError("INVALID_BYTE_MEASUREMENT")

    def cost(keys, contents, prefix=b""):
        size = _framed_size(keys, contents, prefix)
        if b.unit == "bytes":
            return size
        try:
            n = counter(_render(keys, contents, prefix))
        except Exception:
            raise PlanError("MEASUREMENT_FAILED") from None
        if type(n) is not int or n < 0 or (size and n == 0):
            raise PlanError("INVALID_MEASUREMENT")
        return n

    return cost


def _params(intent, parameters, task):
    if not isinstance(parameters, dict) or set(parameters) != {k for k, _ in intent.parameters}:
        raise PlanError("MISSING_OR_UNKNOWN_ARGUMENT")
    out = []
    for k, kind in intent.parameters:
        v = parameters[k]
        ok = {"str": isinstance(v, str) and len(v) <= 4096 and "\x00" not in v,
              "id": _id(v), "int": type(v) is int and abs(v) <= 2**53 - 1,
              "bool": type(v) is bool}[kind]
        if not ok:
            raise PlanError("INVALID_ARGUMENT")
        out.append((k, v))
    if intent.task_required and task is None:
        raise PlanError("TASK_REQUIRED")
    if task is not None:
        out.append(("task", task))
    return tuple(out)


def compile_context(registry: Registry, *, intent_candidates: tuple[str, ...],
                    task_candidates: tuple[str, ...] = (), parameters: dict,
                    explicit: tuple[str, ...] = (), optional: tuple[str, ...] = (),
                    allowed_sources: frozenset[Source], reader: Reader, budget: Budget,
                    counter: Counter | None = None,
                    rule_cards: tuple[RuleCard, ...] = (),
                    fidelity: str = "strict",
                    allow_rules_only_recovery: bool = False) -> ContextPlan:
    """Compile a host-resolved request. No natural-language classifier or dispatch.

    Candidate ordering/identity/allowed sources are host inputs, never model grants.
    Required-first selection follows E0.6 phase planner semantics; optional closure
    is atomic. Budget costs refer to exact framed content, not the whole host prompt.
    Rule cards are pure, non-authorizing contextual constraints. Applicable cards
    are mandatory: they are charged to the budget first, and materialize() puts them
    before the modules, so a full budget blocks instead of dropping rules. When mandatory
    context overflows and allow_rules_only_recovery is True, the plan remains
    BLOCKED (never advancing the operation) while attaching applicable rule cards
    that fit within available_budget for host recovery guidance.
    """
    try:
        if fidelity not in FIDELITY_MODES:
            raise PlanError("INVALID_FIDELITY_MODE")
        if type(allow_rules_only_recovery) is not bool:
            raise PlanError("INVALID_REQUEST_OR_HOST_INPUT")
        mods, intents = _graph(registry)
        cost = _budget(budget, counter)
        if (not all(_ids(v) for v in (intent_candidates, task_candidates, explicit, optional))
                or not isinstance(allowed_sources, frozenset) or not all(_source(s) for s in allowed_sources)
                or not callable(reader)):
            raise PlanError("INVALID_REQUEST_OR_HOST_INPUT")
        validated_cards = _validate_rule_cards(rule_cards, intents, allowed_sources)
        choices, tasks = tuple(dict.fromkeys(intent_candidates)), tuple(dict.fromkeys(task_candidates))
        if len(choices) != 1 or choices[0] not in intents:
            raise PlanError("INTENT_UNRESOLVED")
        if len(tasks) > 1:
            raise PlanError("TASK_AMBIGUOUS")
        intent, task = intents[choices[0]], tasks[0] if tasks else None
        params = _params(intent, parameters, task)
        applicable_cards = _select_rule_cards(validated_cards, intent.id, allowed_sources)
        required = _closure(mods, (*registry.kernel, *intent.required, *explicit))
        if any(mods[k].source not in allowed_sources for k in required):
            raise PlanError("SOURCE_SCOPE_DENIED")
        contents = {}
        for k in required:
            contents[k] = _read(mods[k], allowed_sources, reader)
            _framed_size(tuple(contents), contents)
        rules = render_rule_cards(applicable_cards)
        mandatory = cost(required, contents, rules)
        suggestion = max(budget.default, mandatory)
        # The suggestion is the mandatory/default floor, not an automatic cap.
        # A trusted host's actual envelope permits relevant optional groups to
        # use the remaining capacity. An explicit request is always respected.
        ceiling = None if budget.hard_limit is None else budget.hard_limit - budget.reserve
        if budget.requested is None:
            available = suggestion if ceiling is None else ceiling
        else:
            available = budget.requested if ceiling is None else min(budget.requested, ceiling)
        common = dict(registry_revision=registry.revision, intent=intent.id, task=task,
                      required=required, budget=budget, mandatory_cost=mandatory,
                      suggested_budget=suggestion, available_budget=available,
                      fidelity=fidelity)
        if mandatory > available:
            if allow_rules_only_recovery:
                picked, omitted, recovery_cost = _recover_rule_cards(
                    applicable_cards, available, budget, counter)
                mode = "RULES_ONLY" if picked else "RULES_ONLY_EMPTY"
                return ContextPlan(
                    "BLOCKED",
                    "BUDGET_INSUFFICIENT",
                    recovery_mode=mode,
                    recovery_rule_cards=picked,
                    recovery_cost=recovery_cost,
                    recovery_omitted=omitted,
                    **common,
                )
            return ContextPlan("BLOCKED", "BUDGET_INSUFFICIENT", **common)
        selected, deferred = list(required), []
        for key in dict.fromkeys(optional):
            if key in selected:
                continue
            try:
                group = [k for k in _closure(mods, (key,)) if k not in selected]
                if any(mods[k].source not in allowed_sources for k in group):
                    raise PlanError("SOURCE_SCOPE_DENIED")
                for k in group:
                    if k not in contents:
                        contents[k] = _read(mods[k], allowed_sources, reader)
                        _framed_size(tuple(contents), contents)
                if cost((*selected, *group), contents, rules) > available:
                    raise PlanError("OPTIONAL_BUDGET")
                selected.extend(group)
            except PlanError as exc:
                if str(exc) in {"MEASUREMENT_FAILED", "INVALID_MEASUREMENT"}:
                    raise
                deferred.append((key, str(exc)))
                contents = {k: contents[k] for k in selected}
        selected_cost = cost(selected, contents, rules)
        if selected_cost > available:
            raise PlanError("MEASUREMENT_CHANGED")
        return ContextPlan("PLAN_REQUIRES_AUTHORIZATION", selected=tuple(mods[k] for k in selected),
                           deferred=tuple(deferred), selected_cost=selected_cost,
                           operation_route=(intent.operation, params),
                           rule_cards=applicable_cards, **common)
    except PlanError as exc:
        return ContextPlan("BLOCKED", str(exc))
    except (TypeError, AttributeError, ValueError, OverflowError):
        return ContextPlan("BLOCKED", "INVALID_INPUT")


def materialize(plan: ContextPlan, *, current_registry_revision: str,
                allowed_sources: frozenset[Source], reader: Reader,
                counter: Counter | None = None) -> bytes:
    """Render the plan's rule cards, then the exact selected bytes read again.

    The trusted host must still check current authority
    and use its existing response finalizer. This is not an execution receipt.
    """
    if (not isinstance(plan, ContextPlan) or not plan.route_ready
            or plan.registry_revision != current_registry_revision or plan.budget is None):
        raise PlanError("PLAN_BLOCKED_OR_STALE")
    cost = _budget(plan.budget, counter)
    if not isinstance(allowed_sources, frozenset) or not callable(reader):
        raise PlanError("INVALID_HOST_INPUT")
    if any(m.source not in allowed_sources for m in plan.selected):
        raise PlanError("SOURCE_SCOPE_DENIED")
    if any(card.source is not None and card.source not in allowed_sources for card in plan.rule_cards):
        raise PlanError("SOURCE_SCOPE_DENIED")
    rules = render_rule_cards(plan.rule_cards)
    contents = {m.id: _read(m, allowed_sources, reader) for m in plan.selected}
    keys = tuple(m.id for m in plan.selected)
    measured = cost(keys, contents, rules)
    if measured != plan.selected_cost or measured > plan.available_budget:
        raise PlanError("PLAN_COST_CHANGED")
    return _render(keys, contents, rules)


def materialize_recovery(plan: ContextPlan) -> bytes:
    """Render rules-only recovery payload for a BLOCKED overflow plan.

    Never materializes module content or operation routes; only returns framed
    rule cards when the plan is BLOCKED in RULES_ONLY recovery mode.
    """
    if (not isinstance(plan, ContextPlan) or plan.status != "BLOCKED"
            or plan.route_ready or plan.operation_route is not None
            or plan.recovery_mode != "RULES_ONLY" or not plan.recovery_rule_cards):
        raise PlanError("RECOVERY_NOT_AVAILABLE")
    return render_rule_cards(plan.recovery_rule_cards)


def check_fidelity(plan: ContextPlan, *, rendered: bytes | None = None,
                   expected_mode: str | None = None) -> FidelityResult:
    """Verify strict vs assisted fidelity invariants on a ContextPlan.

    Pure, non-authorizing check: validates non-execution invariants, mode match,
    blocked-plan non-advancement, and (when rendered bytes are provided) exact
    framing/order/cost integrity for strict mode or rule-card framing for
    assisted recovery.
    """
    violations: list[str] = []
    if not isinstance(plan, ContextPlan):
        return FidelityResult(False, "unknown", ("INVALID_PLAN",))
    mode = plan.fidelity
    if mode not in FIDELITY_MODES:
        violations.append("INVALID_FIDELITY_MODE")
    if expected_mode is not None and mode != expected_mode:
        violations.append(f"FIDELITY_MODE_MISMATCH:{mode}!={expected_mode}")
    if plan.authority_status != "NOT_EVALUATED":
        violations.append("AUTHORITY_STATUS_TAMPERED")
    if plan.executed:
        violations.append("EXECUTION_FLAG_SET")
    if plan.checkpoint_persisted:
        violations.append("CHECKPOINT_FLAG_SET")
    if not plan.route_ready:
        if plan.operation_route is not None:
            violations.append("BLOCKED_PLAN_HAS_ROUTE")
        if plan.selected:
            violations.append("BLOCKED_PLAN_HAS_SELECTED_MODULES")
    else:
        if plan.recovery_mode is not None:
            violations.append("READY_PLAN_HAS_RECOVERY_MODE")
        selected_ids = tuple(m.id for m in plan.selected)
        if not all(req in selected_ids for req in plan.required):
            violations.append("MISSING_REQUIRED_MODULE")
        if mode == "strict" and rendered is not None:
            if not isinstance(rendered, bytes):
                violations.append("RENDERED_NOT_BYTES")
            else:
                if plan.budget is not None and plan.budget.unit == "bytes":
                    if len(rendered) != plan.selected_cost:
                        violations.append("STRICT_BYTE_COST_MISMATCH")
                    if plan.available_budget is not None and len(rendered) > plan.available_budget:
                        violations.append("STRICT_BUDGET_EXCEEDED")
                rules = render_rule_cards(plan.rule_cards)
                if not rendered.startswith(rules):
                    violations.append("STRICT_MISSING_RULE_CARDS")
                cursor = len(rules)
                for mod in plan.selected:
                    marker = b"=== " + mod.id.encode("ascii") + b" ===\n"
                    pos = rendered.find(marker, cursor)
                    if pos < 0:
                        violations.append(f"STRICT_MISSING_FRAME:{mod.id}")
                        break
                    cursor = pos + len(marker)
    if mode == "strict" and plan.recovery_mode == "RULES_ONLY" and rendered is not None:
        violations.append("STRICT_DISALLOWS_RECOVERY_SUBSTITUTION")
    if mode == "assisted" and plan.recovery_mode == "RULES_ONLY" and rendered is not None:
        if not isinstance(rendered, bytes) or rendered != render_rule_cards(plan.recovery_rule_cards):
            violations.append("ASSISTED_RECOVERY_PAYLOAD_MISMATCH")
    return FidelityResult(not violations, mode, tuple(violations))
