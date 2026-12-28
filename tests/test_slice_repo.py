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


def git(root, *args):
    subprocess.run(["git", "-C", str(root), "-c", "user.name=T", "-c", "user.email=t@example.invalid", *args],
                   check=True, capture_output=True)


class SliceRepo(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        self.repo, self.other, self.ws = self.base / "code", self.base / "elsewhere", self.base / "ws"
        for path in (self.repo, self.other, self.ws):
            path.mkdir()
            if path != self.ws:
                subprocess.run(["git", "init", "-q", str(path)], check=True)
        (self.repo / "notes.md").write_text("# Title\n\nBody\n", encoding="utf-8")
        (self.other / "notes.md").write_text("# Title\n\nBody\n", encoding="utf-8")
        for path in (self.repo, self.other):
            git(path, "add", "."); git(path, "commit", "-qm", "seed")
        (self.ws / "CONTEXT.toml").write_text(
            '[projects.p]\n[[sources]]\nid = "code"\nproject = "p"\npath = "../code"\n'
            '[[sources]]\nid = "loose"\nproject = "p"\npath = "../code/notes.md"\n', encoding="utf-8")
        self.env = {"PATH": os.environ["PATH"], "HOME": str(self.base), "USERPROFILE": str(self.base)}

    def slice(self, file, *extra, python=None, **kwargs):
        command = python or [sys.executable, str(ROOT / "tools/bin/wayslate")]
        run = subprocess.run([*command, "slice", str(file), "--json", "--workspace", str(self.ws), *extra],
                             capture_output=True, text=True, env=kwargs.pop("env", self.env), cwd=self.base)
        return run.returncode, json.loads(run.stdout) if run.stdout.strip() else {}

    def test_the_declared_repository_is_verified_and_reported(self):
        code, result = self.slice(self.repo / "notes.md", "--source", "code", "--commit", "HEAD")
        self.assertEqual(code, 0, result)
        self.assertEqual(result["repo"]["source"], "code")
        self.assertEqual(len(result["repo"]["commit"]), 40)
        code, result = self.slice(self.repo / "notes.md", "--source", "code")
        self.assertTrue(result["repo"]["clean"])

    def test_a_file_from_another_repository_is_rejected(self):
        code, result = self.slice(self.other / "notes.md", "--source", "code")
        self.assertEqual((code, result["error"]), (2, "SLICE_REPO_MISMATCH"))

    def test_unknown_sources_and_non_repository_roots_are_rejected(self):
        for source in ("missing", "loose"):
            code, result = self.slice(self.repo / "notes.md", "--source", source)
            self.assertEqual((code, result["error"]), (2, "SLICE_REPO_MISMATCH"), source)

    def test_a_file_that_differs_from_the_commit_is_rejected(self):
        (self.repo / "notes.md").write_text("# Title\n\nChanged\n", encoding="utf-8")
        code, result = self.slice(self.repo / "notes.md", "--source", "code", "--commit", "HEAD")
        self.assertEqual((code, result["error"]), (2, "SLICE_COMMIT_MISMATCH"))
        code, result = self.slice(self.repo / "notes.md", "--source", "code")
        self.assertFalse(result["repo"]["clean"])

    def test_commit_without_source_is_an_error_and_plain_slices_are_unchanged(self):
        code, result = self.slice(self.repo / "notes.md", "--commit", "HEAD")
        self.assertEqual(code, 2)
        code, result = self.slice(self.repo / "notes.md")
        self.assertEqual(code, 0)
        self.assertNotIn("repo", result)

    def test_crlf_on_disk_and_lf_in_the_commit_are_the_same_file(self):
        (self.repo / "notes.md").write_bytes(b"# Title\r\n\r\nBody\r\n")
        code, result = self.slice(self.repo / "notes.md", "--source", "code", "--commit", "HEAD")
        self.assertEqual(code, 0, result)

    def test_the_archive_verifies_without_an_installation(self):
        pyz = cached_zipapp(self.base / "wayslate.pyz")
        env = {"PATH": os.environ["PATH"], "HOME": str(self.base), "USERPROFILE": str(self.base), "XDG_CACHE_HOME": str(self.base / "cache")}
        code, result = self.slice(self.repo / "notes.md", "--source", "code", "--commit", "HEAD",
                                  python=[sys.executable, "-I", str(pyz)], env=env)
        self.assertEqual(code, 0, result)
        self.assertEqual(result["repo"]["source"], "code")


if __name__ == "__main__":
    unittest.main()
