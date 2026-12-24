"""CONTEXT.md keeps one frontmatter block and one section per heading, however a model edited it."""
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

FRONT = "---\nproject: demo\nstatus: active\n---\n"
STATE = FRONT + "\n# Current state\n\n## GOAL\nShip it.\n\n## CONSTRAINTS\n- None.\n\n## NEXT\nTest it.\n"
FRONTMATTER, HEADING = "CONTEXT_FRONTMATTER_DUPLICATE", "CONTEXT_HEADING_DUPLICATE"


def codes(text):
    return [code for code, _ in context_lint.state_structure(text)]


class Structure(unittest.TestCase):
    def test_a_clean_file_has_no_findings(self):
        for text in (STATE, "", "\n\n", "---", "---\n", "# Only a title\n", FRONT, STATE.replace("\n", "\r\n"), "## A\n## B"):
            self.assertEqual(codes(text), [], text)

    def test_a_whole_copy_added_at_either_end_is_reported(self):
        for text in (STATE + "\n" + STATE, STATE + STATE):
            self.assertEqual(sorted(codes(text)), [FRONTMATTER, *[HEADING] * 3])

    def test_a_second_frontmatter_block_is_reported_with_both_lines(self):
        for text, line in ((STATE + "\n---\nproject: demo\nstatus: done\n---\n", 17),
                           (STATE + "---\nStatus: done\n---\n", 16),  # right after the text, in another case
                           (FRONT + "\n" + "---\nupdated: today\n---\n# State\n", 6),  # one after the other
                           ("\n" + FRONT + "text\n\n---\nstatus: |\n  two\n  lines\ntags:\n- a\n# note\n---\n", 8)):
            for variant in (text, text.replace("\n", "\r\n")):
                found = context_lint.state_structure(variant)
                self.assertEqual([code for code, _ in found], [FRONTMATTER], text)
                self.assertIn(f"at line {line},", found[0][1])

    def test_horizontal_rules_and_lookalikes_are_not_frontmatter(self):
        for body in ("---\n\nSome text\n\n---\n", "---\nSome text: with a colon\n---\n", "text\n\n---\n\nmore\n\n---\n\nend\n",
                     "---\n\nstatus: a sentence between two rules\n\n---\n", "---\n- status: a list item\n---\n",
                     "---\n## NOTES\nstatus: x\n---\n", "***\nstatus: x\n***\n", "---\nstatus: never closed\n",
                     "```yaml\n" + FRONT + "```\n", "<!--\n" + FRONT + "-->\n",
                     "text\n\n---\nother: key\n---\n"):  # shares nothing with the real block
            self.assertEqual(codes(FRONT + "\n# State\n" + body), [], body)
        self.assertEqual(codes("# State\n\n---\nstatus: a\n---\n\n---\nstatus: b\n---\n"), [])  # the file has none

    def test_a_rule_before_the_second_block_does_not_hide_it(self):
        self.assertEqual(codes(STATE + "\n---\nThat was before.\n---\nstatus: done\n---\n"), [FRONTMATTER])

    def test_repeated_headings_are_reported_however_they_are_written(self):
        for again in ("## NEXT", "## next", "##   Next  ", "## NEXT ##", "  ## NEXT", "## NEXT:", "## **Next**", "##\tNEXT",
                      "## NEXT <!-- new -->"):
            for text in (STATE + again + "\nMore.\n", (STATE + again + "\nMore.\n").replace("\n", "\r\n")):
                found = context_lint.state_structure(text)
                self.assertEqual([code for code, _ in found], [HEADING], again)
                self.assertIn("at line 16 repeats line 14;", found[0][1])
        self.assertEqual(codes(STATE + "## Constraints\n## constraints\n"), [HEADING] * 2)

    def test_code_comments_and_other_levels_may_repeat(self):
        for body in ("```md\n## NEXT\n```\n", "~~~\n## NEXT\n~~~\n", "````\n```\n## NEXT\n```\n## NEXT\n````\n",
                     "- item\n  ```\n  ## NEXT\n  ```\n", "<!--\n## NEXT\n-->\n", "# NEXT\n", "### NEXT\n", "### A\n### A\n",
                     "    ## NEXT\n", "> ## NEXT\n", "- ## NEXT\n", "##NEXT\n", "NEXT\n", "##\n##\n", "`## NEXT`\n",
                     "## `a.py`\n## `b.py`\n", "## NEXT steps\n", "## C\n## C#\n"):
            self.assertEqual(codes(STATE + body), [], body)
        self.assertEqual(codes(STATE + "```\ncode\n```\n## NEXT\n"), [HEADING])  # after the fence it counts again
        self.assertEqual(codes("---\nproject: demo\n## GOAL\n---\n## GOAL\n"), [HEADING])  # not frontmatter: it has a heading
        self.assertEqual(codes("---\ntitle: a\nnote: |\n  ```\n---\n## GOAL\n## GOAL\n"), [HEADING])

    def test_long_and_odd_input_ends_quickly(self):
        text = FRONT + "---\n" * 20_000 + "a: b\n" * 20_000 + "## x\n" * 20_000
        self.assertEqual(len(context_lint.state_structure(text)), 19_999)
        self.assertEqual(codes("## a" + " " * 200_000 + "b\n"), [])
        self.assertLess(len(context_lint.state_structure("## " + "a" * 9_000 + "\n## " + "A" * 9_000)[0][1]), 250)


class Commands(unittest.TestCase):
    """The warning reaches a person through `check` and `doctor`, and a workspace that passed keeps passing."""

    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.env = isolated_env(self.base)
        self.folder = self.base / "notes"

    def cli(self, *args):
        return subprocess.run([sys.executable, str(BIN), *map(str, args)], input="", cwd=self.base, env=self.env,
                              text=True, encoding="utf-8", capture_output=True)

    def test_check_and_doctor_warn_and_exit_zero(self):
        self.assertEqual(self.cli("start", self.folder, "--profile", "lite", "--yes", "--no-sync").returncode, 0)
        state = self.folder / "CONTEXT.md"
        clean = self.cli("check", self.folder).stdout
        self.assertNotIn("WARN", clean)
        text = state.read_text(encoding="utf-8")
        # A Windows editor adds a byte order mark and its own line endings.
        state.write_bytes(b"\xef\xbb\xbf" + (text + "\n" + text).replace("\n", "\r\n").encode("utf-8"))
        checked = self.cli("check", self.folder)
        self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
        self.assertIn("WAYSLATE_CHECK=PASS", checked.stdout)
        for code in (FRONTMATTER, HEADING):
            self.assertRegex(checked.stdout, rf"WARN {code} \S*CONTEXT\.md: ")
        findings = json.loads(self.cli("doctor", self.folder, "--json").stdout)["findings"]
        self.assertLessEqual({(FRONTMATTER, "structure", "CONTEXT.md"), (HEADING, "structure", "CONTEXT.md")},
                             {(f["id"], f["category"], f["path"]) for f in findings})

    def test_portable_and_project_files_are_covered(self):
        for name in ("AI_BOOTSTRAP.md", "RULES.md"):
            self.folder.mkdir(exist_ok=True)
            (self.folder / name).write_text("MODE = READ_ONLY\nEVIDENCE != AUTHORIZATION\nCONTEXT.toml\n", encoding="utf-8")
        (self.folder / "context.md").write_text("## A\n## a\n", encoding="utf-8")
        self.assertIn(f"WARN {HEADING}", self.cli("check", self.folder).stdout)
        project = self.folder / "projects/one"
        project.mkdir(parents=True)
        (project / "context.md").write_text("## B\n## b\n", encoding="utf-8")
        paths = {Path(f["path"]).parent.name for f in context_lint.check_state_structure(self.folder)}
        self.assertEqual(paths, {"notes", "one"})
        self.assertEqual(context_lint.check_state_structure(self.base / "missing"), [])


if __name__ == "__main__":
    unittest.main()
