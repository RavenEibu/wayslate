"""Tests for runnable examples, reconciled templates, and the checkout release audit gate."""
from __future__ import annotations

import importlib.util
import io
import json
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from tests._env import isolated_env

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "tools" / "bin" / "wayslate"
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools" / "dev"))

import build_zipapp  # noqa: E402
import release_audit  # noqa: E402
from wayslate._version import __version__  # noqa: E402


def _has_setuptools_build_meta() -> bool:
    try:
        return importlib.util.find_spec("setuptools.build_meta") is not None
    except ModuleNotFoundError:
        return False


class ExamplesAndTemplatesTests(unittest.TestCase):
    def test_all_examples_pass_wayslate_check(self) -> None:
        examples_dir = ROOT / "examples"
        dirs = sorted(p for p in examples_dir.iterdir() if p.is_dir())
        self.assertEqual(
            [p.name for p in dirs],
            ["architecture", "creative", "individual", "personal-gdrive", "personal-lite", "team"],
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
        self.assertIn("`tasks/`", proj_tpl)
        self.assertNotIn("`Tasks/`", proj_tpl)
        task_tpl = (ROOT / "templates" / "task-context.md").read_text(encoding="utf-8")
        for marker in ("task:", "title:", "status:", "snapshot:", "## GOAL", "(CURRENT)", "(NEXT)", "(CONSTRAINTS)"):
            self.assertIn(marker, task_tpl)

    def test_historical_about_redirect_keys_preserved(self) -> None:
        about_html = (ROOT / "site" / "docs" / "about.html").read_text(encoding="utf-8")
        self.assertIn('id="sec-team-safeguards-in-0-17-0"', about_html)
        docs_data = (ROOT / "site" / "js" / "docs-data.js").read_text(encoding="utf-8")
        self.assertIn('"about/team-safeguards-in-0-17-0": "about.html#sec-team-safeguards-in-0-17-0"', docs_data)
        self.assertIn('"sec-team-safeguards-in-0-17-0": "about.html#sec-team-safeguards-in-0-17-0"', docs_data)


class ReleaseAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmpdir = tempfile.TemporaryDirectory()
        cls.pyz = build_zipapp.build_zipapp(Path(cls._tmpdir.name) / "wayslate.pyz")

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmpdir.cleanup()

    def test_forbidden_path_matching_precision(self) -> None:
        self.assertFalse(release_audit.is_forbidden_packaged_path("modules/skills-learning/catalog/foo/dev/SKILL.md"))
        self.assertFalse(release_audit.is_forbidden_packaged_path("share/wayslate/modules/skills-learning/catalog/foo/dev/SKILL.md"))
        self.assertTrue(release_audit.is_forbidden_packaged_path("dev/release_audit.py"))
        self.assertTrue(release_audit.is_forbidden_packaged_path("tools/dev/release_audit.py"))
        self.assertTrue(release_audit.is_forbidden_packaged_path("share/wayslate/tools/dev/helper.py"))
        self.assertTrue(release_audit.is_forbidden_packaged_path("docs/batches/wave7.md"))
        self.assertTrue(release_audit.is_forbidden_packaged_path("share/wayslate/docs/batches/wave7.md"))

    def test_release_audit_excluded_from_zipapp_sdist_and_real_dist(self) -> None:
        with zipfile.ZipFile(self.pyz) as zf:
            names = zf.namelist()
        self.assertFalse(any("release_audit" in n for n in names), "release_audit.py leaked into wayslate.pyz")
        self.assertFalse(any(n.startswith(("tools/dev/", "dev/", "docs/batches/")) for n in names))

        has_setuptools = _has_setuptools_build_meta()
        res = release_audit.check_packaging_leaks(ROOT, zipapp_path=self.pyz, strict_dist=has_setuptools)
        self.assertTrue(res["ok"], res)
        self.assertGreater(res["zipapp_entries"], 0)
        self.assertGreater(res["sdist_entries"], 0)
        if has_setuptools:
            self.assertEqual(res["dist_status"], "OK")
            self.assertGreater(res["wheel_entries"], 0)
            self.assertGreater(res["sdist_archive_entries"], 0)
        else:
            self.assertEqual(res["dist_status"], "SKIPPED")

    def test_packaging_leak_gate_catches_leaks_in_zipapp_wheel_sdist_and_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            leaky_pyz = base / "leaky.pyz"
            with zipfile.ZipFile(leaky_pyz, "w") as zf:
                zf.writestr("tools/dev/release_audit.py", "# leaked\n")
                zf.writestr("docs/batches/batch-1.md", "# leaked\n")

            leaky_dist = base / "dist"
            leaky_dist.mkdir()
            with zipfile.ZipFile(leaky_dist / "wayslate-0.18.0-py3-none-any.whl", "w") as whl:
                whl.writestr("wayslate/__init__.py", "")
                whl.writestr("share/wayslate/tools/dev/release_audit.py", "# leaked\n")
                whl.writestr("share/wayslate/docs/batches/plan.md", "# leaked\n")
            with tarfile.open(leaky_dist / "wayslate-0.18.0.tar.gz", "w:gz") as tf:
                for member_name in (
                    "wayslate-0.18.0/pyproject.toml",
                    "wayslate-0.18.0/tools/dev/release_audit.py",
                    "wayslate-0.18.0/docs/batches/plan.md",
                ):
                    payload = b"data\n"
                    info = tarfile.TarInfo(name=member_name)
                    info.size = len(payload)
                    tf.addfile(info, io.BytesIO(payload))

            dist_res = release_audit.inspect_dist_archives(leaky_dist)
            self.assertFalse(dist_res["ok"])
            dist_joined = "\n".join(dist_res["errors"])
            self.assertIn("wayslate-0.18.0-py3-none-any.whl leaked", dist_joined)
            self.assertIn("wayslate-0.18.0.tar.gz leaked", dist_joined)

            fake_repo = base / "repo"
            (fake_repo / "tools" / "dev").mkdir(parents=True)
            (fake_repo / "tools" / "dev" / "release_audit.py").write_text("# dev\n", encoding="utf-8")
            (fake_repo / "docs" / "batches").mkdir(parents=True)
            (fake_repo / "docs" / "batches" / "notes.md").write_text("# batch\n", encoding="utf-8")
            (fake_repo / "MANIFEST.in").write_text(
                "recursive-include tools *.py\nrecursive-include docs *\n",
                encoding="utf-8",
            )
            res = release_audit.check_packaging_leaks(fake_repo, zipapp_path=leaky_pyz, dist_dir=leaky_dist)
            self.assertFalse(res["ok"])
            joined = "\n".join(res["errors"])
            self.assertIn("wayslate.pyz leaked", joined)
            self.assertIn("prune tools/dev", joined)
            self.assertIn("MANIFEST.in/sdist", joined)
            self.assertIn(".whl leaked", joined)
            self.assertIn(".tar.gz leaked", joined)

    def test_strict_dist_fails_when_build_skipped(self) -> None:
        with mock.patch.object(
            release_audit.importlib.util,
            "find_spec",
            side_effect=ModuleNotFoundError("No module named 'setuptools'"),
        ):
            with tempfile.TemporaryDirectory() as td:
                status, detail = release_audit.build_dist_archives(ROOT, Path(td) / "dist")
            self.assertEqual(status, "SKIPPED")
            self.assertIn("setuptools.build_meta", detail)

        with mock.patch.object(release_audit, "build_dist_archives", return_value=("SKIPPED", "no setuptools")):
            non_strict = release_audit.check_packaging_leaks(ROOT, zipapp_path=self.pyz, strict_dist=False)
            self.assertTrue(non_strict["ok"], non_strict)
            self.assertEqual(non_strict["dist_status"], "SKIPPED")

            strict = release_audit.check_packaging_leaks(ROOT, zipapp_path=self.pyz, strict_dist=True)
            self.assertFalse(strict["ok"])
            self.assertEqual(strict["dist_status"], "SKIPPED")
            self.assertTrue(any("--strict-dist" in e for e in strict["errors"]), strict["errors"])

    def test_version_parity_passes_and_detects_drift(self) -> None:
        res = release_audit.check_version_parity(ROOT)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["version"], __version__)
        for surface in ("README.md", "START_WITH_AI.md", "CHANGELOG.md", "SKILLS_INDEX.md"):
            self.assertIn(surface, res["checked"])

        with tempfile.TemporaryDirectory() as td:
            fake_repo = Path(td) / "repo"
            fake_repo.mkdir()
            for rel in (
                "pyproject.toml",
                "README.md",
                "START_WITH_AI.md",
                "CHANGELOG.md",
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
            # Introduce version drift in site/js/app.js, START_WITH_AI.md, and CHANGELOG.md
            app_js = fake_repo / "site" / "js" / "app.js"
            app_js.write_text(app_js.read_text(encoding="utf-8").replace(f'"v{__version__}"', '"v0.0.1"'), encoding="utf-8")
            start_ai = fake_repo / "START_WITH_AI.md"
            start_ai.write_text(start_ai.read_text(encoding="utf-8").replace(f"/v{__version__}/", "/v0.0.1/"), encoding="utf-8")
            changelog = fake_repo / "CHANGELOG.md"
            changelog.write_text("# Changelog\n\n## 0.0.1\n", encoding="utf-8")
            drift = release_audit.check_version_parity(fake_repo)
            self.assertFalse(drift["ok"])
            joined = "\n".join(drift["errors"])
            self.assertIn("site/js/app.js", joined)
            self.assertIn("START_WITH_AI.md", joined)
            self.assertIn("CHANGELOG.md", joined)

    def test_contracts_structural_validator_reporting_and_readme_listing(self) -> None:
        structural = release_audit.check_contracts(ROOT, check_readme=False)
        self.assertTrue(structural["ok"], structural)
        self.assertGreaterEqual(structural["schema_count"], 23)
        self.assertIn(structural["validator"], ("jsonschema", "stdlib-structural"))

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

            (contracts / "extra.schema.json").write_text(json.dumps(valid_schema), encoding="utf-8")
            missing_res = release_audit.check_contracts(repo, check_readme=True)
            self.assertFalse(missing_res["ok"])
            self.assertEqual(missing_res["missing_from_readme"], ["extra.schema.json"])

            (contracts / "broken.schema.json").write_text("{invalid json", encoding="utf-8")
            broken_res = release_audit.check_contracts(repo, check_readme=False)
            self.assertFalse(broken_res["ok"])
            self.assertTrue(any("broken.schema.json" in e for e in broken_res["errors"]))

    def test_zipapp_smoke_with_whole_account_immutability_and_negative_mutation(self) -> None:
        res = release_audit.check_zipapp_smoke(ROOT, expected_version=__version__, zipapp_path=self.pyz)
        self.assertTrue(res["ok"], res)
        self.assertTrue(res["decoy_unchanged"])
        for step in (
            "--version",
            "start",
            "check",
            "doctor --home",
            "start --no-sync (providers enabled)",
            "storage-connector",
            "rollout --check-update",
            "mcp initialize",
            "replay 8/8",
        ):
            self.assertIn(step, res["steps"])

        # Negative test: unexpected write inside account/ is detected while zipapp cache is allowed
        before = {".claude/CLAUDE.md": ("file", "aaa")}
        after_ok = {
            ".claude/CLAUDE.md": ("file", "aaa"),
            ".cache": ("dir", ""),
            ".cache/wayslate-zipapp": ("dir", ""),
            ".cache/wayslate-zipapp/kit-1/README.md": ("file", "bbb"),
        }
        self.assertEqual(release_audit.unexpected_account_changes(before, after_ok), [])

        after_bad = dict(after_ok)
        after_bad[".claude/skills/synced-skill"] = ("symlink", "/tmp/home/skills/synced-skill")
        after_bad[".claude/CLAUDE.md"] = ("file", "tampered")
        violations = release_audit.unexpected_account_changes(before, after_bad)
        self.assertIn("added:.claude/skills/synced-skill", violations)
        self.assertIn("modified:.claude/CLAUDE.md", violations)

    def test_structured_error_handling_no_unhandled_tracebacks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            bad_repo = Path(td) / "bad-repo"
            bad_repo.mkdir()
            (bad_repo / "pyproject.toml").write_text("[project]\nname = 'wayslate'\n", encoding="utf-8")
            (bad_repo / "tools" / "wayslate").mkdir(parents=True)
            (bad_repo / "tools" / "wayslate" / "_version.py").write_text("def broken(:\n", encoding="utf-8")
            corrupt_pyz = Path(td) / "corrupt.pyz"
            corrupt_pyz.write_text("not a zip archive", encoding="utf-8")

            pack_res = release_audit.check_packaging_leaks(bad_repo, zipapp_path=corrupt_pyz, dist_dir=bad_repo / "nope")
            self.assertFalse(pack_res["ok"])
            self.assertTrue(any("BadZipFile" in e for e in pack_res["errors"]), pack_res["errors"])

            env = isolated_env(Path(td) / "env")
            proc = subprocess.run(
                [sys.executable, str(ROOT / "tools" / "dev" / "release_audit.py"), "--root", str(bad_repo), "--json"],
                cwd=ROOT,
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(proc.returncode, 1)
            self.assertNotIn("Traceback (most recent call last)", proc.stderr)
            report = json.loads(proc.stdout)
            self.assertEqual(report["status"], "FAIL")
            self.assertEqual(len(report["checks"]), 6)

    def test_release_audit_cli_passes_with_skip_contracts_readme(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            env = isolated_env(td)
            cmd = [
                sys.executable,
                str(ROOT / "tools" / "dev" / "release_audit.py"),
                "--root",
                str(ROOT),
                "--skip-contracts-readme",
                "--json",
            ]
            if _has_setuptools_build_meta():
                cmd.insert(-1, "--strict-dist")
            proc = subprocess.run(
                cmd,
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
