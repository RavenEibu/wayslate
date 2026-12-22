import os
import re
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import context_lint  # noqa: E402
import manifest_check  # noqa: E402
from wayslate import start as start_cmd  # noqa: E402


class TestPrivacyHardening(unittest.TestCase):
    def test_context_lint_warns_on_local_user_paths_across_formats_and_ignores_urls_and_placeholders(self):
        should_warn = [
            ("unix-slash", "Unix path: /home/jdoe/secrets/file.txt\n"),
            ("unix-quoted", 'path = "/home/jdoe"\n'),
            ("mac-slash", "Mac path: /Users/maria/Documents/work\n"),
            ("win-backslash", "Win path: C:\\Users\\Carlos\\Desktop\\plan.md\n"),
            ("win-forwardslash", "Win forward: c:/users/Jdoe/docs\n"),
            ("win-json-escaped", '{"path": "C:\\\\Users\\\\Jane Doe\\\\project"}\n'),
            ("unicode-user", "Home: /home/josé/notes\n"),
        ]
        should_ignore = [
            ("synthetic-unix", "Synthetic: /home/alice/demo and /Users/user/project\n"),
            ("synthetic-win", "Synthetic: C:\\Users\\example\\repo\n"),
            ("url-home", "See https://home/news/latest for updates\n"),
            ("url-double-slash-users", "API: https://example.com//Users/docs\n"),
        ]
        for label, content in should_warn:
            with self.subTest(warn=label), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / "notes.md").write_text(content, encoding="utf-8")
                findings = context_lint.check_local_user_paths(root)
                self.assertEqual(len(findings), 1, f"expected 1 warning for {label}, got {findings}")
                self.assertEqual(findings[0]["level"], "WARN")
                self.assertEqual(findings[0]["code"], "LOCAL_USER_PATH")

        for label, content in should_ignore:
            with self.subTest(ignore=label), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / "notes.md").write_text(content, encoding="utf-8")
                findings = context_lint.check_local_user_paths(root)
                self.assertEqual(findings, [], f"unexpected warning for {label}: {findings}")

    def test_wayslate_check_surfaces_local_user_path_warnings_with_exit_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "AI_BOOTSTRAP.md").write_text(
                "# Bootstrap\n\nMODE = AUDIT\nEVIDENCE != AUTHORIZATION\nSee CONTEXT.toml.\n",
                encoding="utf-8",
            )
            (root / "README.md").write_text("# Demo\n", encoding="utf-8")
            (root / "context.md").write_text("Note: /home/jdoe/private/file.txt\n", encoding="utf-8")
            (root / "CONTEXT.toml").write_text(
                'version = 1\n\n[[projects]]\nid = "demo"\nlabel = "Demo"\nreadme = "README.md"\ncontext = "context.md"\n',
                encoding="utf-8",
            )
            env = dict(os.environ)
            env["PYTHONPATH"] = str(ROOT / "tools")
            proc = subprocess.run(
                [sys.executable, "-m", "wayslate", "check", str(root)],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn("WARN LOCAL_USER_PATH", proc.stdout)

    def test_link_code_source_omits_path_on_cross_drive_error_instead_of_leaking_absolute_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ctx = root / "app-context"
            ctx.mkdir()
            toml_path = ctx / "CONTEXT.toml"
            toml_path.write_text('version = 1\n\n[[projects]]\nid = "app"\nlabel = "App"\n', encoding="utf-8")
            with mock.patch("wayslate.start.os.path.relpath", side_effect=ValueError("different drives")):
                ok = start_cmd._link_code_source(ctx, "app", Path("/home/jdoe/code/app"))
            self.assertTrue(ok)
            text = toml_path.read_text(encoding="utf-8")
            self.assertNotIn("/home/jdoe", text)
            parsed = tomllib.loads(text)
            self.assertEqual(len(parsed["sources"]), 1)
            self.assertEqual(parsed["sources"][0]["repository"], "app")
            self.assertNotIn("path", parsed["sources"][0])

    def test_private_inventory_docs_are_absent(self):
        self.assertFalse((ROOT / "docs" / "batches").exists())
        self.assertFalse((ROOT / "docs" / "transfer-plan.md").exists())

    def test_learnings_have_no_private_provenance(self):
        text = (ROOT / "docs" / "learnings.md").read_text(encoding="utf-8")
        self.assertNotRegex(text, r"(?i)\borigin\b\W*:")
        self.assertNotRegex(text, r"\bhub-[a-z]")
        # No `repo:path` code span survives (names stay out of this public test on purpose).
        self.assertEqual(re.findall(r"`[\w./-]+:[^`\s]*[/.][^`\s]*`", text), [])
        rules = re.findall(r"^- \*\*[A-Z]{2}-\d+\*\* \*\*Rule:\*\* \S", text, re.M)
        self.assertGreaterEqual(len(rules), 107)
        self.assertEqual(len(re.findall(r"^  \*\*Why:\*\* \S", text, re.M)), len(rules))


class TestManifestCheckKitLeakDetectors(unittest.TestCase):
    INVENTORY_HEADER = "| Repository | Host | Visibility | Kind |\n|---|---|---|---|\n"

    def _check(self, markdown="# Clean\n", *, kit=True, manifest_extra="", path="docs/notes.md"):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "MANIFEST.toml").write_text("schema = 1\n" + manifest_extra, encoding="utf-8")
            if kit:
                (root / "tools" / "wayslate").mkdir(parents=True)
                (root / "tools" / "wayslate" / "__init__.py").write_text("", encoding="utf-8")
                (root / "pyproject.toml").write_text('[project]\nname = "wayslate"\n', encoding="utf-8")
            doc = root / path
            doc.parent.mkdir(parents=True, exist_ok=True)
            doc.write_text(markdown, encoding="utf-8")
            clean_env = {k: v for k, v in os.environ.items() if not k.startswith("WAYSLATE_PRIVATE_MARKERS")}
            with mock.patch.dict(os.environ, clean_env, clear=True):
                return manifest_check.check_root(root)

    def test_kit_rejects_private_inventory_rows(self):
        rows = [
            "| `example-notes` | GitHub | private | context | `README.md` | `CR-01` |",
            "| example-app | GitLab |private| code |",
            "| example-app | GitLab | `Private` | code |",
            "| example-app | GitLab | **private** |",
            "| example-app | GitLab | private",
            "example-app | GitLab | private | code",
            "| example-app | local | local / private | code |",
            "| example-app | GitHub | private (archived) | code |",
        ]
        for row in rows:
            with self.subTest(row=row):
                rc, output = self._check(self.INVENTORY_HEADER + row + "\n")
                self.assertEqual(rc, 1, output)
                self.assertIn("private repository inventory row: ", output)
                self.assertIn("notes.md:3", output)
                self.assertNotIn("example-", output)

    def test_kit_rejects_private_origin_lines(self):
        lines = [
            "  **Origin:** `example-notes:AI_BOOTSTRAP.md`",
            "  **Origin:** `docs/i18n.md`, `example-notes:decisions/ADR-001`",
            "  **Origin**: example-owner/example-notes:docs/<redacted-note>",
            "Origin: example-notes:README.md",
        ]
        for line in lines:
            with self.subTest(line=line):
                rc, output = self._check(f"- **Rule:** Synthetic.\n{line}\n")
                self.assertEqual(rc, 1, output)
                self.assertIn("private origin reference: ", output)
                self.assertIn("notes.md:2", output)
                self.assertNotIn("example-", output)

    def test_kit_allows_ordinary_mentions(self):
        rc, output = self._check(
            "Keep the private repository private.\n\n"
            "| Store | Boundary |\n|---|---|\n| Seat | Private |\n| Seat | Private state only |\n| `private-state` | adapter |\n\n"
            "**Origin:** `core/CORE_RULES.md`, docs/guide.md:42, https://example.com/spec\n"
        )
        self.assertEqual(rc, 0, output)

    def test_user_repository_with_its_own_manifest_is_not_subject_to_kit_detectors(self):
        markdown = self.INVENTORY_HEADER + "| example-app | GitHub | private | code |\n\n**Origin:** `example-app:README.md`\n"
        rc, output = self._check(markdown, kit=False)
        self.assertEqual(rc, 0, output)
        self.assertEqual(self._check(markdown)[0], 1)

    def test_manifest_itself_is_scanned(self):
        token = "ghp_" + "a" * 24
        rc, output = self._check(manifest_extra=f"# {token}\n")
        self.assertEqual(rc, 1, output)
        self.assertIn("private or secret marker: MANIFEST.toml:2", output)
        self.assertNotIn(token, output)

    def test_wayslate_checkout_is_detected_as_kit(self):
        self.assertTrue(manifest_check._is_wayslate_kit(ROOT))


if __name__ == "__main__":
    unittest.main()
