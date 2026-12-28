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
from tools.wayslate import controls  # noqa: E402

PROJECT = '''
[controls]
require_receipt = ["push"]
protect_repos = ["/srv/product"]
'''
ALICE = '''
[controls]
deny_terms = ["synthetic-term-one", "synthetic-term-two"]
require_receipt = ["commit"]
scan_output = true

[controls.audience.partner]
deny_terms = ["internal-codename"]
'''


class Controls(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.project = self.base / "CONTEXT.toml"
        self.project.write_text(PROJECT, encoding="utf-8")

    def home(self, name, text=None):
        folder = self.base / name
        (folder / "rules").mkdir(parents=True)
        if text is not None:
            (folder / "rules" / "controls.toml").write_text(text, encoding="utf-8")
        return folder

    def test_same_repository_different_people_different_controls(self):
        alice, bob = self.home("alice", ALICE), self.home("bob")
        a = controls.effective(self.project, alice)
        b = controls.effective(self.project, bob)
        self.assertEqual(a["require_receipt"], ["commit", "push"])
        self.assertEqual(b["require_receipt"], ["push"])
        self.assertTrue(a["scan_output"] and not b["scan_output"])
        self.assertEqual(len(a["deny_terms"]), 2)
        self.assertEqual(b["deny_terms"], [])
        self.assertEqual(a["protect_repos"], b["protect_repos"])

    def test_a_personal_layer_only_adds(self):
        loose = ('[controls]\nrequire_receipt = []\nscan_output = false\nprotect_repos = []\n')
        bob = self.home("bob", loose)
        effective = controls.effective(self.project, bob)
        self.assertEqual(effective["require_receipt"], ["push"])
        self.assertEqual(effective["protect_repos"], ["/srv/product"])
        self.project.write_text(PROJECT + "scan_output = true\n", encoding="utf-8")
        self.assertTrue(controls.effective(self.project, bob)["scan_output"])

    def test_what_one_layer_names_never_narrows_another(self):
        both, every = "/srv/own", sorted(controls.OPERATIONS)
        own = f'[controls]\nprotect_repos = ["{both}"]\n'  # it names no operation, and that means all of them
        for text, project, person in ((own, ["push"], every), (own + 'require_receipt = ["edit"]\n', ["edit", "push"], ["edit", "push"])):
            merged = controls.effective(self.project, self.home(f"h{len(text)}", text))
            self.assertEqual(merged["receipts"], {"/srv/product": project, both: person})
        # A project that only names operations adds them. It says nothing about the ones that you left out.
        self.project.write_text('[controls]\nrequire_receipt = ["push"]\n', encoding="utf-8")
        self.assertEqual(controls.effective(self.project, self.home("own", own))["receipts"], {both: every})
        self.assertEqual(controls.effective(self.project, self.home("flag"), also=[both])["receipts"], {both: every})
        narrow = self.home("narrow", '[controls]\nrequire_receipt = ["commit"]\n')  # the person's own file does narrow a flag
        self.assertEqual(controls.effective(self.project, narrow, also=[both])["receipts"], {both: ["commit", "push"]})

    def test_keys_that_could_relax_anything_do_not_exist(self):
        for key in ("allow_write = true", "disable_gate = true", "allow = [\"push\"]", "skip_receipt = [\"edit\"]",
                    "unprotect_repos = [\"/x\"]", "scan_output = \"no\"", "require_receipt = [\"merge\"]",
                    "protect_repos = [\"relative/path\"]", "protect_repos = [\"..\\\\x\"]", "deny_terms = [\"ab\"]"):
            home = self.home("x" + str(abs(hash(key))), f"[controls]\n{key}\n")
            with self.assertRaises(ValueError, msg=key):
                controls.effective(self.project, home)
        home = self.home("extra", "[other]\nx = 1\n[controls]\nscan_output = true\n")
        with self.assertRaises(ValueError):
            controls.effective(self.project, home)

    def test_an_error_names_the_file_and_the_key_and_never_a_value(self):
        term = "moonlight" + " project"
        for number, (text, hint) in enumerate((
                ("[controls]\ndeny_terms = 'TERM'\n", "`deny_terms` must be a list of texts"),
                ("[controls]\ndeny_terms = ['TERM', 'ab']\n", "items of 3 to 64 characters"),
                ("[controls]\nprotect_repos = ['TERM']\n", "`protect_repos` takes only absolute paths"),
                ("[controls]\nrequire_receipt = ['TERM']\n", "`require_receipt` takes only edit, commit, push, merge-request"),
                ("[controls]\naudience = 'TERM'\n", "`audience` must hold at most 16 tables"),
                ("[controls.audience.partner]\ndeny_terms = ['TERM', 1]\n", "`audience.partner.deny_terms` must be a list"),
                ("[controls.audience.'TERM']\ndeny_terms = []\n", "Each `audience` must be a table"),
                ("deny_terms = ['TERM']\n", "Key 'deny_terms' is outside [controls]"),
                ("[controls]\ndeny_terms = ['TERM'\nx = 1\n", "Cannot read controls.toml: Unclosed array (at line 3"))):
            home = self.home(f"case-{number}", text.replace("TERM", term))
            with self.assertRaises(ValueError) as caught:
                controls.effective(self.project, home)
            self.assertIn("controls.toml", str(caught.exception))
            self.assertIn(hint, str(caught.exception))
            self.assertNotIn(term, str(caught.exception))
        self.project.write_text("[controls]\nallow = true\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Invalid controls in CONTEXT.toml: Unknown key 'allow'. Use audience, deny_terms"):
            controls.effective(self.project, self.home("clean"))

    def test_summary_never_prints_terms(self):
        text = json.dumps(controls.summary(controls.effective(self.project, self.home("alice", ALICE))))
        for secret in ("synthetic-term-one", "internal-codename"):
            self.assertNotIn(secret, text)

    def test_nested_repo_inherits_parent_operations_in_summary(self):
        outer = {"deny_terms": [], "protect_repos": ["/srv/product"], "require_receipt": [], "receipts": {},
                 "scan_output": False, "audience": {}}
        inner = {"deny_terms": [], "protect_repos": ["/srv/product/sub"], "require_receipt": ["push"], "receipts": {},
                 "scan_output": False, "audience": {}}
        self.assertEqual(controls.summary(controls.merge(outer, inner))["receipts"]["/srv/product/sub"],
                         list(sorted(controls.OPERATIONS)))

    def test_cli_in_a_clean_environment_from_the_archive(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder).resolve()
            pyz = cached_zipapp(base / "wayslate.pyz")
            (base / "p").mkdir()
            (base / "p" / "CONTEXT.toml").write_text(PROJECT, encoding="utf-8")
            outputs = []
            for name, text in (("alice", ALICE), ("bob", None)):
                home = self.base / ("h-" + name)
                (home / "rules").mkdir(parents=True)
                if text:
                    (home / "rules" / "controls.toml").write_text(text, encoding="utf-8")
                env = {"PATH": "/nonexistent", "HOME": str(base), "USERPROFILE": str(base), "WAYSLATE_HOME": str(home),
                       "XDG_CACHE_HOME": str(base / "cache")}
                run = subprocess.run([sys.executable, "-I", str(pyz), "rules", "controls", "--project",
                                      str(base / "p" / "CONTEXT.toml")], cwd=base, env=env, capture_output=True, text=True)
                self.assertEqual(run.returncode, 0, run.stderr)
                outputs.append(json.loads(run.stdout))
            self.assertTrue(outputs[0]["scan_output"] and not outputs[1]["scan_output"])
            self.assertEqual(outputs[1]["require_receipt"], ["push"])


if __name__ == "__main__":
    unittest.main()
