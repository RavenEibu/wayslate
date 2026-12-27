"""Offline version checks must agree in the checkout and the standalone executable."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from tests._env import isolated_env

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import build_zipapp
from wayslate.release_policy import check_changelog, check_release


class ReleasePolicyTests(unittest.TestCase):
    def test_policy_is_reachable_from_all_entry_points(self):
        self.assertTrue((ROOT / "docs/releasing.md").is_file())
        for name in ("README.md", "CONTRIBUTING.md"):
            self.assertIn("](docs/releasing.md)", (ROOT / name).read_text(encoding="utf-8"))
        self.assertIn('href="https://github.com/RavenEibu/wayslate/blob/main/docs/releasing.md"',
                      (ROOT / "site/index.html").read_text(encoding="utf-8"))

    def test_increment_and_declaration(self):
        for version, kind in (("0.22.0", "MINOR"), ("0.21.1", "PATCH"), ("1.0.0", "MAJOR")):
            text = f"## {version}\n\nType: {kind}\n\nRelease notes\n\n## 0.21.0\n"
            self.assertEqual(check_changelog(text, version), [])
            for bad in ("", "Type: internal", "Tipo: MENOR", "Type: MINOR\nType: PATCH"):
                self.assertTrue(check_changelog(text.replace(f"Type: {kind}", bad), version))
            self.assertTrue(check_changelog(text.replace("Release notes", ""), version))
            self.assertTrue(check_changelog(text + text, version))
            self.assertTrue(check_changelog(text, "0.22.1"))
        for version, kind in (("0.23.0", "MINOR"), ("0.21.2", "PATCH"), ("0.21.1", "MINOR"),
                              ("0.22.0", "PATCH"), ("0.22.1", "MINOR"), ("0.21.0", "MAJOR")):
            text = f"## {version}\nType: {kind}\nNotes\n## 0.21.0\n"
            self.assertTrue(check_changelog(text, version), text)

    def test_portable_and_mutations(self):
        report = check_release(ROOT)
        self.assertTrue(report["ok"], report)
        with tempfile.TemporaryDirectory() as folder:
            tmp = Path(folder)
            source = tmp / "source"
            app = build_zipapp.build_zipapp(tmp / "wayslate.pyz")
            for rel in report["checked"]:
                target = source / rel
                target.parent.mkdir(exist_ok=True, parents=True)
                shutil.copyfile(ROOT / rel, target)
            def audit():
                return subprocess.run([sys.executable, "-I", str(app), "rollout", "--audit-release", str(source), "--json"],
                                      cwd=tmp, env=isolated_env(tmp), capture_output=True, text=True, timeout=45)
            result = audit()
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            self.assertEqual(json.loads(result.stdout)["version"], report["version"])
            for rel in report["checked"]:
                with self.subTest(rel=rel):
                    target = source / rel
                    original = target.read_text(encoding="utf-8")
                    target.write_text(original.replace(report["version"], "9.8.7"), encoding="utf-8")
                    self.assertFalse(check_release(source)["ok"])
                    target.write_text(original, encoding="utf-8")
            (source / "CHANGELOG.md").write_text("# Changelog\n", encoding="utf-8")
            result = audit()
            self.assertEqual(result.returncode, 1, result.stderr + result.stdout)
            self.assertIn("CHANGELOG.md", result.stdout)
