import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build_zipapp  # noqa: E402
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
        active = json.dumps({"session_id": "s9", "stop_hook_active": True, "last_assistant_message": "moonlight project"})
        self.assertEqual(self.run_cli(active, "--format", "claude").stdout, "")

    def test_no_terms_means_no_review(self):
        (self.base / "home" / "rules" / "controls.toml").unlink()
        self.assertEqual(self.run_cli("moonlight project").returncode, 0)

    def test_hits_returns_fingerprints_only(self):
        found = drafts.hits("a\nmoonlight project\n", ["moonlight project"])
        self.assertEqual([n for _, n in found], [2])
        self.assertNotIn("moonlight", json.dumps(found))


class Portable(unittest.TestCase):
    def test_the_archive_reviews_a_draft_without_an_installation(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder).resolve()
            pyz = build_zipapp.build_zipapp(base / "wayslate.pyz")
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
