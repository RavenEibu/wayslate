"""A change by a person or an agent is reviewed by somebody else, and the record says who looked."""
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

from tests._env import TemporaryWorkspace, isolated_env

ROOT = Path(__file__).resolve().parents[1]
BIN = ROOT / "tools/bin/wayslate"
SKILL = ROOT / "modules/skills-learning/skills/review-change/SKILL.md"
sys.path.insert(0, str(ROOT / "tools"))

from wayslate import floor  # noqa: E402

QUOTA = """schema = "wayslate-quota/v1"

[instances."alpha:one"]
provider = "alpha"

[instances."alpha:two"]
provider = "alpha"
%s
[task_routing.review]
candidates = [{ provider = "alpha", model = "a1" }, { provider = "beta", model = "b1" }]
"""
BETA = '\n[instances."beta:one"]\nprovider = "beta"\n'


class Procedure(unittest.TestCase):
    def setUp(self):
        self.text = SKILL.read_text(encoding="utf-8")

    def section(self, title):
        return re.search(rf"^## {re.escape(title)}\n(.*?)(?=^## |\Z)", self.text, re.M | re.S)[1]

    def test_the_author_never_validates_whoever_it_is(self):
        who = self.section("Who reviews, and when")
        for rule in ("`AUTHOR != REVIEWER`. A person or an agent can be on either side.",
                     "A session that checks its own change did a self-check, not a validation.",
                     "**A person wrote it:** review it without being asked. Comment, and leave their files alone.",
                     "**An agent wrote it:** use another provider",
                     "They can decline in their own words, and then another agent reviews.",
                     "Use a reviewer that neither wrote nor reviewed the change."):
            self.assertIn(rule, who)
        self.assertIn("that agent validated the change, not the person.", self.section("Record"))

    def test_a_missing_validation_warns_unless_the_project_asks_for_more(self):
        self.assertIn("That warns and does not block a commit or a merge, unless the project's `RULES`,",
                      self.section("Who reviews, and when"))

    def test_every_finding_has_one_kind_and_none_is_a_result(self):
        rule = self.section("Evidence rule")
        self.assertEqual(re.findall(r"^  - `([A-Z]+)`:", rule, re.M), ["BUG", "SUSPECTED", "SUGGESTION"])
        self.assertIn("No findings is a valid result", rule)
        self.assertIn("A review never authorizes a merge.", rule)

    def test_the_record_names_the_commit_the_author_and_the_reviewer(self):
        line = re.search(r"^`(Validated: .+)`$", self.section("Record"), re.M)[1]
        self.assertEqual([part.split(":")[0].split(" ")[0] for part in line.split(" | ")],
                         ["Validated", "author", "reviewer", "bugs"])

    def test_the_trigger_covers_work_by_a_person(self):
        condition, = (when for when, skills in floor.TRIGGERS if "review-change" in skills)
        self.assertEqual(condition, "a person or agent finishes a piece of work, or before commit")
        line = f"- {condition}: `review-change`"
        for surface in ("START_WITH_AI.md", "core/AI_BOOTSTRAP.template.md"):
            self.assertIn(line, (ROOT / surface).read_text(encoding="utf-8").splitlines(), surface)
        self.assertNotIn("review-change", floor.render(disabled=(), profile="lite"))


class Reviewer(unittest.TestCase):
    """What `quota pick` answers in the cases that the skills describe."""

    def setUp(self):
        self.base = Path(self.enterContext(TemporaryWorkspace())).resolve()
        self.env = isolated_env(self.base)
        self.providers = (ROOT / "modules/skills-learning/skills/providers/SKILL.md").read_text(encoding="utf-8")

    def quota(self, *args):
        return subprocess.run([sys.executable, str(BIN), "quota", *args], cwd=self.base, env=self.env, text=True,
                              encoding="utf-8", capture_output=True)

    def pick(self, beta, *exclude):
        config = self.base / "quota.toml"
        config.write_text(QUOTA % (BETA if beta else ""), encoding="utf-8")
        return self.quota("pick", "--config", str(config), "--type", "review", "--risk", "low", "--no-probe", "--json", *exclude)

    def instance(self, result):
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return json.loads(result.stdout)["picks"][0]["instance"]

    def test_the_provider_of_the_author_is_left_out(self):
        self.assertEqual(self.instance(self.pick(True, "--exclude-provider", "alpha")), "beta:one")

    def test_another_account_is_not_another_provider(self):
        self.assertEqual(self.instance(self.pick(False, "--exclude-instance", "alpha:one")), "alpha:two")

    def test_with_one_provider_there_is_no_candidate(self):
        result = self.pick(False, "--exclude-provider", "alpha")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("no candidate matches", result.stdout + result.stderr)
        self.assertIn("If `pick` finds no candidate, or nobody free now (`wait_for_reset`), do not wait: use a fresh session",
                      self.providers)

    def test_when_the_other_provider_is_used_up_nobody_is_picked(self):
        self.pick(True)  # writes the config
        cooled = self.quota("cooldown", "--config", str(self.base / "quota.toml"), "--instance", "beta:one", "--reset-at", "+3h")
        self.assertEqual(cooled.returncode, 0, cooled.stdout + cooled.stderr)
        answer = json.loads(self.pick(True, "--exclude-provider", "alpha").stdout)
        self.assertEqual((answer["picks"], answer["action"]), ([], "wait_for_reset"))


if __name__ == "__main__":
    unittest.main()
