"""wayslate/scrub-rehydrate: the commands that the skill shows must stop on a leak and on every wrong input."""
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
import tomllib
import unittest

from tests._env import isolated_env
from tests.test_peer_threads import CATALOG, ROOT, VENDORS, parts

from tools.wayslate import cards

SKILL = CATALOG / "wayslate/scrub-rehydrate"
# Made-up people and places.
SOURCE = "Mara Quill met the clinic at Harbor Hall.\nQuill paid the bill on day 12.\n"
CASE = '''[placeholders]
"[PARTY_1]" = "Mara Quill"
"[PARTY_1_SHORT]" = "Quill"
"[PLACE_1]" = "Harbor Hall"
[controls.audience.cloud]
deny_terms = ["Mara Quill", "Quill", "Harbor Hall"]
'''


class Text(unittest.TestCase):
    def setUp(self):
        self.head, self.body = parts(SKILL)

    def test_it_is_short_portable_and_promises_nothing_it_cannot_prove(self):
        self.assertEqual((self.head["name"], self.head["license"]), ("scrub-rehydrate", "Apache-2.0"))
        self.assertLessEqual(len(self.head["description"].encode("utf-8")), 152)
        self.assertLessEqual(len(self.body.splitlines()), 60)
        for rule in ("`PLACEHOLDERS != ANONYMOUS`", "`CLEAN_SCAN != SAFE_TO_SEND`", "`LOCAL_MODEL = FINDER, NOT GATE`",
                     "`NO_HUMAN_YES -> NOTHING_LEAVES`"):
            self.assertIn(rule, self.body)
        self.assertIn("It is not legal advice", self.body)
        for path in SKILL.iterdir():
            self.assertEqual(VENDORS.findall(path.read_text(encoding="utf-8")), [], path.name)

    def test_privacy_gate_points_to_it(self):
        gate = (ROOT / "modules/skills-learning/skills/privacy-gate/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("`wayslate skills activate wayslate/scrub-rehydrate`", gate)

    def test_the_card_loads_and_comes_only_when_it_applies(self):
        (card,) = cards.load(SKILL / "card.toml")
        self.assertFalse(card["always"])
        self.assertNotIn(card["id"], {other["id"] for other in cards.load(ROOT / "templates/cards.toml")})
        for request, count in (("Please anonymize this contract", 1), ("redact the letter", 1), ("Explain how tides work", 0)):
            self.assertEqual(len(cards.select([card], request)), count, request)


class Commands(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.env = isolated_env(self.base)
        self.case = self.base / "case"
        self.case.mkdir()
        scrubbed = SOURCE
        for label, value in sorted(tomllib.loads(CASE)["placeholders"].items(), key=lambda item: -len(item[1])):
            scrubbed = scrubbed.replace(value, label)
        self.write(source=SOURCE, scrubbed=scrubbed)
        (self.case / "case.toml").write_text(CASE, encoding="utf-8")
        # The commands come from the skill itself, so its text and the tools cannot drift apart.
        block = re.search(r"```bash\n(.*?)```", (SKILL / "SKILL.md").read_text(encoding="utf-8"), re.S)[1]
        self.source, self.draft, self.shapes = (shlex.split(line, comments=True)[1:] for line in block.strip().splitlines())

    def write(self, **files):
        for name, text in files.items():
            (self.case / f"{name}.md").write_text(text, encoding="utf-8")

    def run_cli(self, argv, code):
        result = subprocess.run([sys.executable, str(ROOT / "tools/bin/wayslate"), *argv], cwd=self.case, env=self.env,
                                capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        for value in ("quill", "harbor", "example.invalid", "Tr0ub4dor"):
            self.assertNotIn(value.lower(), (result.stdout + result.stderr).lower())
        return result.stderr

    def test_the_three_checks_pass_on_a_scrubbed_copy_and_prove_the_list_is_loaded(self):
        self.assertIn("4 forbidden term(s)", self.run_cli(self.source, 1))
        self.assertEqual(self.run_cli(self.draft, 0), "")
        self.assertEqual(self.run_cli(self.shapes, 0), "")

    def test_a_value_left_behind_stops_the_draft(self):
        clean = (self.case / "scrubbed.md").read_text(encoding="utf-8")
        for left, kinds in (("Ask QUILL again.", (self.draft, self.shapes)),
                            ("Write to clinic" + "@example.invalid.", (self.shapes,)),
                            ("The visit was on 2026-03-12.", (self.shapes,)),
                            ("Portal password: " + "Tr0ub4dor" + "-and-3", (self.draft, self.shapes))):
            self.write(scrubbed=clean + left + "\n")
            for argv in kinds:
                with self.subTest(left=left[:8], command=argv[1]):
                    self.assertIn("line", self.run_cli(argv, 1))

    def test_a_wrong_name_or_an_unreadable_file_never_passes_for_clean(self):
        for argv in (self.source, self.draft, self.shapes):
            for old, new in (("case.toml", "caes.toml"), ("cloud", "clod")):
                self.assertIn("error:", self.run_cli([new if word == old else word for word in argv], 2))
        (self.case / "scrubbed.md").write_bytes("Se\u00f1ora".encode("latin-1"))
        for argv in (self.draft, self.shapes):
            self.assertIn("error:", self.run_cli(argv, 2))


if __name__ == "__main__":
    unittest.main()
