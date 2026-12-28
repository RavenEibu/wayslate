import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from tests._env import cached_zipapp  # noqa: E402
from tools.wayslate import drafts  # noqa: E402

CONTROLS = '''
[controls]
deny_terms = ["moonlight project"]

[controls.audience.partner]
deny_terms = ["internal-codename", "señal roja"]
'''


class Review(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        (self.base / "home" / "rules").mkdir(parents=True)
        (self.base / "home" / "rules" / "controls.toml").write_text(CONTROLS, encoding="utf-8")
        self.env = {"PATH": os.environ["PATH"], "HOME": str(self.base), "USERPROFILE": str(self.base), "WAYSLATE_HOME": str(self.base / "home")}

    def run_cli(self, text, *extra, **kwargs):
        return subprocess.run([sys.executable, str(ROOT / "tools/bin/wayslate"), "rules", "review-draft", *extra],
                              input=text, text=True, capture_output=True, env=self.env, cwd=self.base, **kwargs)

    def test_a_forbidden_term_is_flagged_without_printing_it(self):
        result = self.run_cli("We discussed the Moonlight Project today.\nNothing else.\n")
        self.assertEqual(result.returncode, 1)
        self.assertIn("line(s) 1", result.stderr)
        for stream in (result.stdout, result.stderr):
            self.assertNotIn("moonlight", stream.lower())

    def test_clean_text_and_unrelated_words_pass(self):
        for text in ("The moon was bright. A project plan followed.", "moonlighting is fine", ""):
            self.assertEqual(self.run_cli(text).returncode, 0, text)

    def test_audience_terms_apply_only_to_that_audience(self):
        text = "Mention of internal-codename and SEÑAL ROJA here."
        self.assertEqual(self.run_cli(text).returncode, 0)
        result = self.run_cli(text, "--audience", "partner")
        self.assertEqual(result.returncode, 1)
        self.assertIn("2 forbidden term(s)", result.stderr)
        self.assertNotIn("codename", result.stderr)
        self.assertEqual(self.run_cli("senal roja", "--audience", "partner").returncode, 1)  # accents fold

    def test_warn_mode_never_blocks(self):
        result = self.run_cli("moonlight project", "--mode", "warn")
        self.assertEqual(result.returncode, 0)
        self.assertIn("warning", result.stderr)

    def test_a_hook_blocks_at_most_once_per_turn(self):
        event = json.dumps({"session_id": "s1", "turn_id": "t1", "last_assistant_message": "moonlight project report"})
        first = self.run_cli(event, "--format", "claude")
        self.assertEqual(json.loads(first.stdout)["decision"], "block")
        self.assertNotIn("moonlight", first.stdout.lower())
        second = self.run_cli(event, "--format", "claude")
        self.assertEqual((second.returncode, second.stdout), (0, ""))
        self.assertIn("warning", second.stderr)
        other_turn = json.dumps({"session_id": "s1", "turn_id": "t2", "last_assistant_message": "moonlight project"})
        self.assertEqual(json.loads(self.run_cli(other_turn, "--format", "gemini-cli").stdout)["decision"], "deny")
        # Without any ID, nothing could end the holds of a client that says that it already goes on.
        active = json.dumps({"stop_hook_active": True, "last_assistant_message": "moonlight project"})
        self.assertEqual(self.run_cli(active, "--format", "claude").stdout, "")

    def test_a_client_that_sends_no_turn_id_is_held_in_every_turn(self):
        def stop(active):
            event = {"session_id": "s2", "transcript_path": "/x/s2.jsonl", "stop_hook_active": active,
                     "last_assistant_message": "moonlight project"}
            return self.run_cli(json.dumps(event), "--format", "claude").stdout

        for turn in (1, 2, 3):
            self.assertEqual(json.loads(stop(False))["decision"], "block", f"turn {turn}")
            self.assertEqual(stop(True), "", f"turn {turn}")  # it goes on after one hold

    def test_a_client_that_sends_no_id_at_all_is_held_in_every_turn(self):
        for turn in (1, 2):
            shown = [self.run_cli(json.dumps({"stop_hook_active": active, "last_assistant_message": "the moonlight project"}),
                                  "--format", "claude").stdout for active in (False, True)]
            self.assertEqual([bool(text) for text in shown], [True, False], f"turn {turn}")

    def test_a_turn_that_another_hook_kept_going_is_still_reviewed_once(self):
        def stop(active, text, **turn):
            event = {"session_id": "s3", "stop_hook_active": active, "last_assistant_message": text, **turn}
            return bool(self.run_cli(json.dumps(event), "--format", "claude").stdout)

        clean, private = "All done.", "the moonlight project"
        for turn in (1, 2):  # the hold of the first turn does not count for the second
            self.assertEqual([stop(False, clean), stop(True, clean), stop(True, private), stop(True, private)],
                             [False, False, True, False], f"turn {turn}")
        for turn in ("t1", "t2"):
            self.assertEqual([stop(True, private, turn_id=turn), stop(True, private, turn_id=turn)], [True, False], turn)

    @unittest.skipUnless(os.name == "posix" and os.getuid(), "needs a folder that its owner cannot write")
    def test_a_home_that_cannot_be_written_still_holds_the_first_reply_of_a_turn(self):
        state = self.base / "home" / ".wayslate-state"
        state.mkdir(exist_ok=True)
        state.chmod(0o500)
        self.addCleanup(state.chmod, 0o700)
        event = {"session_id": "s4", "last_assistant_message": "the moonlight project"}
        for active, held in ((False, True), (True, False), (None, False)):  # the last two would have no end
            done = self.run_cli(json.dumps({**event, "stop_hook_active": active}), "--format", "claude")
            self.assertEqual((done.returncode, bool(done.stdout)), (0, held), active)

    def test_broken_controls_hold_a_reply_once_and_say_why(self):
        (self.base / "home" / "rules" / "controls.toml").write_text("[controls]\ndeny_term = []\n", encoding="utf-8")
        event = json.dumps({"session_id": "s1", "turn_id": "t1", "last_assistant_message": "hello"})
        first, second = (self.run_cli(event, "--format", "claude") for _ in range(2))
        self.assertEqual(first.returncode, 0)  # a client reads exit 2 as "go on", so the reply would never end
        self.assertIn("Unknown key 'deny_term'", json.loads(first.stdout)["reason"])
        self.assertEqual((second.returncode, second.stdout), (0, ""))
        self.assertIn("was not reviewed", second.stderr)
        self.assertEqual(self.run_cli("hello").returncode, 2)

    def test_no_terms_means_no_review(self):
        (self.base / "home" / "rules" / "controls.toml").unlink()
        self.assertEqual(self.run_cli("moonlight project").returncode, 0)

    def test_a_literal_password_or_card_is_held_with_no_terms_and_never_shown(self):
        (self.base / "home" / "rules" / "controls.toml").unlink()
        secret, card = "Tr0ub4dor" + "-and-3", "4" + "1" * 15
        text = f"Use this:\npassword = {secret}\ncard {card}\n"
        plain = self.run_cli(text)
        self.assertEqual(plain.returncode, 1)
        self.assertIn("2 secret or card value(s) (payment-card, secret-value) found on line(s) 2, 3.", plain.stderr)
        event = json.dumps({"session_id": "s1", "turn_id": "t1", "last_assistant_message": text})
        first, second = (self.run_cli(event, "--format", "claude") for _ in range(2))
        self.assertEqual(json.loads(first.stdout)["decision"], "block")
        self.assertEqual((second.returncode, second.stdout), (0, ""))
        for shown in (plain, first, second):
            for value in (secret, card):
                self.assertNotIn(value, shown.stdout + shown.stderr)

    def test_terms_and_secrets_are_counted_apart(self):
        result = self.run_cli("the moonlight project\napi_key: " + "aB3d" * 4 + "\n")
        self.assertIn("1 forbidden term(s) and 1 secret or card value(s) (secret-value) found on line(s) 1, 2.", result.stderr)

    def test_a_file_is_the_draft_even_when_it_holds_json(self):
        draft = self.base / "draft.json"
        for content in ({"note": "the moonlight project"}, {"message": "fine", "note": "the moonlight project"}):
            draft.write_text(json.dumps(content), encoding="utf-8")
            self.assertEqual(self.run_cli("", "--file", str(draft)).returncode, 1)

    def test_a_wrong_project_or_audience_is_an_error_and_not_a_clean_draft(self):
        layer = self.base / "case.toml"
        layer.write_text('[controls.audience.cloud]\ndeny_terms = ["harbor hall"]\n', encoding="utf-8")
        text = "Meet at Harbor Hall."
        self.assertEqual(self.run_cli(text, "--project", str(layer), "--audience", "cloud").returncode, 1)
        for argv in (("--project", str(self.base / "typo.toml"), "--audience", "cloud"),
                     ("--project", str(layer), "--audience", "clod")):
            result = self.run_cli(text, *argv)
            self.assertEqual((result.returncode, result.stdout), (2, ""), argv)
            self.assertIn("error:", result.stderr)

    def test_hits_returns_fingerprints_only(self):
        found = drafts.hits("a\nmoonlight project\n", ["moonlight project"])
        self.assertEqual([n for _, n in found], [2])
        self.assertNotIn("moonlight", json.dumps(found))


class Portable(unittest.TestCase):
    def test_the_archive_reviews_a_draft_without_an_installation(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder).resolve()
            pyz = cached_zipapp(base / "wayslate.pyz")
            (base / "home" / "rules").mkdir(parents=True)
            (base / "home" / "rules" / "controls.toml").write_text(CONTROLS, encoding="utf-8")
            env = {"PATH": "/nonexistent", "HOME": str(base), "USERPROFILE": str(base), "WAYSLATE_HOME": str(base / "home"),
                   "XDG_CACHE_HOME": str(base / "cache")}
            run = subprocess.run([sys.executable, "-I", str(pyz), "rules", "review-draft"], input="the moonlight project",
                                 text=True, capture_output=True, env=env, cwd=base)
            self.assertEqual(run.returncode, 1, run.stderr)
            self.assertNotIn("moonlight", run.stderr)


if __name__ == "__main__":
    unittest.main()
