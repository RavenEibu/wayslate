"""A file whose name is not UTF-8 stays out of the index and is named. It must not stop the refresh for every other file."""
import json
import os
from pathlib import Path
import sys
import unittest

from tests.test_021_release_retrieval import Fixture

from modules.knowledge import store


class ReadableName(unittest.TestCase):
    def test_only_what_cannot_be_encoded_is_escaped(self):
        for name in ("a.md", "caf\u00e9/\u8a08\u753b.md", "cafe\u0301.md", "\U0001f3b8.md", "back\\slash.md"):
            self.assertEqual(store._readable_name(name), name)
        self.assertEqual(store._readable_name("\u00f1/caf\udce9.md"), "\u00f1/caf\\xe9.md")  # a POSIX byte
        self.assertEqual(store._readable_name("a\ud83c.md"), "a\\ud83c.md")  # half a character, which Windows allows


@unittest.skipUnless(sys.platform == "linux", "macOS and Windows cannot store a name that is not UTF-8")
class UndecodableNames(Fixture):
    def setUp(self):
        super().setUp()
        self.write({"garden/a.md": "Old needle.\n", "home/rules/user.md": "# Mine\n"})
        self.roots("garden")
        self.assertEqual(self.paths(self.ask("needle")), {"a.md": "CURRENT"})
        self.odd = Path(os.fsdecode(os.fsencode(self.base / "garden") + b"/caf\xe9.md"))
        self.odd.write_text("Hidden needle.\n", encoding="utf-8")
        self.write({"garden/b.md": "New needle.\n"})

    def test_the_other_files_are_refreshed_and_the_name_is_given(self):
        for _ in range(2):  # again when nothing else changed
            result = self.cli("ask", "needle", "--json")
            self.assertEqual(self.paths(json.loads(result.stdout)), {"a.md": "CURRENT", "b.md": "CURRENT"})
            self.assertEqual([line for line in result.stderr.splitlines() if line.startswith("warning")],
                             ["warning: not indexed, because the name is not valid UTF-8: garden:caf\\xe9.md. "
                              "Rename them to include them"])

    def test_every_index_action_goes_on(self):
        for action in ("update", "build", "rebuild"):
            result = self.cli("index", action)
            self.assertEqual(json.loads(result.stdout)["unnamed_files"], ["garden:caf\\xe9.md"])
            self.assertIn("garden:caf\\xe9.md", result.stderr)
        self.assertNotIn("needs an update", self.cli("learn", "one", input="Water the roses.\n").stderr)

    def test_a_folder_name_counts_too_and_long_lists_are_cut(self):
        folder = Path(os.fsdecode(os.fsencode(self.base / "garden") + b"/\xff"))
        folder.mkdir()
        for number in range(4):
            (folder / f"{number}.md").write_text("needle\n", encoding="utf-8")
        shown = self.cli("index", "update").stderr
        self.assertIn("garden:\\xff/0.md, garden:\\xff/1.md, garden:\\xff/2.md and 2 more", shown)

    def test_a_shared_answer_does_not_name_it(self):
        self.roots("garden", visibility="private")
        self.write({"open/c.md": "Shared needle.\n"})
        with (self.home / "config/knowledge.toml").open("a", encoding="utf-8") as config:
            config.write('[roots.open]\npath = "../open"\nvisibility = "shared"\nowner = "x"\n')
        self.cli("index", "update")
        for args in (("--shared",), ("--shared", "--read-only")):
            self.write({"open/d.md": f"Another needle {args}.\n"})
            result = self.cli("ask", "needle", *args)
            self.assertNotIn("\\xe9", result.stdout + result.stderr)
            self.assertNotIn("UTF-8", result.stderr)

    def test_a_renamed_file_is_indexed(self):
        self.ask("needle")
        self.odd.rename(self.base / "garden/caf\u00e9.md")
        result = self.cli("ask", "needle", "--json")
        self.assertEqual(self.paths(json.loads(result.stdout)),
                         dict.fromkeys(("a.md", "b.md", "caf\u00e9.md"), "CURRENT"))
        self.assertNotIn("UTF-8", result.stderr)


if __name__ == "__main__":
    unittest.main()
