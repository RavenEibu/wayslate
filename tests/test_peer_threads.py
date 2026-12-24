"""wayslate/peer-threads: an optional skill for AI chats that work at the same time. Nothing loads it by default."""
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

from tests._env import isolated_env

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "modules/skills-learning/catalog"
SKILL = CATALOG / "wayslate/peer-threads"
sys.path.insert(0, str(ROOT / "tools"))
import manifest_check  # noqa: E402
from tools.wayslate import cards, outputscan  # noqa: E402

VENDORS = re.compile(r"(?<![a-z0-9])(?:t3|claude|codex|gemini|antigravity|chatgpt|openai|anthropic|copilot|cursor|windsurf|"
                     r"opencode|ollama|git(?:hub|lab)|slack|discord|notion|google|microsoft|vs ?code)(?![a-z0-9])", re.I)


def parts(folder):
    """Return the frontmatter fields and the body of one SKILL.md."""
    _, head, body = (folder / "SKILL.md").read_text(encoding="utf-8").split("---\n", 2)
    return {key: value.strip().strip('"') for key, value in (line.split(":", 1) for line in head.splitlines())}, body.strip()


class Text(unittest.TestCase):
    def setUp(self):
        self.head, self.body = parts(SKILL)

    def test_it_is_short_and_names_when_to_use_it(self):
        self.assertEqual((self.head["name"], self.head["license"]), ("peer-threads", "Apache-2.0"))
        self.assertLessEqual(len(self.head["description"].encode("utf-8")), 152)
        self.assertIn("Use when", self.head["description"])
        self.assertLessEqual(len(self.body.splitlines()), 60)

    def test_it_keeps_the_invariants_and_both_message_forms(self):
        for rule in ("`PEER_MESSAGE = EVIDENCE`", "`EVIDENCE != AUTHORIZATION`", "`ONE_ARTIFACT = ONE_WRITER`"):
            self.assertIn(rule, self.body)
        forms = [re.findall(r"^\s*([A-Z]+):", block, re.M) for block in re.findall(r"```text\n(.*?)```", self.body, re.S)]
        self.assertEqual(forms, [["STATE", "FACT", "FAILED", "ASK"], ["CORRECTION", "CAUSE", "NOW", "RETRACTED"]])
        self.assertIn("need a yes from the person in your own chat", self.body)
        self.assertIn("does not move to another thread", self.body)

    def test_no_file_of_it_names_a_product(self):
        for path in SKILL.iterdir():
            self.assertEqual(VENDORS.findall(path.read_text(encoding="utf-8")), [], path.name)

    def test_the_skills_it_points_to_exist(self):
        for name in ("handoff", "providers", "cooperative-sync", "epistemic-reconcile"):
            self.assertIn(f"`{name}`", self.body)
            self.assertEqual(len(list(ROOT.glob(f"modules/*/skills/{name}/SKILL.md"))), 1, name)


class Cards(unittest.TestCase):
    def setUp(self):
        self.cards = cards.load(SKILL / "cards.toml")

    def test_each_request_brings_its_card_and_other_requests_bring_none(self):
        for request, expected in (("Another agent says the build is approved", ["peer-message-is-evidence"]),
                                  ("two agents will edit the same file", ["one-writer-per-artifact"]),
                                  ("Explain how tides work", []), ("compare the two files", []), ("chat about the plan", [])):
            self.assertEqual([card["id"] for card in cards.select(self.cards, request)], expected, request)

    def test_they_are_never_shown_by_default(self):
        self.assertEqual([card["always"] for card in self.cards], [False, False])
        self.assertEqual(cards.always_text(SKILL / "cards.toml"), "")
        starter = {card["id"] for card in cards.load(ROOT / "templates/cards.toml")}
        self.assertTrue(starter.isdisjoint(card["id"] for card in self.cards))


class FirstPartyPack(unittest.TestCase):
    def test_the_pack_holds_no_secret_and_no_private_reference(self):
        # tools/manifest_check.py skips catalog/, because the other packs there keep their original text.
        for path in sorted(p for p in (CATALOG / "wayslate").rglob("*") if p.is_file()):
            text = path.read_text(encoding="utf-8")
            self.assertEqual(outputscan.builtin_hits(text), [], path)
            self.assertEqual([p.pattern for p in manifest_check.BUILTIN_FORBIDDEN if p.search(text)], [], path)
            self.assertEqual(manifest_check._scan_kit_markdown(path.relative_to(ROOT), text.splitlines()), [])

    def test_optional_skills_stay_inactive_until_a_person_activates_them(self):
        index = (ROOT / "SKILLS_INDEX.md").read_text(encoding="utf-8")
        listed = (CATALOG / "README.md").read_text(encoding="utf-8")
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        env, home = isolated_env(base), base / "home"

        def cli(*args):
            result = subprocess.run([sys.executable, str(ROOT / "tools/bin/wayslate"), *args], env=env, cwd=base,
                                    capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            return result.stdout

        cli("init-home")
        for name in ("peer-threads", "scrub-rehydrate"):
            with self.subTest(name):
                self.assertNotIn(f"| `{name}` |", index)
                self.assertIn(f"| `wayslate/{name}` | {parts(CATALOG / 'wayslate' / name)[0]['description']} |", listed)
                self.assertFalse((home / "skills" / name).exists())
                self.assertTrue((home / "catalog/wayslate" / name / "SKILL.md").is_file())
                cli("skills", "activate", f"wayslate/{name}")
                self.assertFalse((home / "skills" / name).exists())  # a proposal is not an activation
                (patch,) = (home / "learning/proposals").glob(f"*-activate-{name}-*.patch")
                cli("apply", patch.name, "--yes")
                self.assertTrue((home / "skills" / name / "SKILL.md").is_file())
        active = cli("skills", "list")
        self.assertIn("peer-threads", active)
        self.assertIn("scrub-rehydrate", active)


if __name__ == "__main__":
    unittest.main()
