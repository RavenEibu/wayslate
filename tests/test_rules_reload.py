import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build_zipapp  # noqa: E402
from tools.wayslate import floor, reload  # noqa: E402

PROJECT = "# Project rules\n\n" + "".join(f"- Project rule number {n}: keep changes small and explain why.\n" for n in range(1, 9))
USER = "# User rules\n\n" + "".join(f"- Personal rule number {n}: answer in plain words.\n" for n in range(1, 9))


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

    def test_lite_floor_is_smaller(self):
        (self.workspace / "CONTEXT.toml").write_text('profile = "lite"\n', encoding="utf-8")
        lite = self.build("start", 6000)
        (self.workspace / "CONTEXT.toml").write_text('profile = "full"\n', encoding="utf-8")
        self.assertLess(len(lite), len(self.build("start", 6000)) + 1)


class Portable(unittest.TestCase):
    def test_the_archive_reloads_rules_within_the_limit_without_an_installation(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder).resolve()
            pyz = build_zipapp.build_zipapp(base / "wayslate.pyz")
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
