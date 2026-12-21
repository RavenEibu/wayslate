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
