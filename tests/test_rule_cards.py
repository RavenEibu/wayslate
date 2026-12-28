import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from tests._env import cached_zipapp  # noqa: E402
from tools.wayslate import cards  # noqa: E402

FILE = '''
[[card]]
id = "commit-review"
topics = ["commit", "git commit", "push"]
text = "Before committing, run the tests and read the diff once."

[[card]]
id = "delete-safety"
topics = ["delete", "remove files"]
text = "Name the exact paths and confirm before deleting."

[[card]]
id = "release-checks"
topics = ["release", "publish"]
text = "Releases need explicit approval; never publish from an assistant session."
'''


def load(text=FILE):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "cards.toml"
        path.write_text(text, encoding="utf-8")
        return cards.load(path)


class Cards(unittest.TestCase):
    def setUp(self):
        self.cards = load()

    def ids(self, query, **options):
        return [c["id"] for c in cards.select(self.cards, query, **options)]

    def test_request_with_commit_gets_its_rule_and_unrelated_ones_do_not(self):
        self.assertEqual(self.ids("please commit these changes"), ["commit-review"])
        self.assertEqual(self.ids("Can you COMMIT, then push it?"), ["commit-review"])
        self.assertEqual(self.ids("remove files from the build folder and then publish"),
                         ["delete-safety", "release-checks"])

    def test_requests_without_a_topic_get_nothing(self):
        for query in ("explain how the parser works", "", "committee notes for Tuesday", "uncommitted work",
                      "summarize the meeting"):
            self.assertEqual(self.ids(query), [], query)
        self.assertEqual(cards.render([]), "")

    def test_a_long_request_is_read_once_and_not_once_for_every_topic(self):
        router, request = cards._router(), "a pasted log. " * 1000 + "now commit and publish"
        with mock.patch.object(router, "normalize", wraps=router.normalize) as fold:
            self.assertEqual(self.ids(request), ["commit-review", "release-checks"])
        self.assertEqual([call.args[0] for call in fold.call_args_list].count(request), 1)

    def test_accents_and_case_do_not_matter(self):
        accented = load(FILE.replace('"commit"', '"envío"'))
        self.assertEqual([c["id"] for c in cards.select(accented, "hacé el ENVIO ahora")], ["commit-review"])

    def test_budget_limits_the_output(self):
        text = cards.render(cards.select(self.cards, "commit, delete and release", budget=200))
        self.assertLessEqual(len(text.encode()), 200)
        self.assertIn("commit-review", text)
        self.assertNotIn("release-checks", text)

    def test_invalid_files_are_rejected(self):
        for bad in (FILE.replace('id = "commit-review"', 'id = "Bad Id"'),
                    FILE.replace('topics = ["commit", "git commit", "push"]', 'topics = []'),
                    FILE + '\n[[card]]\nid = "x"\ntopics = ["a"]\ntext = "t"\nextra = 1\n',
                    FILE.replace("Before committing, run the tests and read the diff once.", "a" * 401),
                    "[other]\nx = 1\n"):
            with self.assertRaises(ValueError):
                load(bad)

    def test_hook_event_and_files(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            (base / "cards.toml").write_text(FILE, encoding="utf-8")
            command = [sys.executable, str(ROOT / "tools/bin/wayslate"), "rules", "card", "--cards", str(base / "cards.toml")]
            env = {"PATH": os.environ["PATH"], "HOME": str(base), "WAYSLATE_HOME": str(base / "home")}
            hit = subprocess.run(command, input=json.dumps({"prompt": "git commit please"}), text=True,
                                 capture_output=True, env=env)
            miss = subprocess.run(command, input=json.dumps({"prompt": "hello"}), text=True,
                                  capture_output=True, env=env)
            self.assertIn("[commit-review]", hit.stdout)
            self.assertEqual((hit.returncode, miss.returncode, miss.stdout), (0, 0, ""))
            (base / "cards.toml").write_text("not toml [", encoding="utf-8")
            broken = subprocess.run(command, input="{}", text=True, capture_output=True, env=env)
            self.assertEqual((broken.returncode, broken.stdout), (0, ""))
            self.assertIn("no cards shown", broken.stderr)


class Portable(unittest.TestCase):
    def test_the_archive_selects_cards_without_an_installation(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder).resolve()
            pyz = cached_zipapp(base / "wayslate.pyz")
            (base / "cards.toml").write_text(FILE, encoding="utf-8")
            env = {"PATH": "/nonexistent", "HOME": str(base), "XDG_CACHE_HOME": str(base / "cache"),
                   "WAYSLATE_HOME": str(base / "home")}
            result = subprocess.run([sys.executable, "-I", str(pyz), "rules", "card", "--cards",
                                     str(base / "cards.toml"), "--query", "ready to commit"],
                                    cwd=base, env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("[commit-review]", result.stdout)
            self.assertNotIn("release-checks", result.stdout)


if __name__ == "__main__":
    unittest.main()
