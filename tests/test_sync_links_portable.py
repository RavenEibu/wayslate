import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from tests._env import cached_zipapp  # noqa: E402


class Portable(unittest.TestCase):
    def test_the_archive_writes_through_a_linked_rules_file_when_asked(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder).resolve()
            pyz = cached_zipapp(base / "wayslate.pyz")
            account = base / "account"
            (account / ".claude").mkdir(parents=True)
            source = base / "dotfiles" / "CLAUDE.md"
            source.parent.mkdir()
            source.write_text("# Dotfiles\n", encoding="utf-8")
            try:
                (account / ".claude" / "CLAUDE.md").symlink_to(source)
            except (OSError, NotImplementedError) as error:
                self.skipTest(f"symlinks unavailable: {error}")
            env = {"PATH": "/nonexistent", "HOME": str(account), "USERPROFILE": str(account),
                   "WAYSLATE_HOME": str(base / "home"), "XDG_CACHE_HOME": str(base / "cache"),
                   "SYSTEMROOT": os.environ.get("SYSTEMROOT", "")}

            def run(*argv):
                return subprocess.run([sys.executable, "-I", str(pyz), *argv], cwd=base, env=env,
                                      capture_output=True, text=True, input="")

            self.assertEqual(run("init-home", "--no-seed").returncode, 0)
            self.assertEqual(run("rules", "add", "Prefer short answers", "--global", "--yes").returncode, 0)
            skipped = run("sync", "--rules")
            self.assertIn("symbolic link", skipped.stderr)
            self.assertEqual(source.read_text(encoding="utf-8"), "# Dotfiles\n")
            done = run("sync", "--rules", "--follow-links")
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertIn("Prefer short answers", source.read_text(encoding="utf-8"))
            self.assertTrue((account / ".claude" / "CLAUDE.md").is_symlink())


if __name__ == "__main__":
    unittest.main()
