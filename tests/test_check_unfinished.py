"""`check` must not pass a workspace with an unfinished merge or an emptied CONTEXT.toml."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tests._env import isolated_env

ROOT = Path(__file__).resolve().parents[1]
BIN = ROOT / "tools/bin/wayslate"
sys.path.insert(0, str(ROOT / "tools"))
import context_lint  # noqa: E402

CONFLICT = "<<<<<<< HEAD\nWater on Monday.\n=======\nWater on Friday.\n>>>>>>> garden\n"


class ConflictLine(unittest.TestCase):
    def test_a_conflict_is_found_at_its_first_marker(self):
        for text, line in ((CONFLICT, 1), ("# State\n\n" + CONFLICT, 3), (("a\n" + CONFLICT).replace("\n", "\r\n"), 2),
                           (CONFLICT.replace("=======", "||||||| base\nWater daily.\n======="), 1),
                           ("<<<<<<<\na\n=======\nb\n>>>>>>>\n", 1),
                           (CONFLICT.partition("\n")[2], 2),  # somebody removed only the first marker
                           ("```\ncode\n```\n" + CONFLICT, 4)):
            self.assertEqual(context_lint.conflict_line(text), line, text)

    def test_examples_quotes_and_headings_are_not_conflicts(self):
        for text in ("", "Title\n=======\n\nText.\n", ">>>>>>> a very nested quote\n", "```\n" + CONFLICT + "```\n",
                     "~~~~\n" + CONFLICT + "~~~~\n", "<!--\n" + CONFLICT + "-->\n", "a <<<<<<< b\n", "<<<<<<<< eight\n",
                     "    <<<<<<< HEAD\n", "`<<<<<<< HEAD` opens a conflict\n"):
            self.assertIsNone(context_lint.conflict_line(text), text)


class Commands(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.env = isolated_env(self.base)
        self.folder = self.base / "notes"

    def cli(self, *args, code=0):
        result = subprocess.run([sys.executable, str(BIN), *map(str, args)], input="", cwd=self.base, env=self.env,
                                text=True, encoding="utf-8", capture_output=True)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result.stdout

    def start(self, *args):
        self.cli("start", self.folder, "--name", "Garden", "--owner", "Sam", "--yes", "--no-sync", *args)

    def test_an_unfinished_merge_fails_in_both_profiles(self):
        for profile in ("lite", "full"):
            with self.subTest(profile):
                self.folder = self.base / profile
                self.start("--profile", profile)
                self.assertIn("WAYSLATE_CHECK=PASS", self.cli("check", self.folder))
                rules = self.folder / "RULES.md"
                clean = rules.read_text(encoding="utf-8")
                rules.write_text(clean + CONFLICT, encoding="utf-8")
                shown = self.cli("check", self.folder, code=1)
                line = clean.count("\n") + 1
                self.assertRegex(shown, rf"ERROR MERGE_CONFLICT_MARKER \S*RULES\.md: unfinished Git merge at line {line};")
                findings = json.loads(self.cli("doctor", self.folder, "--json", code=1))["findings"]
                self.assertIn(("MERGE_CONFLICT_MARKER", "ERROR", "RULES.md"),
                              {(f["id"], f["severity"], f["path"]) for f in findings})
                rules.write_text(clean, encoding="utf-8")
                self.assertIn("WAYSLATE_CHECK=PASS", self.cli("check", self.folder))

    def test_an_emptied_registry_fails_until_start_writes_it_again(self):
        for profile in ("lite", "full"):
            for content in (b"", b"\n  \n", b"\xef\xbb\xbf\r\n"):
                with self.subTest(profile=profile, content=content):
                    self.folder = self.base / f"{profile}-{len(content)}"
                    self.start("--profile", profile)
                    registry = self.folder / "CONTEXT.toml"
                    registry.write_bytes(content)
                    shown = self.cli("check", self.folder, code=1)
                    self.assertIn("WAYSLATE_CHECK=FAIL", shown)
                    self.assertIn("CONTEXT.toml is empty", shown)
                    self.start("--profile", profile)
                    self.assertTrue(registry.read_bytes().strip())
                    self.assertIn("WAYSLATE_CHECK=PASS", self.cli("check", self.folder))

    def test_a_folder_may_do_without_projects(self):
        """A portable folder needs no CONTEXT.toml, and one with only settings or comments was never a registry."""
        self.folder.mkdir()
        for name, text in (("AI_BOOTSTRAP.md", "MODE = READ_ONLY\nEVIDENCE != AUTHORIZATION\nCONTEXT.toml\n"), ("RULES.md", "# Rules\n")):
            (self.folder / name).write_text(text, encoding="utf-8")
        self.assertIn("WAYSLATE_CHECK=PASS", self.cli("check", self.folder))
        for text in ("[pr_check]\nprotect = [\"RULES.md\"]\n", "# [pr_check]\n"):
            (self.folder / "CONTEXT.toml").write_text(text, encoding="utf-8")
            self.assertIn("WAYSLATE_CHECK=PASS", self.cli("check", self.folder))


if __name__ == "__main__":
    unittest.main()
