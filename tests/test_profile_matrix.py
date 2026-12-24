"""The same behavior in all four cells: Lite or Full, installed or portable."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from tests._matrix import CELLS, Cell

CARDS = '[[card]]\nid = "commit-review"\ntopics = ["commit"]\ntext = "Run the tests and read the diff first."\n'
CONTROLS = '[controls]\ndeny_terms = ["moonlight project"]\nscan_output = true\n'
POLICY = ('[commit_format]\ncommit = "{type}: {summary}"\nbranch = "{type}/{summary}"\n[commit_format.fields.type]\none_of = ["feat", "fix"]\n'
          '[commit_format.fields.summary]\nkind = "text"\ncase = "lower"\nno_period = true\n')


def each_cell(test):
    """Run one test body in every cell, naming the cell when it fails."""
    def wrapper(self):
        for size, distribution in CELLS:
            with self.subTest(size=size, distribution=distribution), tempfile.TemporaryDirectory() as folder:
                test(self, Cell(size, distribution, folder).start())
    return wrapper


class Matrix(unittest.TestCase):
    @each_cell
    def test_workspace_is_started_checked_and_diagnosed(self, cell):
        size = (cell.workspace / "AI_BOOTSTRAP.md").stat().st_size
        self.assertEqual(size <= 1000, cell.size == "lite", size)
        self.assertEqual(cell.run("check", str(cell.workspace)).returncode, 0)
        self.assertEqual(cell.run("doctor", str(cell.workspace)).returncode, 0)
        state = next(p for p in cell.workspace.iterdir() if p.name.lower() == "context.md")
        state.write_text(state.read_text(encoding="utf-8") * 2, encoding="utf-8")
        doubled = cell.run("check", str(cell.workspace))
        self.assertEqual(doubled.returncode, 0, doubled.stderr)
        for code in ("CONTEXT_FRONTMATTER_DUPLICATE", "CONTEXT_HEADING_DUPLICATE"):
            self.assertIn(f"WARN {code}", doubled.stdout)

    @each_cell
    def test_rules_cards_reload_and_controls(self, cell):
        cell.write("home/rules/cards.toml", CARDS)
        cell.write("home/rules/controls.toml", CONTROLS)
        cell.write("home/rules/user.md", "- Prefer plain words.\n")
        hit = cell.run("rules", "card", "--query", "ready to commit")
        self.assertIn("[commit-review]", hit.stdout)
        self.assertEqual(cell.run("rules", "card", "--query", "hello").stdout, "")
        reload = cell.run("rules", "reload", "--event", "compact", "--limit", "3000", "--workspace", str(cell.workspace))
        self.assertEqual(reload.returncode, 0, reload.stderr)
        self.assertIn("## Core rules", reload.stdout)
        self.assertLessEqual(len(reload.stdout.encode()), 3001)
        shown = cell.json("rules", "controls")
        self.assertTrue(shown["scan_output"])
        self.assertEqual(len(shown["deny_terms"]), 1)

    @each_cell
    def test_a_forbidden_term_is_caught_in_a_draft_and_in_text_without_being_shown(self, cell):
        cell.write("home/rules/controls.toml", CONTROLS)
        for argv in (("rules", "review-draft"), ("rules", "scan-output", "--text", "-")):
            result = cell.run(*argv, stdin="notes on the Moonlight Project\n")
            self.assertEqual(result.returncode, 1, (argv, result.stderr))
            self.assertNotIn("moonlight", (result.stdout + result.stderr).lower())
        self.assertEqual(cell.run("rules", "review-draft", stdin="nothing to see\n").returncode, 0)
        (cell.home / "rules" / "controls.toml").unlink()  # the built-in list needs no setup
        card = cell.run("rules", "scan-output", "--text", "-", stdin="paid with 4" + "1" * 15 + "\n")
        self.assertEqual(card.returncode, 1, card.stderr)
        self.assertRegex(card.stderr, r"message line 1 \[payment-card:[0-9a-f]{8}\]")

    @each_cell
    def test_a_request_with_no_project_gets_the_documented_command(self, cell):
        result = cell.run("route", "--root", str(cell.workspace), "--query", "is everything ok")
        self.assertIn("Try: wayslate check", result.stderr)

    @each_cell
    def test_commit_format_rejects_and_suggests(self, cell):
        policy = cell.write("policy.toml", POLICY)
        bad, good = cell.write("bad.txt", "Add parser.\n"), cell.write("good.txt", "feat: add parser\n")
        rejected = cell.run("gate", "message", str(bad), "--policy", str(policy), "--branch", "feat/add-parser")
        self.assertNotEqual(rejected.returncode, 0)
        self.assertIn("Suggested subject: feat: add parser", rejected.stderr)
        self.assertEqual(cell.run("gate", "message", str(good), "--policy", str(policy)).returncode, 0)
        footer = cell.write("footer.txt", "feat: add parser\n\n\U0001F916 Generated with [a tool](https://example.invalid)\n")
        self.assertNotEqual(cell.run("gate", "message", str(footer), "--policy", str(policy)).returncode, 0)

    @each_cell
    def test_hooks_are_written_for_the_launcher_this_cell_uses(self, cell):
        config = cell.base / "client.json"
        done = cell.run("hooks", "install", "--client", "claude", "--config", str(config), "--root",
                        str(cell.base), "--state", str(cell.base), "--dry-run")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual("wayslate.pyz hooks run" in done.stdout, cell.distribution == "portable", done.stdout)
        self.assertIn("hooks run tool-guard", done.stdout)
        self.assertFalse(config.exists())

    @each_cell
    def test_a_slice_proves_which_repository_it_came_from(self, cell):
        repo = cell.base / "code"
        repo.mkdir()
        subprocess.run(["git", "init", "-q", str(repo)], check=True, env=cell.env)
        (repo / "notes.md").write_text("# Title\n\nBody\n", encoding="utf-8")
        for args in (["add", "."], ["-c", "user.name=T", "-c", "user.email=t@example.invalid", "commit", "-qm", "seed"]):
            subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, env=cell.env)
        (cell.workspace / "CONTEXT.toml").write_text(
            (cell.workspace / "CONTEXT.toml").read_text(encoding="utf-8") +
            '\n[[sources]]\nid = "code"\nproject = "p"\npath = "../code"\n', encoding="utf-8")
        shown = cell.json("slice", str(repo / "notes.md"), "--json", "--workspace", str(cell.workspace),
                          "--source", "code", "--commit", "HEAD")
        self.assertEqual(shown["repo"]["source"], "code")

    @each_cell
    def test_protected_repository_needs_a_receipt(self, cell):
        repo, state = cell.base / "product", cell.base / "state"
        for folder in (repo, state):
            folder.mkdir()
        subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True, env=cell.env)
        subprocess.run(["git", "-C", str(repo), "-c", "user.name=T", "-c", "user.email=t@example.invalid", "commit",
                        "-q", "--allow-empty", "-m", "seed"], check=True, env=cell.env, capture_output=True)
        event = json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(repo / "a.txt")}})
        denied = cell.run("gate", "guard", "--root", str(cell.base), "--state", str(state), "--protect-repo", str(repo),
                          stdin=event)
        self.assertEqual(denied.returncode, 2, denied.stderr)
        self.assertIn("edit receipt", denied.stderr)


if __name__ == "__main__":
    unittest.main()
