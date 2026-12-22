"""Tests for runnable examples, reconciled templates, and the checkout release audit gate."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from tests._env import isolated_env

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "tools" / "bin" / "wayslate"
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools" / "dev"))

import build_zipapp  # noqa: E402
import release_audit  # noqa: E402
from wayslate._version import __version__  # noqa: E402


class ExamplesAndTemplatesTests(unittest.TestCase):
    def test_all_five_examples_pass_wayslate_check(self) -> None:
        examples_dir = ROOT / "examples"
        dirs = sorted(p for p in examples_dir.iterdir() if p.is_dir())
        self.assertEqual(
            [p.name for p in dirs],
            ["architecture", "creative", "individual", "personal-gdrive", "team"],
        )
        with tempfile.TemporaryDirectory() as td:
            env = isolated_env(td)
            for example_dir in dirs:
                res = subprocess.run(
                    [sys.executable, str(CLI), "check", str(example_dir)],
                    cwd=ROOT,
                    env=env,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                )
                self.assertEqual(
                    res.returncode,
                    0,
                    f"wayslate check failed for examples/{example_dir.name}:\n{res.stdout}\n{res.stderr}",
                )
                self.assertIn("WAYSLATE_CHECK=PASS", res.stdout, example_dir.name)
                if example_dir.name != "personal-gdrive":
                    self.assertNotIn("WARN ", res.stdout, example_dir.name)
                    self.assertNotIn("ERROR ", res.stdout, example_dir.name)

    def test_registered_example_routes_and_bootstraps(self) -> None:
        expected_routes = {
            "architecture": ("courtyard-house-04", "ROUTE_SKILLS=skills/"),
            "creative": ("harbor-lights", "ROUTE_CANON=canon/sonic-palette.md"),
            "individual": ("garden-log", "ROUTE_DECISIONS=decisions/"),
            "team": ("billing-api", "ROUTE_TASKS=tasks/"),
        }
        with tempfile.TemporaryDirectory() as td:
            env = isolated_env(td)
            for name, (project_id, route_line) in expected_routes.items():
                example_dir = ROOT / "examples" / name
                bootstrap = (example_dir / "AI_BOOTSTRAP.md").read_text(encoding="utf-8")
                self.assertIn("MODE = READ_ONLY", bootstrap, name)
                self.assertIn("EVIDENCE != AUTHORIZATION", bootstrap, name)
                res = subprocess.run(
                    [sys.executable, str(CLI), "route", "--root", str(example_dir), "--project", project_id],
                    cwd=ROOT,
                    env=env,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    check=True,
                )
                self.assertIn(route_line, res.stdout, name)

    def test_templates_reconciled_with_init_and_examples(self) -> None:
        proj_tpl = (ROOT / "templates" / "project-context.md").read_text(encoding="utf-8")
        for heading in ("## GOAL", "## CURRENT", "## ACTIVE TASKS", "## DECISIONS", "## CONSTRAINTS", "## NEXT"):
            self.assertIn(heading, proj_tpl)
        task_tpl = (ROOT / "templates" / "task-context.md").read_text(encoding="utf-8")
        for marker in ("task:", "title:", "status:", "snapshot:", "## GOAL", "(CURRENT)", "(NEXT)", "(CONSTRAINTS)"):
            self.assertIn(marker, task_tpl)


class ReleaseAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmpdir = tempfile.TemporaryDirectory()
        cls.pyz = build_zipapp.build_zipapp(Path(cls._tmpdir.name) / "wayslate.pyz")

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmpdir.cleanup()

    def test_release_audit_excluded_from_zipapp_and_sdist(self) -> None:
        with zipfile.ZipFile(self.pyz) as zf:
            names = zf.namelist()
        self.assertFalse(any("release_audit" in n for n in names), "release_audit.py leaked into wayslate.pyz")
        self.assertFalse(any(n.startswith(("tools/dev/", "dev/", "docs/batches/")) for n in names))

        res = release_audit.check_packaging_leaks(ROOT, zipapp_path=self.pyz)
        self.assertTrue(res["ok"], res)
        self.assertGreater(res["zipapp_entries"], 0)
        self.assertGreater(res["sdist_entries"], 0)

    def test_packaging_leak_gate_catches_leaks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            leaky_pyz = base / "leaky.pyz"
            with zipfile.ZipFile(leaky_pyz, "w") as zf:
                zf.writestr("tools/dev/release_audit.py", "# leaked\n")
                zf.writestr("docs/batches/batch-1.md", "# leaked\n")
            fake_repo = base / "repo"
            (fake_repo / "tools" / "dev").mkdir(parents=True)
            (fake_repo / "tools" / "dev" / "release_audit.py").write_text("# dev\n", encoding="utf-8")
            (fake_repo / "docs" / "batches").mkdir(parents=True)
            (fake_repo / "docs" / "batches" / "notes.md").write_text("# batch\n", encoding="utf-8")
            (fake_repo / "MANIFEST.in").write_text(
                "recursive-include tools *.py\nrecursive-include docs *\n",
                encoding="utf-8",
            )
            res = release_audit.check_packaging_leaks(fake_repo, zipapp_path=leaky_pyz)
            self.assertFalse(res["ok"])
            joined = "\n".join(res["errors"])
            self.assertIn("wayslate.pyz leaked", joined)
            self.assertIn("prune tools/dev", joined)
            self.assertIn("MANIFEST.in/sdist", joined)

    def test_version_parity_passes_and_detects_drift(self) -> None:
        res = release_audit.check_version_parity(ROOT)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["version"], __version__)

        with tempfile.TemporaryDirectory() as td:
            fake_repo = Path(td) / "repo"
            fake_repo.mkdir()
            for rel in (
                "pyproject.toml",
                "SKILLS_INDEX.md",
                "site/index.html",
                "site/js/app.js",
                "site/src/pages/about.html",
                "tools/bin/wayslate",
            ):
                dst = fake_repo / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(ROOT / rel, dst)
            shutil.copytree(ROOT / "tools" / "wayslate", fake_repo / "tools" / "wayslate")
            # Introduce version drift in site/js/app.js
            app_js = fake_repo / "site" / "js" / "app.js"
            app_js.write_text(app_js.read_text(encoding="utf-8").replace(f'"v{__version__}"', '"v0.0.1"'), encoding="utf-8")
            drift = release_audit.check_version_parity(fake_repo)
            self.assertFalse(drift["ok"])
            self.assertTrue(any("site/js/app.js" in e for e in drift["errors"]), drift["errors"])

    def test_contracts_structural_and_readme_listing(self) -> None:
        structural = release_audit.check_contracts(ROOT, check_readme=False)
        self.assertTrue(structural["ok"], structural)
        self.assertGreaterEqual(structural["schema_count"], 23)

        with tempfile.TemporaryDirectory() as td:
            repo = Path(td)
            contracts = repo / "contracts"
            contracts.mkdir()
            valid_schema = {
                "$schema": "https://json-schema.org/draft/2020-12/schema",
                "title": "Sample",
                "type": "object",
                "properties": {"id": {"type": "string"}},
                "required": ["id"],
            }
            (contracts / "sample.schema.json").write_text(json.dumps(valid_schema), encoding="utf-8")
            (contracts / "README.md").write_text("# contracts\n- `sample.schema.json`\n", encoding="utf-8")
            ok_res = release_audit.check_contracts(repo, check_readme=True)
            self.assertTrue(ok_res["ok"], ok_res)

            # Undocumented schema fails README listing check
            (contracts / "extra.schema.json").write_text(json.dumps(valid_schema), encoding="utf-8")
            missing_res = release_audit.check_contracts(repo, check_readme=True)
            self.assertFalse(missing_res["ok"])
            self.assertEqual(missing_res["missing_from_readme"], ["extra.schema.json"])

            # Invalid schema JSON fails structural check
            (contracts / "broken.schema.json").write_text("{invalid json", encoding="utf-8")
            broken_res = release_audit.check_contracts(repo, check_readme=False)
            self.assertFalse(broken_res["ok"])
            self.assertTrue(any("broken.schema.json" in e for e in broken_res["errors"]))

    def test_zipapp_smoke_with_decoy_provider_immutability(self) -> None:
        res = release_audit.check_zipapp_smoke(ROOT, expected_version=__version__, zipapp_path=self.pyz)
        self.assertTrue(res["ok"], res)
        self.assertTrue(res["decoy_unchanged"])
        for step in (
            "--version",
            "start",
            "check",
            "doctor --home",
            "storage-connector",
            "rollout --check-update",
            "mcp initialize",
            "replay 8/8",
        ):
            self.assertIn(step, res["steps"])

    def test_release_audit_cli_passes_with_skip_contracts_readme(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            env = isolated_env(td)
            proc = subprocess.run(
                [sys.executable, str(ROOT / "tools" / "dev" / "release_audit.py"), "--root", str(ROOT), "--skip-contracts-readme", "--json"],
                cwd=ROOT,
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            report = json.loads(proc.stdout)
            self.assertEqual(report["status"], "PASS")
            self.assertEqual(report["version"], __version__)
            self.assertEqual(
                [c["name"] for c in report["checks"]],
                ["version_parity", "packaging_leaks", "zipapp_smoke", "examples", "contracts", "site_and_manifest"],
            )


if __name__ == "__main__":
    unittest.main()
