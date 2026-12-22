"""Synthetic Gen11 context compiler tests (P0 + P1). No live provider or host qualification."""
import hashlib
import sys
import unittest
from dataclasses import replace
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[2] / "tools"
if TOOLS.is_dir() and str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

from context_compiler import (
    Budget,
    ContextPlan,
    FidelityResult,
    Intent,
    Module,
    PlanError,
    Registry,
    RuleCard,
    Snapshot,
    Source,
    check_fidelity,
    compile_context,
    materialize,
    materialize_recovery,
    render_rule_cards,
)

REV = "a" * 40


class CompilerTests(unittest.TestCase):
    def setUp(self):
        self.data = {}
        self.calls = []

        def module(name, scope="work", deps=(), raw=None):
            raw = raw if raw is not None else (name + " á").encode()
            source = Source(scope, name, REV, hashlib.sha256(raw).hexdigest())
            self.data[source] = raw
            return Module(name, source, deps)

        self.mods = (
            module("base", "framework"),
            module("kernel", "framework", ("base",)),
            module("required", deps=("base",)),
            module("extra", deps=("required",)),
            module("optional-dep"),
            module("optional", deps=("optional-dep",)),
            module("private", "seat"),
        )
        self.reg = Registry(
            REV,
            ("kernel",),
            self.mods,
            (
                Intent("read", "work.read", ("required",), (("query", "str"),), True),
                Intent("other", "work.read", ("required",)),
            ),
        )
        self.allowed = frozenset(m.source for m in self.mods if m.source.scope != "seat")

    def read(self, source):
        self.calls.append(source.key)
        return Snapshot(source, self.data[source])

    def plan(self, **overrides):
        args = dict(
            intent_candidates=("read",),
            task_candidates=("T1",),
            parameters={"query": "q"},
            allowed_sources=self.allowed,
            reader=self.read,
            budget=Budget(2000),
        )
        args.update(overrides)
        return compile_context(self.reg, **args)

    def blocked(self, plan, reason):
        self.assertEqual((plan.status, plan.reason), ("BLOCKED", reason))
        self.assertFalse(plan.route_ready)
        self.assertIsNone(plan.operation_route)
        self.assertEqual(plan.selected, ())

    def test_a01_required_closure_dedup_order(self):
        p = self.plan(explicit=("extra", "base", "extra"), optional=("required",))
        self.assertEqual(p.required, ("base", "kernel", "required", "extra"))
        self.assertEqual(tuple(m.id for m in p.selected), p.required)
        self.assertEqual(self.calls, list(p.required))

    def test_a02_invalid_graph_and_scope(self):
        original = self.reg
        for deps, reason in [(("kernel",), "DEPENDENCY_CYCLE"), (("unknown",), "UNKNOWN_MODULE")]:
            self.reg = replace(original, modules=(replace(self.mods[0], dependencies=deps), *self.mods[1:]))
            self.blocked(self.plan(), reason)
        self.reg = original
        self.blocked(self.plan(explicit=("private",)), "SOURCE_SCOPE_DENIED")
        self.assertEqual(self.calls, [])

    def test_a03_missing_and_changed_required(self):
        source = self.mods[2].source
        original = self.data.pop(source)
        self.blocked(self.plan(), "SOURCE_UNAVAILABLE")
        self.data[source] = original + b"x"
        self.blocked(self.plan(), "SOURCE_STALE_OR_INVALID")
        self.data[source] = original
        self.blocked(
            self.plan(reader=lambda s: Snapshot(replace(s, revision="b" * 40), self.data[s])),
            "SOURCE_STALE_OR_INVALID",
        )

    def test_a04_optional_group_atomic(self):
        baseline = self.plan()
        p = self.plan(optional=("optional",), budget=Budget(0, baseline.mandatory_cost))
        self.assertEqual(tuple(m.id for m in p.selected), baseline.required)
        self.assertEqual(p.deferred, (("optional", "OPTIONAL_BUDGET"),))
        del self.data[self.mods[5].source]
        p = self.plan(optional=("optional",))
        self.assertEqual(tuple(m.id for m in p.selected), baseline.required)
        self.assertEqual(p.deferred, (("optional", "SOURCE_UNAVAILABLE"),))

    def test_a05_suggestion_same_cost(self):
        p = self.plan(budget=Budget(1))
        self.assertTrue(p.route_ready)
        self.assertEqual(p.suggested_budget, p.mandatory_cost)
        self.assertEqual(p.selected_cost, p.available_budget)

    def test_a06_explicit_zero_and_hard_limit(self):
        cost = self.plan().mandatory_cost
        for b in (Budget(2000, 0), Budget(2000, cost - 1), Budget(2000, hard_limit=cost + 9, reserve=10)):
            self.blocked(self.plan(budget=b), "BUDGET_INSUFFICIENT")
        self.assertTrue(self.plan(budget=Budget(2000, cost, cost + 10, 10)).route_ready)

    def test_a07_measure_framed_content_and_missing_tokenizer(self):
        p = self.plan()
        data = materialize(p, current_registry_revision=REV, allowed_sources=self.allowed, reader=self.read)
        self.assertEqual(p.selected_cost, len(data))
        self.assertGreater(len(data), len(data.decode()))
        b = Budget(1000, hard_limit=2000, unit="tokens", measurement_id="synthetic-counter")
        self.blocked(self.plan(budget=b), "TOKEN_MEASUREMENT_UNAVAILABLE")
        counter = lambda raw: len(raw.decode())
        p = self.plan(budget=b, counter=counter)
        self.assertEqual(p.selected_cost, counter(data))
        with self.assertRaises(PlanError):
            materialize(
                p,
                current_registry_revision=REV,
                allowed_sources=self.allowed,
                reader=self.read,
                counter=lambda _: 1,
            )
        self.reg = replace(self.reg, modules=(*self.mods, replace(self.mods[0], id="duplicate")))
        self.blocked(self.plan(), "DUPLICATE_SOURCE")

    def test_a08_arguments_fail_without_reads(self):
        self.blocked(self.plan(task_candidates=()), "TASK_REQUIRED")
        self.blocked(self.plan(task_candidates=("T1", "T2")), "TASK_AMBIGUOUS")
        self.blocked(self.plan(intent_candidates=("read", "other")), "INTENT_UNRESOLVED")
        self.blocked(self.plan(parameters={}), "MISSING_OR_UNKNOWN_ARGUMENT")
        self.assertEqual(self.calls, [])

    def test_a09_opaque_typed_values(self):
        raw = '--flag; $(echo x) "quote"\nnext'
        p = self.plan(parameters={"query": raw})
        self.assertEqual(p.operation_route, ("work.read", (("query", raw), ("task", "T1"))))
        self.blocked(self.plan(parameters={"query": "x\x00"}), "INVALID_ARGUMENT")
        self.blocked(self.plan(parameters={"query": raw, "command": "other"}), "MISSING_OR_UNKNOWN_ARGUMENT")

    def test_a10_never_authorizes_or_executes(self):
        p = self.plan()
        self.assertEqual(p.authority_status, "NOT_EVALUATED")
        self.assertFalse(p.executed)
        self.assertFalse(p.checkpoint_persisted)
        self.blocked(self.plan(allowed_sources=frozenset()), "SOURCE_SCOPE_DENIED")

    def test_a11_private_not_read(self):
        p = self.plan(optional=("private",))
        self.assertTrue(p.route_ready)
        self.assertEqual(p.deferred, (("private", "SOURCE_SCOPE_DENIED"),))
        self.assertNotIn("private", self.calls)

    def test_a12_materialize_stale(self):
        p = self.plan()
        with self.assertRaisesRegex(PlanError, "PLAN_BLOCKED_OR_STALE"):
            materialize(p, current_registry_revision="b" * 40, allowed_sources=self.allowed, reader=self.read)
        self.data[self.mods[0].source] += b"changed"
        with self.assertRaisesRegex(PlanError, "SOURCE_STALE_OR_INVALID"):
            materialize(p, current_registry_revision=REV, allowed_sources=self.allowed, reader=self.read)

    def test_a13_plan_is_immutable_and_no_side_effect(self):
        p = self.plan()
        with self.assertRaises(AttributeError):
            p.status = "AUTHORIZED"
        self.assertFalse(p.checkpoint_persisted)
        self.assertEqual(p.schema, "genx/context-plan-v1-candidate")

    def test_a14_two_synthetic_domain_intents(self):
        p = self.plan()
        q = self.plan(intent_candidates=("other",), task_candidates=(), parameters={})
        self.assertEqual((p.required, p.selected_cost), (q.required, q.selected_cost))
        self.assertEqual(p.authority_status, q.authority_status)

    def test_auto_uses_confirmed_envelope_not_default_floor(self):
        baseline = self.plan()
        wanted = self.plan(optional=("optional",))
        cap = wanted.selected_cost + 100
        auto = self.plan(optional=("optional",), budget=Budget(1, hard_limit=cap, reserve=100))
        self.assertEqual(auto.suggested_budget, baseline.mandatory_cost)
        self.assertEqual(auto.available_budget, wanted.selected_cost)
        self.assertEqual(auto.selected, wanted.selected)
        for limit in (Budget(1), Budget(1, baseline.mandatory_cost, cap, 100)):
            limited = self.plan(optional=("optional",), budget=limit)
            self.assertEqual(limited.selected, baseline.selected)
            self.assertEqual(limited.deferred, (("optional", "OPTIONAL_BUDGET"),))

    def test_large_context_synthetic_counter_not_model_tokens(self):
        # Synthetic whitespace units; deliberately not a tokenizer or GPU receipt.
        from context_compiler import MAX_CONTEXT_BYTES

        def fixture(name, count, deps=()):
            raw = b"context " * count
            source = Source("framework", name, REV, hashlib.sha256(raw).hexdigest())
            self.data[source] = raw
            return Module(name, source, deps)

        modules = (
            fixture("kernel", 4000),
            fixture("core", 6000, ("kernel",)),
            fixture("medium", 16000),
            fixture("deep", 30000),
            fixture("history", 60000),
        )
        self.reg = Registry(REV, ("kernel",), modules, (Intent("read", "work.read", ("core",)),))
        self.allowed = frozenset(m.source for m in modules)
        counter = lambda raw: len(raw.split())
        for ceiling, names in (
            (8192, ()),
            (16384, ("kernel", "core")),
            (32768, ("kernel", "core", "medium")),
            (65536, ("kernel", "core", "medium", "deep")),
            (131072, ("kernel", "core", "medium", "deep", "history")),
        ):
            with self.subTest(ceiling=ceiling):
                plan = self.plan(
                    parameters={},
                    optional=("medium", "deep", "history"),
                    budget=Budget(
                        4096,
                        hard_limit=ceiling,
                        reserve=4096,
                        unit="tokens",
                        measurement_id="synthetic-whitespace",
                    ),
                    counter=counter,
                )
                if not names:
                    self.blocked(plan, "BUDGET_INSUFFICIENT")
                    continue
                self.assertEqual(tuple(m.id for m in plan.selected), names)
                raw = materialize(
                    plan,
                    current_registry_revision=REV,
                    allowed_sources=self.allowed,
                    reader=self.read,
                    counter=counter,
                )
                self.assertLessEqual(counter(raw), ceiling - 4096)
                self.assertEqual(counter(raw), plan.selected_cost)
                self.assertLess(len(raw), MAX_CONTEXT_BYTES)
                self.assertFalse(plan.executed)

    def test_byte_planning_does_not_allocate_rendered_prompt(self):
        from unittest.mock import patch

        with patch("context_compiler._render", side_effect=AssertionError("unexpected render")):
            p = self.plan(optional=("optional",))
        raw = materialize(p, current_registry_revision=REV, allowed_sources=self.allowed, reader=self.read)
        self.assertEqual(p.selected_cost, len(raw))

    def test_source_byte_safety_bound_is_not_a_freshness_error(self):
        from context_compiler import MAX_BYTES

        module = self.mods[0]
        raw = b"x" * (MAX_BYTES + 1)
        source = replace(module.source, sha256=hashlib.sha256(raw).hexdigest())
        self.data[source] = raw
        self.reg = replace(self.reg, modules=(replace(module, source=source), *self.mods[1:]))
        self.allowed = self.allowed | {source}
        self.blocked(self.plan(), "SOURCE_BYTES_LIMIT")

    def test_aggregate_bound_matches_exact_framing(self):
        from context_compiler import MAX_CONTEXT_BYTES, _framed_size, _render

        keys = ("a", "b", "c", "d")
        contents = {k: b"x" * (MAX_CONTEXT_BYTES // 4 - 12) for k in keys}
        self.assertEqual(_framed_size(keys, contents), MAX_CONTEXT_BYTES)
        self.assertEqual(len(_render(keys, contents)), MAX_CONTEXT_BYTES)
        contents["d"] += b"x"
        with self.assertRaisesRegex(PlanError, "CONTEXT_BYTES_LIMIT"):
            _framed_size(keys, contents)

    # --- P1 tests: Rule Cards, Strict vs Assisted Fidelity, Rules-Only Recovery ---

    def test_p1_rule_cards_selection_ordering_and_non_authorizing(self):
        cards = (
            RuleCard("z-global", "Global Guard", ("Never invent citations.",), priority=10),
            RuleCard("a-read", "Read Rule", ("Stay within declared scope.",), applies_to_intents=("read",), priority=5),
            RuleCard("b-other", "Other Only", ("Only for other intent.",), applies_to_intents=("other",), priority=1),
        )
        p = self.plan(rule_cards=cards)
        self.assertTrue(p.route_ready)
        self.assertEqual(tuple(c.id for c in p.rule_cards), ("a-read", "z-global"))
        self.assertEqual(p.authority_status, "NOT_EVALUATED")
        self.assertFalse(p.executed)
        rendered = render_rule_cards(p.rule_cards)
        self.assertIn(b"=== rule-card:a-read ===", rendered)
        self.assertIn(b"=== rule-card:z-global ===", rendered)
        self.assertNotIn(b"b-other", rendered)

    def test_p1_rule_cards_validation_and_scope_denial(self):
        private_source = self.mods[-1].source
        denied_card = RuleCard("seat-card", "Private Rule", ("Do not leak.",), source=private_source)
        self.blocked(self.plan(rule_cards=(denied_card,)), "SOURCE_SCOPE_DENIED")

        bad_intent_card = RuleCard("bad-intent", "Unknown", ("Rule.",), applies_to_intents=("nonexistent",))
        self.blocked(self.plan(rule_cards=(bad_intent_card,)), "UNKNOWN_RULE_CARD_INTENT")

        dup_cards = (
            RuleCard("dup", "One", ("R1",)),
            RuleCard("dup", "Two", ("R2",)),
        )
        self.blocked(self.plan(rule_cards=dup_cards), "INVALID_RULE_CARDS")

        empty_rules = RuleCard("empty", "Empty", ())
        self.blocked(self.plan(rule_cards=(empty_rules,)), "INVALID_RULE_CARDS")

    def test_p1_strict_vs_assisted_fidelity_check(self):
        p_strict = self.plan(fidelity="strict")
        raw = materialize(p_strict, current_registry_revision=REV, allowed_sources=self.allowed, reader=self.read)
        res = check_fidelity(p_strict, rendered=raw, expected_mode="strict")
        self.assertEqual(res, FidelityResult(True, "strict", ()))

        # Tampered rendered bytes fail strict byte cost check.
        bad_res = check_fidelity(p_strict, rendered=raw + b"extra", expected_mode="strict")
        self.assertFalse(bad_res.ok)
        self.assertIn("STRICT_BYTE_COST_MISMATCH", bad_res.violations)

        # Mode mismatch is reported.
        mismatch = check_fidelity(p_strict, rendered=raw, expected_mode="assisted")
        self.assertFalse(mismatch.ok)
        self.assertTrue(any(v.startswith("FIDELITY_MODE_MISMATCH") for v in mismatch.violations))

        # Invalid fidelity mode blocks fail-closed.
        self.blocked(self.plan(fidelity="lossy"), "INVALID_FIDELITY_MODE")

        # Assisted mode passes valid materialized plan too.
        p_assisted = self.plan(fidelity="assisted")
        res_assisted = check_fidelity(p_assisted, rendered=raw, expected_mode="assisted")
        self.assertTrue(res_assisted.ok)

        # Tampered execution/authority flags are caught.
        tampered = replace(p_strict, executed=True, authority_status="AUTHORIZED")
        t_res = check_fidelity(tampered)
        self.assertFalse(t_res.ok)
        self.assertIn("AUTHORITY_STATUS_TAMPERED", t_res.violations)
        self.assertIn("EXECUTION_FLAG_SET", t_res.violations)

    def test_p1_rules_only_recovery_blocks_op_and_fits_budget(self):
        cards = (
            RuleCard("r-first", "Core", ("Short rule.",), priority=1),
            RuleCard("r-second", "Large", ("x" * 400,), priority=2),
        )
        first_cost = len(render_rule_cards((cards[0],)))
        mandatory = self.plan().mandatory_cost
        # Choose a budget smaller than mandatory context, but large enough for r-first only.
        self.assertLess(first_cost, mandatory)
        p = self.plan(
            budget=Budget(2000, requested=first_cost),
            rule_cards=cards,
            fidelity="assisted",
            allow_rules_only_recovery=True,
        )
        # Operation MUST remain BLOCKED and never advance.
        self.blocked(p, "BUDGET_INSUFFICIENT")
        self.assertEqual(p.recovery_mode, "RULES_ONLY")
        self.assertEqual(tuple(c.id for c in p.recovery_rule_cards), ("r-first",))
        self.assertEqual(p.recovery_cost, first_cost)
        self.assertEqual(p.authority_status, "NOT_EVALUATED")
        self.assertFalse(p.executed)

        # Normal materialize MUST reject the blocked recovery plan.
        with self.assertRaisesRegex(PlanError, "PLAN_BLOCKED_OR_STALE"):
            materialize(p, current_registry_revision=REV, allowed_sources=self.allowed, reader=self.read)

        # materialize_recovery returns only the bounded rule cards.
        rec_bytes = materialize_recovery(p)
        self.assertEqual(rec_bytes, render_rule_cards((cards[0],)))
        self.assertTrue(check_fidelity(p, rendered=rec_bytes, expected_mode="assisted").ok)

        # Strict mode rejects substituting recovery payload as rendered context.
        p_strict_rec = self.plan(
            budget=Budget(2000, requested=first_cost),
            rule_cards=cards,
            fidelity="strict",
            allow_rules_only_recovery=True,
        )
        self.blocked(p_strict_rec, "BUDGET_INSUFFICIENT")
        strict_check = check_fidelity(p_strict_rec, rendered=rec_bytes, expected_mode="strict")
        self.assertFalse(strict_check.ok)
        self.assertIn("STRICT_DISALLOWS_RECOVERY_SUBSTITUTION", strict_check.violations)

        # When even rule cards do not fit, recovery_mode is RULES_ONLY_EMPTY.
        p_empty = self.plan(
            budget=Budget(2000, requested=5),
            rule_cards=cards,
            allow_rules_only_recovery=True,
        )
        self.blocked(p_empty, "BUDGET_INSUFFICIENT")
        self.assertEqual(p_empty.recovery_mode, "RULES_ONLY_EMPTY")
        self.assertEqual(p_empty.recovery_rule_cards, ())
        with self.assertRaisesRegex(PlanError, "RECOVERY_NOT_AVAILABLE"):
            materialize_recovery(p_empty)

    def test_rule_cards_are_materialized_first_and_charged(self):
        cards = (
            RuleCard("scope", "Scope", ("Stay within the garden plan.",), priority=0),
            RuleCard("other", "Other", ("Never shown here.",), applies_to_intents=("other",)),
        )
        bare = self.plan()
        plan = self.plan(rule_cards=cards)
        rules = render_rule_cards((cards[0],))
        self.assertEqual(plan.mandatory_cost, bare.mandatory_cost + len(rules))
        self.assertEqual(plan.selected_cost, bare.selected_cost + len(rules))
        raw = materialize(plan, current_registry_revision=REV, allowed_sources=self.allowed, reader=self.read)
        modules = materialize(bare, current_registry_revision=REV, allowed_sources=self.allowed, reader=self.read)
        self.assertEqual(raw, rules + modules)
        self.assertEqual(len(raw), plan.selected_cost)
        self.assertTrue(check_fidelity(plan, rendered=raw, expected_mode="strict").ok)
        self.assertIn("STRICT_MISSING_RULE_CARDS", check_fidelity(plan, rendered=modules).violations)

        # Rules never disappear to make modules fit: the plan blocks, and optional context gives way first.
        self.blocked(self.plan(rule_cards=cards, budget=Budget(0, bare.mandatory_cost)), "BUDGET_INSUFFICIENT")
        room = self.plan(optional=("optional",)).selected_cost
        self.assertEqual(self.plan(optional=("optional",), budget=Budget(0, room)).deferred, ())
        tight = self.plan(rule_cards=cards, optional=("optional",), budget=Budget(0, room))
        self.assertEqual(tight.deferred, (("optional", "OPTIONAL_BUDGET"),))

        counter = lambda data: len(data.split())
        budget = Budget(1, hard_limit=500, unit="tokens", measurement_id="synthetic-words")
        counted = self.plan(rule_cards=cards, budget=budget, counter=counter)
        self.assertEqual(counted.selected_cost, counter(raw))

    def test_materialize_rechecks_rule_card_scope(self):
        source = self.mods[4].source
        plan = self.plan(rule_cards=(RuleCard("bound", "Bound", ("Keep.",), source=source),))
        with self.assertRaisesRegex(PlanError, "SOURCE_SCOPE_DENIED"):
            materialize(plan, current_registry_revision=REV, allowed_sources=self.allowed - {source}, reader=self.read)

    def test_recovery_never_prefers_a_lower_priority_and_records_omissions(self):
        big, small = "x" * 400, "Short."

        def recover(*cards, room=150):
            plan = self.plan(budget=Budget(0, room), rule_cards=cards, allow_rules_only_recovery=True)
            self.blocked(plan, "BUDGET_INSUFFICIENT")
            self.assertLessEqual(plan.recovery_cost, room)
            return plan

        plan = recover(RuleCard("core", "Core", (big,)), RuleCard("minor", "Minor", (small,), priority=5))
        self.assertEqual(plan.recovery_mode, "RULES_ONLY_EMPTY")
        self.assertEqual(plan.recovery_omitted, (("core", "RECOVERY_BUDGET"), ("minor", "HIGHER_PRIORITY_OMITTED")))

        # Cards of equal priority do not outrank each other.
        plan = recover(RuleCard("a", "A", (big,)), RuleCard("b", "B", (small,)), RuleCard("c", "C", (small,), priority=1))
        self.assertEqual([card.id for card in plan.recovery_rule_cards], ["b"])
        self.assertEqual(plan.recovery_omitted, (("a", "RECOVERY_BUDGET"), ("c", "HIGHER_PRIORITY_OMITTED")))
        self.assertEqual(materialize_recovery(plan), render_rule_cards(plan.recovery_rule_cards))

        plan = recover(RuleCard("a", "A", (small,)), RuleCard("b", "B", (small,), priority=1), room=70)
        self.assertEqual((len(plan.recovery_rule_cards), plan.recovery_omitted), (2, ()))


if __name__ == "__main__":
    unittest.main()
