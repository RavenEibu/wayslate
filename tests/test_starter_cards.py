"""templates/cards.toml: short rules for the mistakes that small models make most, ready to copy."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from tests._env import isolated_env

ROOT = Path(__file__).resolve().parents[1]
STARTER = ROOT / "templates" / "cards.toml"
sys.path.insert(0, str(ROOT))
from modules.knowledge.secrets import has_secret  # noqa: E402
from tools.wayslate import cards  # noqa: E402

REQUESTS = {
    "no-card-numbers-or-secrets": ("Save my credit card for the hotel", "Where do I put the API key?", "note the PASSWORD"),
    "never-invent-values": ("What is the balance of the trip fund?", "Add the cost of the paint", "how much is left?"),
    "update-context-in-place": ("Update CONTEXT.md, we are done", "Please save progress", "What is the next step?"),
    "seen-once-is-for-procedures": ("Write down this procedure", "I do this every month", "Mark as done: buy a gift"),
}


class Starter(unittest.TestCase):
    def setUp(self):
        self.cards = cards.load(STARTER)

    def test_each_request_brings_its_card_and_other_requests_bring_none(self):
        self.assertEqual([card["id"] for card in self.cards], list(REQUESTS))
        for identifier, requests in REQUESTS.items():
            for request in requests:
                self.assertIn(identifier, [card["id"] for card in cards.select(self.cards, request)], request)
        for request in ("", "Explain how tides work", "Rename this function", "contextual advertising", "tokens of thanks",
                        "costume ideas", "totally fine"):
            self.assertEqual(cards.select(self.cards, request), [], request)

    def test_every_card_fits_together_in_one_answer(self):
        everything = cards.select(self.cards, " and ".join(requests[0] for requests in REQUESTS.values()))
        self.assertEqual(len(everything), len(self.cards))
        self.assertLessEqual(len(cards.render(everything).encode()), cards.DEFAULT_BUDGET)

    def test_the_always_cards_are_whole_within_their_limit(self):
        always = [card for card in self.cards if card["always"]]
        self.assertEqual([card["id"] for card in always], ["no-card-numbers-or-secrets", "never-invent-values"])
        text = cards.always_text(STARTER)
        self.assertEqual(text.count("\n"), len(always))
        for card in always:
            self.assertIn(card["text"], text)

    def test_the_context_card_names_both_spellings_and_never_asks_for_a_second_file(self):
        text = next(card["text"] for card in self.cards if card["id"] == "update-context-in-place")
        self.assertIn("`context.md` or `CONTEXT.md`", text)
        self.assertIn("never create the other", text)
        self.assertLessEqual(len(text), 400)

    def test_the_file_can_be_copied_to_a_client(self):
        text = STARTER.read_text(encoding="utf-8")
        self.assertFalse(has_secret(text))  # `sync --rules` refuses to copy text that looks like a secret
        self.assertTrue(text.isascii())


class Copied(unittest.TestCase):
    def test_a_lite_workspace_and_a_client_use_the_copy(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        env = isolated_env(base, enable_providers=("claude",))

        def cli(*args, cwd=base):
            result = subprocess.run([sys.executable, str(ROOT / "tools/bin/wayslate"), *map(str, args)], input="", cwd=cwd,
                                    env=env, text=True, encoding="utf-8", capture_output=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            return result.stdout

        folder = base / "agenda"
        cli("start", folder, "--profile", "lite", "--yes", "--no-sync")
        for target in (folder / "rules", base / "home" / "rules"):
            target.mkdir(exist_ok=True)
            shutil.copy(STARTER, target / "cards.toml")
        shown = cli("rules", "card", "--query", "add the cost of the paint", cwd=folder)
        self.assertEqual(shown.count("[never-invent-values]"), 1)  # the same card in both places shows once
        self.assertNotIn("WARN", cli("check", folder))
        (base / "account" / ".claude").mkdir(exist_ok=True)
        cli("sync", "--rules")
        block = (base / "account" / ".claude" / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertIn("[no-card-numbers-or-secrets]", block)
        self.assertIn("[never-invent-values]", block)


if __name__ == "__main__":
    unittest.main()
