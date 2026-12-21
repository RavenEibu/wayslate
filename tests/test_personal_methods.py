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
