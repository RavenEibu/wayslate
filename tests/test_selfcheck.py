import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build_zipapp  # noqa: E402


class SelfCheck(unittest.TestCase):
    def test_the_archive_checks_itself_and_names_platform_python_and_commit(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder).resolve()
            pyz = build_zipapp.build_zipapp(base / "wayslate.pyz")
            env = {"PATH": os.environ["PATH"], "HOME": str(base), "USERPROFILE": str(base), "XDG_CACHE_HOME": str(base / "cache"),
                   "SYSTEMROOT": os.environ.get("SYSTEMROOT", "")}
            run = subprocess.run([sys.executable, "-I", str(pyz), "selfcheck", "--json"], cwd=base, env=env,
                                 capture_output=True, text=True)
            self.assertTrue(run.stdout.strip().startswith("{"), run.stdout[-800:] + run.stderr[-800:])
            report = json.loads(run.stdout)
            self.assertEqual(run.returncode, 0, json.dumps(report["checks"])[-1500:] + run.stderr[-800:])
            self.assertTrue(report["ok"])
            for part in (platform.system(), f"python={platform.python_version()}", "commit=n/a"):
                self.assertIn(part, report["header"])
            names = {c["name"] for c in report["checks"]}
            self.assertTrue({"start lite", "start full", "check full", "doctor full", "replay"} <= names)

    def test_suite_outside_a_checkout_says_so(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder).resolve()
            pyz = build_zipapp.build_zipapp(base / "wayslate.pyz")
            env = {"PATH": os.environ["PATH"], "HOME": str(base), "USERPROFILE": str(base), "XDG_CACHE_HOME": str(base / "cache"),
                   "SYSTEMROOT": os.environ.get("SYSTEMROOT", "")}
            run = subprocess.run([sys.executable, "-I", str(pyz), "selfcheck", "--suite"], cwd=base, env=env,
                                 capture_output=True, text=True)
            self.assertEqual(run.returncode, 1)
            self.assertIn("needs a checkout", run.stdout)

    def test_a_failing_check_is_reported_with_its_output(self):
        from tools.wayslate import selfcheck
        ok, tail = selfcheck._run([sys.executable, "-c", "import sys; print('boom'); sys.exit(3)"], dict(os.environ))
        self.assertFalse(ok)
        self.assertIn("boom", tail)


if __name__ == "__main__":
    unittest.main()
