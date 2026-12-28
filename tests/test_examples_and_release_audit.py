"""Tests for runnable examples, reconciled templates, and the checkout release audit gate."""
from __future__ import annotations

import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import textwrap
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from tests._env import cached_zipapp, isolated_env

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "tools" / "bin" / "wayslate"
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools" / "dev"))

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
        dirs = sorted(p for p in examples_dir.iterdir() if p.is_dir() and p.name not in release_audit.EXAMPLE_SCRIPTS)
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
        cls.pyz = cached_zipapp(Path(cls._tmpdir.name) / "wayslate.pyz")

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
                "site/docs/about.html",
                "tools/bin/wayslate",
            ):
                dst = fake_repo / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(ROOT / rel, dst)
            shutil.copytree(
                ROOT / "tools" / "wayslate",
                fake_repo / "tools" / "wayslate",
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
            )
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

    def test_ceilings_hold_and_report_the_measured_sizes(self) -> None:
        res = release_audit.check_ceilings(ROOT)
        self.assertTrue(res["ok"], res)
        for name, maximum in (("floor.render()", 1_200), ("floor.lite_bootstrap()", 1_000),
                              ("Full Web prompt turn 1", 32_000), ("Lite Web prompt", 2_500)):
            self.assertGreater(res["measured"][name], 0, name)
            self.assertLessEqual(res["measured"][name], maximum, name)
        self.assertGreaterEqual(res["measured"]["SKILLS_INDEX.md descriptions"], 36)
        self.assertGreaterEqual(res["measured"][f"{release_audit.CATALOG_README} descriptions"], 1)

    def test_the_guides_state_the_limits_that_the_audit_enforces(self) -> None:
        full, lite = (f"{limit:,}" for limit in (release_audit.FULL_WEB_PROMPT_TURN_1_MAX_BYTES, release_audit.LITE_WEB_PROMPT_MAX_BYTES))
        for name in ("README.md", "docs/README.md", "docs/cli.md", "site/src/pages/quickstart.html", "site/src/pages/start-with-ai.html"):
            text = re.sub(r"<[^>]+>|\]\([^)]*\)", "", (ROOT / name).read_text(encoding="utf-8"))
            stated = re.findall(r"Lite Web prompt[^|\n]{0,60}?\btext,? (?:of )?(?:about|at most|under|never over|up to) ([\d,]+) bytes", text)
            with self.subTest(name):
                self.assertEqual(set(stated), {lite})
                self.assertIn(f"at most {full} bytes", text)

    def _ceiling_fixture(self, base: Path) -> Path:
        repo = base / "repo"
        for rel in ("START_WITH_AI.md", "SKILLS_INDEX.md", "core/CORE_RULES.md"):
            (repo / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / rel, repo / rel)
        ignore = shutil.ignore_patterns("__pycache__")
        shutil.copytree(ROOT / "tools" / "wayslate", repo / "tools" / "wayslate", ignore=ignore)
        shutil.copytree(ROOT / "modules", repo / "modules", ignore=ignore)
        self.assertTrue(release_audit.check_ceilings(repo)["ok"])
        return repo

    def test_ceilings_catch_every_kind_of_growth(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            repo = self._ceiling_fixture(Path(td))

            def errors_after(rel: str, old: str, new: str) -> str:
                path = repo / rel
                original = path.read_bytes()
                text = original.decode("utf-8")
                self.assertIn(old, text)
                path.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")
                try:
                    res = release_audit.check_ceilings(repo)
                finally:
                    path.write_bytes(original)
                self.assertFalse(res["ok"], rel)
                return "\n".join(res["errors"])

            rule = "Keep secrets and private data out."
            grown = errors_after("tools/wayslate/floor.py", rule, rule + " Padding." * 20)
            self.assertIn("floor.render() is", grown)
            self.assertIn("floor.lite_bootstrap() is", grown)
            self.assertIn("Full Web prompt turn 1 is",
                          errors_after("core/CORE_RULES.md", "\n", "\n" + "x" * 32_000 + "\n"))
            self.assertIn("Lite Web prompt is",
                          errors_after("START_WITH_AI.md", "AI_BOOTSTRAP:\n", "AI_BOOTSTRAP:\n" + "x" * 250 + "\n"))
            self.assertIn("the Full Web prompt opens",
                          errors_after("START_WITH_AI.md", "/core/CORE_RULES.md", "/core/PROACTIVE_LOOP.md"))

            row = re.search(r"^\| `diagnose` \| (.*) \|$", (repo / "SKILLS_INDEX.md").read_text(encoding="utf-8"), re.M)
            for cut in (row[1][:60] + "...", row[1][:60] + "\u2026", row[1][:60]):
                self.assertIn("description for diagnose", errors_after("SKILLS_INDEX.md", row[1], cut))
            self.assertIn("does not list diagnose", errors_after("SKILLS_INDEX.md", row[0] + "\n", ""))

            catalog = release_audit.CATALOG_README
            row = re.search(r"^\| `(wayslate/linux-ops-safety)` \| (.*) \|$", (repo / catalog).read_text(encoding="utf-8"), re.M)
            self.assertIn(f"description for {row[1]}", errors_after(catalog, row[2], row[2][:60]))
            self.assertIn(f"{catalog} does not list {row[1]}", errors_after(catalog, row[0] + "\n", ""))

    def test_examples_check_rejects_unexpected_warnings(self) -> None:
        def audit(name: str, line: str) -> list[str]:
            output = subprocess.CompletedProcess([], 0, f"WAYSLATE_CHECK=PASS (2 checks)\n  {line}\n", "")
            with tempfile.TemporaryDirectory() as td:
                for example in release_audit.EXPECTED_EXAMPLES:
                    (Path(td) / "examples" / example).mkdir(parents=True)
                clean = subprocess.CompletedProcess([], 0, "WAYSLATE_CHECK=PASS (2 checks)\n", "")
                with mock.patch.object(release_audit, "_run_subprocess",
                                       side_effect=lambda argv, **_: output if argv[-1].endswith(name) else clean):
                    return release_audit.check_examples(Path(td))["errors"]

        known = "WARN CRITICAL_MARKER_MISSING /x/AI_BOOTSTRAP.md: critical invariant missing: 'CONTEXT.toml'"
        self.assertEqual(audit("personal-gdrive", known), [])
        self.assertIn("examples/personal-lite is not clean", "".join(audit("personal-lite", known)))
        self.assertIn("examples/personal-gdrive is not clean", "".join(audit("personal-gdrive", "WARN BROKEN_LINK x")))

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
            self.assertEqual(len(report["checks"]), 7)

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
                ["version_parity", "packaging_leaks", "zipapp_smoke", "examples", "contracts", "site_and_manifest",
                 "ceilings"],
            )


class PagesWorkflowTests(unittest.TestCase):
    """The site pins raw links to the release tag, so Pages must wait for that tag."""

    def setUp(self) -> None:
        self.text = (ROOT / ".github/workflows/pages.yml").read_text(encoding="utf-8")

    def job(self, name: str) -> str:
        return re.search(rf"^  {name}:\n(.*?)(?=^  \S|\Z)", self.text, re.M | re.S)[1]

    def test_a_tag_publishes_from_main_and_a_missing_tag_skips_the_deploy(self) -> None:
        self.assertIn('tags: ["v*"]', self.text)
        self.assertIn("workflow_dispatch:", self.text)
        tag_job = self.job("publish-after-tag")
        self.assertIn("if: github.ref_type == 'tag'", tag_job)
        self.assertIn('gh workflow run pages.yml --ref "$DEFAULT_BRANCH"', tag_job)
        self.assertIn("actions: write", tag_job)
        self.assertIn("if: github.ref_type != 'tag'", self.job("build"))
        self.assertIn("if: needs.build.outputs.tag_exists == 'true'", self.job("deploy"))

    @unittest.skipUnless(os.name == "posix" and shutil.which("bash"), "the workflow step runs in bash")
    def test_guard_step_reads_the_tags_of_origin(self) -> None:
        step = re.search(r"^        id: release\n.*?^        run: \|\n(.*?)(?=^      - )", self.text, re.M | re.S)[1]
        script = textwrap.dedent(step)
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            env = isolated_env(base)
            shims = base / "bin"
            shims.mkdir()
            (shims / "python").symlink_to(sys.executable)
            env["PATH"] = f"{shims}{os.pathsep}{env['PATH']}"
            env["GITHUB_OUTPUT"] = str(base / "output")
            env["GIT_TERMINAL_PROMPT"] = "0"
            repo = base / "repo"
            origin = base / "origin.git"

            def git(*args: str) -> None:
                subprocess.run(["git", *args], cwd=repo, env=env, check=True, capture_output=True)

            def guard() -> tuple[int, str, str]:
                (base / "output").write_text("", encoding="utf-8")
                # GitHub runs `shell: bash` steps with these options.
                res = subprocess.run(["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", script], cwd=repo,
                                     env=env, capture_output=True, text=True, encoding="utf-8")
                return res.returncode, (base / "output").read_text(encoding="utf-8").strip(), res.stdout

            repo.mkdir()
            subprocess.run(["git", "init", "-q", "--bare", str(origin)], env=env, check=True)
            git("init", "-q")
            git("remote", "add", "origin", str(origin))
            (repo / "pyproject.toml").write_text('[project]\nversion = "7.8.9"\n', encoding="utf-8")
            git("add", ".")
            git("-c", "user.name=Sam", "-c", "user.email=sam@example.invalid", "commit", "-qm", "start")
            git("tag", "v7.8.9")  # a local tag is not enough
            git("tag", "v7.8.90")
            git("push", "-q", "origin", "v7.8.90")

            code, output, log = guard()
            self.assertEqual((code, output), (0, "tag_exists=false"))
            self.assertIn("::warning::Tag v7.8.9 does not exist yet; skipping Pages deploy", log)

            git("push", "-q", "origin", "v7.8.9")
            self.assertEqual(guard()[:2], (0, "tag_exists=true"))

            git("remote", "set-url", "origin", str(base / "gone.git"))
            code, output, log = guard()
            self.assertEqual((code, output), (1, ""))
            self.assertIn("::error::Could not read the tags of origin", log)


if __name__ == "__main__":
    unittest.main()
