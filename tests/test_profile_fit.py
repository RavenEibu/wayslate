import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build_zipapp  # noqa: E402
import profile_fit  # noqa: E402
from tests._env import isolated_env  # noqa: E402
from tools.context_doctor import diagnose  # noqa: E402


def workspace(base, profile, window=None, extra=0):
    base.mkdir(parents=True, exist_ok=True)
    model = f"[model]\ncontext_tokens = {window}\n" if window else ""
    (base / "CONTEXT.toml").write_text(f'profile = "{profile}"\n{model}', encoding="utf-8")
    (base / "AI_BOOTSTRAP.md").write_text("# Bootstrap\n" + "rule line\n" * 20, encoding="utf-8")
    (base / "RULES.md").write_text("# Rules\n" + "- a rule\n" * (10 + extra), encoding="utf-8")
    (base / "CONTEXT.md").write_text("# Context\nnow\n", encoding="utf-8")
    return base


class Fit(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        self.home = self.base / "home"
        self.home.mkdir()

    def ids(self, root):
        return {f["id"]: f for f in profile_fit.assess(root, self.home)}

    def test_a_small_workspace_fits_a_declared_window(self):
        found = self.ids(workspace(self.base / "a", "lite", 8192))
        self.assertEqual(list(found), ["PROFILE_FIT"])
        self.assertEqual(found["PROFILE_FIT"]["severity"], "INFO")

    def test_a_large_entry_read_exceeds_a_small_window_and_the_advice_names_the_other_profile(self):
        root = workspace(self.base / "b", "full", 400, extra=300)
        found = self.ids(root)
        self.assertEqual(list(found), ["PROFILE_TOO_LARGE"])
        self.assertIn("--profile lite", found["PROFILE_TOO_LARGE"]["message"])
        lite = workspace(self.base / "c", "lite", 400, extra=300)
        self.assertNotIn("--profile lite", self.ids(lite)["PROFILE_TOO_LARGE"]["message"])

    def test_the_advice_for_a_full_folder_is_a_new_one_because_start_refuses_to_shrink_it(self):
        message = self.ids(workspace(self.base / "b2", "full", 400, extra=300))["PROFILE_TOO_LARGE"]["message"]
        self.assertIn("create a new Lite folder", message)
        self.assertIn("wayslate start NEW_DIR --profile lite", message)
        self.assertNotIn("start the folder again", message)
        env = isolated_env(self.base / "account")

        def start(folder, *arguments):
            return subprocess.run([sys.executable, str(ROOT / "tools/bin/wayslate"), "start", str(folder), "--yes",
                                   "--no-sync", *arguments], cwd=self.base, env=env, capture_output=True, text=True)

        self.assertEqual(start(self.base / "grown").returncode, 0)
        refused = start(self.base / "grown", "--profile", "lite")
        self.assertEqual(refused.returncode, 1)
        self.assertIn("Use a new folder for a Lite workspace", refused.stderr)
        self.assertEqual(start(self.base / "small", "--profile", "lite").returncode, 0)

    def test_nothing_is_said_without_a_declared_window_and_nothing_is_inferred(self):
        self.assertEqual(self.ids(workspace(self.base / "d", "full")), {})
        (self.home / "config").mkdir()
        (self.home / "config" / "model.toml").write_text("[model]\ncontext_tokens = 300\n", encoding="utf-8")
        self.assertIn("PROFILE_TOO_LARGE", self.ids(workspace(self.base / "e", "full", extra=200)))
        for bad in ("0", "-5", '"big"', "1.5"):
            (self.home / "config" / "model.toml").write_text(f"[model]\ncontext_tokens = {bad}\n", encoding="utf-8")
            self.assertEqual(self.ids(workspace(self.base / "f", "full", extra=200)), {}, bad)

    def test_the_workspace_declaration_wins_over_the_home(self):
        (self.home / "config").mkdir()
        (self.home / "config" / "model.toml").write_text("[model]\ncontext_tokens = 100\n", encoding="utf-8")
        self.assertEqual(list(self.ids(workspace(self.base / "g", "lite", 32000))), ["PROFILE_FIT"])

    def test_every_file_read_on_entry_counts_and_the_person_rules_only_in_full(self):
        rules = self.home / "rules"
        rules.mkdir()
        (rules / "core.md").write_text("c" * 6000, encoding="utf-8")
        (rules / "user.md").write_text("u" * 3000, encoding="utf-8")
        own = {}
        for profile in ("lite", "full"):
            root = workspace(self.base / profile, profile, 100_000)
            tokens, names = profile_fit.entry_tokens(root, profile, self.home)
            own[profile] = -(-sum(path.stat().st_size for path in root.iterdir()) // 3)
            self.assertIn("CONTEXT.toml", names)
            self.assertEqual({"rules/core.md", "rules/user.md"} <= set(names), profile == "full")
            self.assertAlmostEqual(tokens, own[profile] + (3000 if profile == "full" else 0), delta=1)
        # A window that holds the workspace alone is too small once the person's rules are counted.
        window = own["full"] * 4 + 40
        root = workspace(self.base / "tight", "full", window)
        self.assertEqual(list(self.ids(root)), ["PROFILE_TOO_LARGE"])
        self.assertEqual([f["id"] for f in profile_fit.assess(root, self.base / "empty")], ["PROFILE_FIT"])

    def test_the_message_says_it_measures_size_and_not_the_model(self):
        for name, extra in (("fits", 0), ("large", 3000)):
            (finding,) = self.ids(workspace(self.base / name, "lite", 8192, extra=extra)).values()
            self.assertIn("This is size, not how capable the model is", finding["message"])
            self.assertIn("MCP tools or `wayslate ask` add comes on top", finding["message"])

    def test_doctor_reports_it(self):
        root = workspace(self.base / "h", "lite", 500, extra=200)
        with __import__("unittest.mock", fromlist=["patch"]).patch.dict(os.environ, {"WAYSLATE_HOME": str(self.home)}):
            ids = {f["id"] for f in diagnose(root)}
        self.assertIn("PROFILE_TOO_LARGE", ids)


class Portable(unittest.TestCase):
    def test_the_archive_gives_the_same_advice_without_an_installation(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder).resolve()
            pyz = build_zipapp.build_zipapp(base / "wayslate.pyz")
            root = workspace(base / "w", "full", 400, extra=300)
            env = {"PATH": "/nonexistent", "HOME": str(base), "USERPROFILE": str(base), "WAYSLATE_HOME": str(base / "home"),
                   "XDG_CACHE_HOME": str(base / "cache")}
            run = subprocess.run([sys.executable, "-I", str(pyz), "doctor", str(root)], cwd=base, env=env,
                                 capture_output=True, text=True)
            self.assertIn("PROFILE_TOO_LARGE", run.stdout + run.stderr)


if __name__ == "__main__":
    unittest.main()
