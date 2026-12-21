import unittest
from tools.wayslate.rules import resolve


class Methods(unittest.TestCase):
    def test_project_precedence(self):
        policy = {"personal_methods": {"summary_position": ["first"]}}
        rule = dict(key="summary_position", value="first", **{"class": "methodology"})
        for invalid in (dict(rule, value="last"), dict(rule, key="allow_write"),
                        dict(rule, command="run"), {**rule, "class": "permission"}):
            result = resolve(policy, {"rules": [invalid]})
            self.assertFalse(result["effective"])
            self.assertTrue(result["rejected"])
        self.assertFalse(resolve({}, {"rules": [rule]})["effective"])
        self.assertFalse(resolve(policy, {"rules": [rule, rule]})["effective"])
        self.assertEqual(resolve(policy, {"rules": [rule]})["effective"], {"summary_position": "first"})

    def test_seats_and_policy_revisions_do_not_share_choices(self):
        policy = {"personal_methods": {"report_style": ["bullets", "paragraphs"]}}
        def seat(style):
            return {"rules": [{"class": "methodology", "key": "report_style", "value": style}]}

        first = resolve(policy, seat("bullets"))
        second = resolve(policy, seat("paragraphs"))
        self.assertEqual(first["effective"], {"report_style": "bullets"})
        self.assertEqual(second["effective"], {"report_style": "paragraphs"})
        policy["personal_methods"]["report_style"].remove("bullets")
        self.assertFalse(resolve(policy, seat("bullets"))["effective"])
        self.assertEqual(resolve(policy, seat("paragraphs")), second)

    def test_diagnostics_never_echo_unrecognized_content(self):
        result = resolve({}, {"rules": [{"class": "methodology", "key": "private-note",
                                         "value": "synthetic-confidential-text"}]})
        self.assertTrue(result["rejected"])
        self.assertNotIn("private-note", str(result))
        self.assertNotIn("synthetic-confidential-text", str(result))


def _rule(key, value, kind="methodology"):
    return {"class": kind, "key": key, "value": value}


class Catalog(unittest.TestCase):
    def test_extended_methods_need_project_permission(self):
        policy = {"personal_methods": {
            "report_tone": ["neutral"], "report_length": ["brief"], "detail_level": ["minimal"],
            "step_order": ["plan-first"], "clarify_when": ["ambiguous"], "language": ["es", "pt-BR"]}}
        accepted = [_rule("report_tone", "neutral"), _rule("report_length", "brief"),
                    _rule("detail_level", "minimal"), _rule("step_order", "plan-first"),
                    _rule("clarify_when", "ambiguous"), _rule("language", "pt-BR")]
        result = resolve(policy, {"rules": accepted})
        self.assertEqual(result["rejected"], [])
        self.assertEqual(len(result["effective"]), 6)
        for rule in (_rule("report_tone", "formal"), _rule("language", "fr"), _rule("language", 5)):
            self.assertTrue(resolve(policy, {"rules": [rule]})["rejected"])
        self.assertTrue(resolve({}, {"rules": accepted})["rejected"])

    def test_invalid_catalog_values_in_policy_fail_closed(self):
        for bad in ({"report_tone": ["sarcastic"]}, {"language": ["Spanish"]},
                    {"language": ["e s"]}, {"clarify_when": "always"}):
            with self.assertRaises(ValueError):
                resolve({"personal_methods": bad}, {"rules": []})

    def test_project_declared_methods(self):
        policy = {"personal_methods": {"custom": {"review-depth": ["quick", "full"]}}}
        self.assertEqual(resolve(policy, {"rules": [_rule("review-depth", "quick")]})["effective"],
                         {"review-depth": "quick"})
        for rule in (_rule("review-depth", "exhaustive"), _rule("other", "quick"),
                     _rule("review-depth", "quick", "permission")):
            self.assertTrue(resolve(policy, {"rules": [rule]})["rejected"])
        # Not declared by the project: never accepted.
        self.assertTrue(resolve({}, {"rules": [_rule("review-depth", "quick")]})["rejected"])

    def test_project_declared_methods_cannot_carry_authority(self):
        bad = ({"allow-write": ["on"]}, {"report_tone": ["x"]}, {"Upper": ["a"]},
               {"depth": ["skip-review"]}, {"depth": ["free text here"]}, {"depth": []},
               {"depth": [f"c{i}" for i in range(9)]}, {"depth": "quick"},
               {f"m{i}": ["a"] for i in range(17)}, {"security-mode": ["strict"]})
        for custom in bad:
            with self.assertRaises(ValueError, msg=str(custom)):
                resolve({"personal_methods": {"custom": custom}}, {"rules": []})
        with self.assertRaises(ValueError):
            resolve({"personal_methods": {"custom": ["depth"]}}, {"rules": []})

    def test_custom_diagnostics_never_echo_content(self):
        policy = {"personal_methods": {"custom": {"depth": ["quick"]}}}
        result = resolve(policy, {"rules": [_rule("depth", "synthetic-confidential-text")]})
        self.assertTrue(result["rejected"])
        self.assertNotIn("synthetic-confidential-text", str(result))
