import argparse
import contextlib
import io
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from tests._env import cached_zipapp  # noqa: E402
from tools.wayslate import floor, reload  # noqa: E402

PROJECT = "# Project rules\n\n" + "".join(f"- Project rule number {n}: keep changes small and explain why.\n" for n in range(1, 9))
USER = "# User rules\n\n" + "".join(f"- Personal rule number {n}: answer in plain words.\n" for n in range(1, 9))


class Changed(unittest.TestCase):
    """What a session start says when the rules are not the ones of the last session."""

    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.home, self.work, self.other = self.base / "home", self.base / "work", self.base / "other"
        self.enterContext(mock.patch.dict(os.environ, {"WAYSLATE_HOME": str(self.home), "HOME": str(self.base),
                                                       "USERPROFILE": str(self.base)}))
        for folder in (self.work, self.other):
            self.write({folder / "AI_BOOTSTRAP.md": "# Bootstrap\n", folder / "RULES.md": "# Rules\n\n- Be brief.\n",
                        folder / "CONTEXT.toml": 'profile = "full"\n'})
        self.write({self.home / "rules/core.md": "# Core\n", self.home / "rules/user.md": "# Mine\n\n- Use metres.\n"})

    def write(self, files):
        for path, text in files.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(text.encode("utf-8"))

    def start(self, folder=None, event="start", limit=6000):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = reload.run(argparse.Namespace(event=event, limit=limit, workspace=folder or self.work, format="text"))
        self.assertEqual(code, 0)
        return out.getvalue()

    def told(self, *args, **options):
        line = re.search(r"^Changed since the last session: (.*)\. Tell the person which, in one line\.$",
                         self.start(*args, **options), re.M)
        return line and line[1]

    def test_the_first_session_and_an_unchanged_one_cost_nothing(self):
        first = self.start()
        self.assertNotIn("Changed since", first)
        self.assertEqual(self.start(), first)
        for path in (self.work / "RULES.md", self.work / "CONTEXT.toml", self.home / "rules/user.md"):
            path.write_bytes(b"\xef\xbb\xbf" + path.read_bytes().replace(b"\n", b"\r\n") + b"\r\n")  # what a checkout can do
        self.assertIsNone(self.told())

    def test_a_change_is_told_once_and_names_the_file(self):
        self.start()
        self.write({self.work / "RULES.md": "# Rules\n\n- Be long.\n", self.work / "CONTEXT.toml": 'profile = "lite"\n'})
        self.assertIsNone(self.told(event="compact"))  # it belongs to the next session
        self.assertEqual(self.told(), "`RULES.md`, `CONTEXT.toml`")
        self.assertIsNone(self.told())
        (self.work / "RULES.md").unlink()
        self.assertEqual(self.told(), "`RULES.md` (gone)")

    def test_your_own_rules_are_told_once_in_whichever_project_comes_next(self):
        self.start()
        self.start(self.other)
        self.write({self.home / "rules/user.md": "# Mine\n\n- Use feet.\n", self.work / "AI_BOOTSTRAP.md": "# Other\n"})
        self.assertEqual(self.told(self.other), "`rules/user.md` in your Wayslate home")
        self.assertEqual(self.told(), "`AI_BOOTSTRAP.md`")

    def test_it_never_costs_a_session_its_rules(self):
        self.start()
        records = self.home / ".wayslate-state/rules-seen"
        for path in records.iterdir():
            path.write_text("half a rec", encoding="utf-8")
        self.write({self.work / "RULES.md": "# Rules\n\n- Be long.\n"})
        self.assertIn("Be long.", self.start())  # a damaged record counts as a first session
        shutil.rmtree(records)
        records.write_text("a file in the place of the folder", encoding="utf-8")
        self.assertIn("Be long.", self.start())
        shutil.rmtree(self.home)
        self.assertIn("Be long.", self.start())
        self.assertFalse(self.home.exists())

    def test_the_notice_gives_way_to_the_floor(self):
        self.start()
        self.write({self.work / "RULES.md": "# Rules\n\n- Be long.\n"})
        needed = len(reload.build("start", 6000, self.work, self.home).split("\n## Project rules")[0].encode())
        text = self.start(limit=needed + 20)
        self.assertIn("## Core rules", text)
        self.assertNotIn("Changed since", text)


class Reload(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        self.workspace = self.base / "ws"
        self.workspace.mkdir()
        (self.workspace / "CONTEXT.toml").write_text('profile = "full"\n', encoding="utf-8")
        (self.workspace / "RULES.md").write_text(PROJECT, encoding="utf-8")
        (self.base / "home" / "rules").mkdir(parents=True)
        (self.base / "home" / "rules" / "user.md").write_text(USER, encoding="utf-8")
        self.root = self.base / "home"

    def build(self, event, limit):
        return reload.build(event, limit, self.workspace, self.root)

    def test_compaction_returns_floor_then_project_then_user_rules_within_the_limit(self):
        text = self.build("compact", 1900)
        self.assertLessEqual(len(text.encode()), 1900)
        self.assertIn("after compaction", text)
        self.assertIn("## Core rules", text)
        self.assertLess(text.index("## Core rules"), text.index("Project rules"))
        self.assertIn("Project rule number 8", text)
        self.assertLess(text.index("Project rules"), text.index("Your rules"))
        self.assertIn("Your rules (newest", text)  # the user's rules are cut first, newest kept
        self.assertIn("Personal rule number 8", text)
        self.assertNotIn("Personal rule number 1:", text)

    def test_more_room_means_more_rules_and_the_start_event_is_labeled(self):
        small, large = self.build("start", 1900), self.build("start", 6000)
        self.assertIn("session start", large)
        self.assertGreater(len(large), len(small))
        self.assertIn("Personal rule number 1", large)
        self.assertIn("Your rules", large)

    def test_the_floor_is_never_cut(self):
        needed = len(floor.render(self.workspace, root=self.root).encode())
        with self.assertRaises(ValueError):
            self.build("start", needed - 10)
        self.assertIn("## Core rules", self.build("start", needed + 120))

    def test_secrets_are_not_reloaded(self):
        (self.root / "rules" / "user.md").write_text("- token ghp_" + "a" * 36 + "\n", encoding="utf-8")
        self.assertNotIn("ghp_", self.build("start", 6000))

    def start_files(self, state="Goal: water the beds.\n"):
        (self.workspace / "AI_BOOTSTRAP.md").write_text("# Bootstrap\n", encoding="utf-8")
        (self.workspace / "CONTEXT.md").write_text(state, encoding="utf-8")

    def test_the_bootstrap_is_named_first_and_a_short_state_comes_along(self):
        self.start_files()
        start, compact = self.build("start", 6000), self.build("compact", 6000)
        self.assertTrue(start.startswith(f"FIRST read `AI_BOOTSTRAP.md` in {self.workspace}, unless you already see the text."))
        self.assertTrue(compact.startswith(f"Read `AI_BOOTSTRAP.md` in {self.workspace} again, unless you still see the text."))
        for text in (start, compact):
            self.assertTrue(text.endswith("\n## Where we left off (`CONTEXT.md`)\nGoal: water the beds.\n"), text[-200:])

    def test_a_state_that_does_not_come_along_is_named(self):
        named = "FIRST read `AI_BOOTSTRAP.md` and `CONTEXT.md` in "
        cases = {"long": ("x" * 2100, 6000), "secret": ("token ghp_" + "a" * 36, 6000), "no room left by the rules": ("y" * 900, 2400)}
        for name, (state, limit) in cases.items():
            with self.subTest(name):
                self.start_files(state)
                text = self.build("start", limit)
                self.assertTrue(text.startswith(named), text[:120])
                self.assertNotIn("Where we left off", text)
                self.assertNotIn(state, text)
                self.assertLessEqual(len(text.encode()), limit)
        (self.workspace / "CONTEXT.md").write_bytes(b"\xff\xfe not UTF-8")
        self.assertTrue(self.build("start", 6000).startswith(named))

    def test_the_rules_arrive_when_the_state_has_two_spellings(self):
        self.start_files()
        (self.workspace / "context.md").write_text("another\n", encoding="utf-8")
        if len(list(self.workspace.glob("[Cc][Oo][Nn]*.md"))) < 2:
            self.skipTest("this filesystem folds letter case")
        text = self.build("start", 6000)
        self.assertTrue(text.startswith("FIRST read `AI_BOOTSTRAP.md` in "))
        self.assertIn("Project rule number 8", text)

    def test_lite_floor_is_smaller(self):
        (self.workspace / "CONTEXT.toml").write_text('profile = "lite"\n', encoding="utf-8")
        lite = self.build("start", 6000)
        (self.workspace / "CONTEXT.toml").write_text('profile = "full"\n', encoding="utf-8")
        self.assertLess(len(lite), len(self.build("start", 6000)) + 1)


class Portable(unittest.TestCase):
    def test_the_archive_reloads_rules_within_the_limit_without_an_installation(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder).resolve()
            pyz = cached_zipapp(base / "wayslate.pyz")
            (base / "ws").mkdir()
            (base / "ws" / "CONTEXT.toml").write_text("", encoding="utf-8")
            (base / "ws" / "RULES.md").write_text(PROJECT, encoding="utf-8")
            (base / "home" / "rules").mkdir(parents=True)
            (base / "home" / "rules" / "user.md").write_text(USER, encoding="utf-8")
            env = {"PATH": "/nonexistent", "HOME": str(base), "WAYSLATE_HOME": str(base / "home"),
                   "XDG_CACHE_HOME": str(base / "cache")}
            run = subprocess.run([sys.executable, "-I", str(pyz), "rules", "reload", "--event", "compact",
                                  "--limit", "1900", "--workspace", str(base / "ws")],
                                 cwd=base, env=env, capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertLessEqual(len(run.stdout.encode()), 1900 + 1)
            self.assertIn("## Core rules", run.stdout)


if __name__ == "__main__":
    unittest.main()
