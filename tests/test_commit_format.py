import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from tests._env import cached_zipapp  # noqa: E402
from tools.wayslate import commit_format  # noqa: E402
from tools.wayslate.write_gate import check_message  # noqa: E402

POLICY = '''
[commit_format]
commit = "{type}[({scope})]: {summary}"
branch = "{type}/{ticket}-{summary}"
max_subject = 60

[commit_format.fields.type]
one_of = ["feat", "fix", "docs"]

[commit_format.fields.scope]
kind = "word"

[commit_format.fields.ticket]
kind = "ticket"

[commit_format.fields.summary]
kind = "text"
min = 3
case = "lower"
no_period = true
'''


def policy(text=POLICY):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "CONTEXT.toml"
        path.write_text(text, encoding="utf-8")
        return commit_format.load(path)


class Format(unittest.TestCase):
    def setUp(self):
        self.policy = policy()

    def rejected(self, subject, branch=None):
        with self.assertRaises(ValueError) as caught:
            check_message(subject + "\n", self.policy, branch)
        return str(caught.exception)

    def test_valid_subjects_pass(self):
        for subject in ("feat: add retry for failed uploads", "fix(parser): handle empty input",
                        "docs: explain the setup steps"):
            check_message(subject + "\n\nBody text.\n", self.policy)

    def test_invalid_subjects_get_the_corrected_one(self):
        message = self.rejected("Add retry for failed uploads.", "feat/PROJ-12-add-retry")
        self.assertIn("Suggested subject: feat: add retry for failed uploads", message)
        message = self.rejected("feat: Add retry.", "feat/PROJ-12-add-retry")
        self.assertIn("Suggested subject: feat: add retry", message)

    def test_each_rule_is_reported_without_a_suggestion_when_it_cannot_be_built(self):
        self.assertIn("at most 60", self.rejected("feat: " + "word " * 14))
        self.assertIn("subject must follow", self.rejected("chore: tidy up"))
        self.assertNotIn("Suggested", self.rejected("chore: tidy up"))
        self.assertIn("at least 3", self.rejected("feat: ab"))

    def test_footers_are_still_checked_first(self):
        with self.assertRaises(ValueError) as caught:
            check_message("feat: add thing\n\nGenerated with a tool\n", self.policy)
        self.assertIn("Attribution", str(caught.exception))

    def test_branch_names(self):
        commit_format.check_branch(self.policy, "feat/PROJ-12-add-retry")
        with self.assertRaises(ValueError) as caught:
            commit_format.check_branch(self.policy, "Add Retry")
        self.assertIn("branch must follow", str(caught.exception))

    def test_simple_branch_template_suggests_a_name(self):
        simple = policy(POLICY.replace('branch = "{type}/{ticket}-{summary}"', 'branch = "{type}/{summary}"'))
        with self.assertRaises(ValueError) as caught:
            commit_format.check_branch(simple, "Add Retry")
        self.assertIn("Suggested branch: feat/add-retry", str(caught.exception))

    def test_no_policy_means_no_check(self):
        check_message("anything goes\n", None)
        self.assertIsNone(commit_format.check_subject(None, "x"))

    def test_unsafe_templates_are_rejected(self):
        for bad in ('commit = "{type}: {summary} {summary2}"', 'commit = "{unknown}: x"', 'commit = "{type"',
                    'commit = "[{type}"', 'commit = "{type}]"'):
            with self.assertRaises(ValueError, msg=bad):
                policy(POLICY.replace('commit = "{type}[({scope})]: {summary}"', bad))
        two_texts = POLICY + '\n[commit_format.fields.other]\nkind = "text"\n'
        with self.assertRaises(ValueError):
            policy(two_texts.replace('{summary}"\nbranch', '{summary} {other}"\nbranch'))

    def test_projects_cannot_supply_a_pattern(self):
        for extra in ('pattern = "(a+)+$"', 'regex = ".*"'):
            check = POLICY.replace('kind = "text"', f'kind = "text"\n{extra}')
            self.assertEqual(policy(check).commit[2].pattern, policy().commit[2].pattern)


class Guard(unittest.TestCase):
    def setUp(self):
        from tools.wayslate.agent_guard import decide
        self.decide = decide
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "state").mkdir()
        self.policy = policy()

    def call(self, command):
        event = {"tool_name": "Bash", "tool_input": {"command": command}}
        return self.decide(event, self.root, self.root / "state", (), self.policy)

    def test_branch_creation_and_commit_messages_follow_the_format(self):
        for bad in ("git checkout -b Add-Retry", "git switch -c add_retry", "git -C . switch --create Oops",
                    "git branch Add-Retry", 'git commit -m "Add retry."', "git commit -am 'Fixed it'",
                    'git commit --message="nope"', 'cd . && git commit -m "bad subject"'):
            self.assertIn("rejected", self.call(bad) or "", bad)
        for good in ("git checkout -b feat/PROJ-3-add-retry", "git switch -c fix/PROJ-9-handle-empty",
                     'git commit -m "feat: add retry"', 'git commit -m "fix(parser): handle empty input"',
                     "git checkout main", "git switch main", "git branch -d old", "git status",
                     "git commit --amend --no-edit", "git checkout -- file.txt", "ls -la"):
            self.assertIsNone(self.call(good), good)

    def test_without_a_policy_nothing_changes(self):
        event = {"tool_name": "Bash", "tool_input": {"command": 'git commit -m "anything"'}}
        self.assertIsNone(self.decide(event, self.root, self.root / "state"))


class Portable(unittest.TestCase):
    def test_the_archive_checks_a_message_without_an_installation(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder).resolve()
            pyz = cached_zipapp(base / "wayslate.pyz")
            repo = base / "repo"
            repo.mkdir()
            subprocess.run(["git", "init", "-q", "-b", "feat/PROJ-1-add-retry", str(repo)], check=True)
            (repo / "CONTEXT.toml").write_text(POLICY, encoding="utf-8")
            env = {"PATH": os.environ["PATH"], "HOME": str(base), "USERPROFILE": str(base),
                   "XDG_CACHE_HOME": str(base / "cache"), "SYSTEMROOT": os.environ.get("SYSTEMROOT", "")}
            for text, code in (("feat: add retry\n", 0), ("Add retry.\n", 1)):
                message = base / "msg"
                message.write_text(text, encoding="utf-8")
                result = subprocess.run([sys.executable, "-I", str(pyz), "gate", "message", str(message)],
                                        cwd=repo, env=env, capture_output=True, text=True)
                self.assertEqual(result.returncode, code, result.stderr)
                if code:
                    self.assertIn("Suggested subject: feat: add retry", result.stderr)


if __name__ == "__main__":
    unittest.main()
