import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build_zipapp  # noqa: E402

CONTROLS = '[controls]\ndeny_terms = ["moonlight project", "internal-codename"]\nscan_output = true\n'


def git(repo, *args, check=True):
    return subprocess.run(["git", "-C", str(repo), "-c", "user.name=T", "-c", "user.email=t@example.invalid", *args],
                          check=check, capture_output=True, text=True)


class Scan(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        self.repo = self.base / "repo"
        self.repo.mkdir()
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.repo)], check=True)
        (self.repo / "keep.txt").write_text("fine\n", encoding="utf-8")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-qm", "seed")
        (self.base / "home" / "rules").mkdir(parents=True)
        (self.base / "home" / "rules" / "controls.toml").write_text(CONTROLS, encoding="utf-8")
        self.env = {"PATH": os.environ["PATH"], "HOME": str(self.base), "USERPROFILE": str(self.base), "WAYSLATE_HOME": str(self.base / "home"),
                    "SYSTEMROOT": os.environ.get("SYSTEMROOT", "")}

    def scan(self, *argv, command=None, **kwargs):
        command = command or [sys.executable, str(ROOT / "tools/bin/wayslate")]
        return subprocess.run([*command, "rules", "scan-output", *argv], cwd=self.repo, env=kwargs.pop("env", self.env),
                              capture_output=True, text=True, **kwargs)

    def stage(self, name, text):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        git(self.repo, "add", "-A")

    def test_a_term_in_an_added_line_fails_without_being_shown(self):
        self.stage("notes.md", "intro\nthe Moonlight Project is next\n")
        result = self.scan("--staged")
        self.assertEqual(result.returncode, 1)
        self.assertIn("diff notes.md:2", result.stderr)
        for stream in (result.stdout, result.stderr):
            self.assertNotIn("moonlight", stream.lower())

    def test_a_term_in_a_file_name_is_reported_without_the_name(self):
        self.stage("plans/internal-codename.md", "harmless\n")
        result = self.scan("--staged")
        self.assertEqual(result.returncode, 1)
        self.assertIn("name file 1", result.stderr)
        self.assertNotIn("codename", result.stderr.lower())

    def test_a_term_in_a_commit_message_fails(self):
        message = self.base / "msg"
        message.write_text("feat: add parser\n\nSee the moonlight project for context\n", encoding="utf-8")
        result = self.scan("--message", str(message))
        self.assertEqual(result.returncode, 1)
        self.assertIn("message line 3", result.stderr)
        self.assertNotIn("moonlight", result.stderr.lower())

    def test_clean_changes_and_lookalike_words_pass(self):
        self.stage("a.md", "moonlighting and project plans, a code name\n")
        self.assertEqual(self.scan("--staged").returncode, 0)

    def test_only_added_lines_count_and_removed_ones_do_not(self):
        self.stage("old.md", "the moonlight project\n")
        git(self.repo, "commit", "-qm", "old")
        (self.repo / "old.md").write_text("clean now\n", encoding="utf-8")
        git(self.repo, "add", "-A")
        self.assertEqual(self.scan("--staged").returncode, 0)

    def test_it_does_nothing_unless_the_control_is_on(self):
        self.stage("n.md", "moonlight project\n")
        (self.base / "home" / "rules" / "controls.toml").write_text(CONTROLS.replace("scan_output = true", ""),
                                                                    encoding="utf-8")
        self.assertEqual(self.scan("--staged", "--if-enabled").returncode, 0)
        self.assertEqual(self.scan("--staged").returncode, 1)  # asked for by hand, it still scans

    @unittest.skipIf(shutil.which("sh") is None, "needs a POSIX shell")
    def test_the_commit_hooks_stop_a_commit_from_the_portable_archive(self):
        pyz = build_zipapp.build_zipapp(self.base / "wayslate.pyz")
        hooks = self.repo / ".git" / "hooks"
        for name in ("pre-commit", "commit-msg"):
            shutil.copy(ROOT / "modules/product-guard/hooks" / name, hooks / name)
            (hooks / name).chmod(0o755)
        env = {**self.env, "PATH": "/usr/bin:/bin", "WAYSLATE": f"{sys.executable} -I {pyz}",
               "WAYSLATE_GATE_STATE": str(self.base / "state"), "XDG_CACHE_HOME": str(self.base / "cache")}
        self.stage("n.md", "the moonlight project\n")
        blocked = subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=T", "-c", "user.email=t@example.invalid",
                                  "commit", "-qm", "feat: add notes"], env=env, capture_output=True, text=True)
        self.assertNotEqual(blocked.returncode, 0)
        self.assertNotIn("moonlight", (blocked.stdout + blocked.stderr).lower())
        self.assertEqual(git(self.repo, "rev-list", "--count", "HEAD").stdout.strip(), "1")


class Portable(unittest.TestCase):
    def test_the_archive_scans_without_an_installation(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder).resolve()
            pyz = build_zipapp.build_zipapp(base / "wayslate.pyz")
            (base / "home" / "rules").mkdir(parents=True)
            (base / "home" / "rules" / "controls.toml").write_text(CONTROLS, encoding="utf-8")
            text = base / "t.txt"
            text.write_text("about the moonlight project\n", encoding="utf-8")
            env = {"PATH": "/nonexistent", "HOME": str(base), "USERPROFILE": str(base), "WAYSLATE_HOME": str(base / "home"),
                   "XDG_CACHE_HOME": str(base / "cache"), "SYSTEMROOT": os.environ.get("SYSTEMROOT", "")}
            run = subprocess.run([sys.executable, "-I", str(pyz), "rules", "scan-output", "--text", str(text)],
                                 cwd=base, env=env, capture_output=True, text=True)
            self.assertEqual(run.returncode, 1, run.stderr)
            self.assertNotIn("moonlight", run.stderr.lower())


if __name__ == "__main__":
    unittest.main()
