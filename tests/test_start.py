"""`wayslate start` on an Obsidian vault: the vault stays as it is, and its notes answer questions."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest import mock

from tests._env import isolated_env

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from wayslate import index, start  # noqa: E402
from wayslate.__main__ import main  # noqa: E402


def tree(root):
    return {path.relative_to(root).as_posix(): path.read_bytes() for path in root.rglob("*") if path.is_file()}


class Fixture(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(mock.patch.dict(os.environ, isolated_env(self.base), clear=True))
        self.home = self.base / "home"
        (self.base / "elsewhere").mkdir()
        self.enterContext(contextlib.chdir(self.base / "elsewhere"))

    def write(self, files):
        for name, text in files.items():
            (self.base / name).parent.mkdir(parents=True, exist_ok=True)
            (self.base / name).write_text(text, encoding="utf-8", newline="\n")

    def cli(self, *argv, answers=None, code=0):
        """Run a command in this process. `answers` are typed at a terminal: a question gets the answer of the first word in it."""
        out, asked, source = io.StringIO(), [], io.StringIO()

        def answer(question):
            asked.append(question)
            return next((text for word, text in answers.items() if word in question), "")
        source.isatty = lambda: answers is not None
        with mock.patch.object(sys, "argv", ["wayslate", *map(str, argv)]), mock.patch.object(sys, "stdin", source), \
                mock.patch("builtins.input", answer), contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            self.assertEqual(main(), code, out.getvalue())
        self.asked = asked
        return out.getvalue()

    def toml(self, name):
        return tomllib.loads((self.base / name).read_text(encoding="utf-8"))

    def vault(self, name="Notes"):
        """A vault that also has what a code project has: a script, a package file and a repository."""
        self.write({f"{name}/.obsidian/app.json": '{"theme": "needle-in-settings"}\n', f"{name}/package.json": '{"name": "x"}\n',
                    f"{name}/tidy.py": "print('needle-in-script')\n", f"{name}/.trash/old.md": "The lanternfish was thrown away.\n",
                    f"{name}/garden/Tomatoes.md": "# Tomatoes\n\nThe lanternfish guards the tomatoes. See [[Seeds]].\n",
                    f"{name}/Seeds.md": "Buy the seeds in March.\n"})
        subprocess.run(["git", "init", "-q", str(self.base / name)], check=True)
        return self.base / name


class Vault(Fixture):
    def test_a_vault_is_one_although_it_looks_like_code(self):
        vault = self.vault()
        self.assertTrue(start.detect_obsidian_vault(vault))
        self.assertTrue(start.detect_code_repository(vault))
        self.write({"file/.obsidian": "not a folder\n"})
        self.assertFalse(start.detect_obsidian_vault(self.base / "file"))
        self.assertFalse(start.detect_obsidian_vault(self.base / "missing"))

    def test_the_vault_stays_as_it_is_and_answers_through_its_companion(self):
        vault = self.vault()
        before = tree(vault)
        shown = self.cli("start", vault, "--name", "Notes", "--owner", "Sam", "--yes", "--no-sync")
        self.assertEqual(tree(vault), before)  # also its repository
        self.assertIn(f"Obsidian vault (kept clean): {vault}", shown)
        self.assertNotIn("--link-code-pointer", shown)  # its AGENTS.md would be a note in the graph
        self.assertNotIn("wayslate connect", shown)  # --no-sync leaves the clients alone
        source, = self.toml("Notes-context/CONTEXT.toml")["sources"]
        self.assertEqual({key: source[key] for key in ("id", "path", "role")},
                         {"id": "notes-vault", "path": "../Notes", "role": "obsidian_vault"})
        roots = self.toml("home/config/knowledge.toml")["roots"]
        self.assertEqual({name: Path(root["path"]).name for name, root in roots.items()},
                         {"notes": "Notes-context", "notes-vault": "Notes"})
        self.assertEqual({(root["visibility"], root["owner"]) for root in roots.values()}, {("private", index.login())})
        self.assertIn(".obsidian/*", roots["notes-vault"]["exclude"])
        for folder in (vault, vault / "garden", self.base / "Notes-context"):
            with contextlib.chdir(folder):
                pack = json.loads(self.cli("ask", "lanternfish needle-in-settings needle-in-script", "--json").splitlines()[-1])
            self.assertEqual({(chunk["repo"], chunk["path"]) for chunk in pack["chunks"] if "anternfish" in chunk["text"]},
                             {("notes-vault", "garden/Tomatoes.md")}, folder)
            self.assertNotIn("needle", json.dumps(pack["chunks"]))
        # A second run finds what the first one wrote.
        written = tree(self.base / "Notes-context"), (self.home / "config/knowledge.toml").read_bytes()
        self.cli("start", vault, "--name", "Notes", "--yes", "--no-sync")
        self.assertEqual((tree(self.base / "Notes-context"), (self.home / "config/knowledge.toml").read_bytes()), written)
        self.assertEqual(tree(vault), before)

    def test_a_team_shares_the_vault_like_its_companion(self):
        self.cli("start", self.vault(), "--name", "Notes", "--owner", "Sam", "--mode", "team", "--yes", "--no-sync")
        roots = self.toml("home/config/knowledge.toml")["roots"]
        self.assertEqual([root["visibility"] for root in roots.values()], ["shared", "shared"])

    def test_a_person_is_asked_and_can_keep_everything_inside(self):
        vault = self.vault()
        self.cli("start", vault, "--no-sync", answers={"Obsidian vault detected": ""})
        question, = [text for text in self.asked if "Obsidian vault detected" in text]
        self.assertIn(f"in {vault}-context? (companion or inline) [companion]", question)
        self.assertFalse([text for text in self.asked if "AGENTS.md" in text])
        self.assertTrue((self.base / "Notes-context/AI_BOOTSTRAP.md").is_file())
        other = self.vault("Diary")
        self.cli("start", other, "--no-sync", answers={"Obsidian vault detected": "inline"})
        self.assertTrue((other / "AI_BOOTSTRAP.md").is_file())
        self.assertFalse((self.base / "Diary-context").exists())

    def test_inline_leaves_the_settings_of_obsidian_alone(self):
        vault = self.vault()
        settings = tree(vault / ".obsidian")
        self.cli("start", vault, "--layout", "inline", "--name", "Notes", "--owner", "Sam", "--yes", "--no-sync")
        self.assertEqual(tree(vault / ".obsidian"), settings)
        self.assertTrue((vault / "AI_BOOTSTRAP.md").is_file())
        self.assertFalse((self.base / "Notes-context").exists())
        root, = self.toml("home/config/knowledge.toml")["roots"].values()
        self.assertIn(".obsidian/*", root["exclude"])

    def test_a_vault_that_has_its_own_context_keeps_its_layout(self):
        vault = self.vault()
        self.write({"Notes/AI_BOOTSTRAP.md": "Read `CONTEXT.md`.\n", "Notes/CONTEXT.md": "Goal: grow.\n"})
        self.cli("start", vault, "--name", "Notes", "--yes", "--no-sync")
        self.assertFalse((self.base / "Notes-context").exists())
        self.assertTrue((vault / "CONTEXT.toml").is_file())

    def test_a_vault_below_a_repository_is_found_from_a_folder_inside_it(self):
        subprocess.run(["git", "init", "-q", str(self.base / "mono")], check=True)
        self.write({"mono/package.json": "{}\n", "mono/docs/.obsidian/app.json": "{}\n", "mono/docs/garden/a.md": "Roses.\n"})
        self.assertEqual(start.project_folder(self.base / "mono/docs/garden"), self.base / "mono/docs")

    def test_a_folder_inside_a_vault_without_git_leaves_the_vault_clean(self):
        self.write({"Notes/.obsidian/app.json": "{}\n", "Notes/Ideas/one.md": "The lanternfish has an idea.\n"})
        vault, before = self.base / "Notes", tree(self.base / "Notes")
        self.assertEqual(start.project_folder(vault / "Ideas"), vault)
        shown = self.cli("start", vault / "Ideas", "--owner", "Sam", "--yes", "--no-sync")
        self.assertIn(f"Using the project folder that contains this one: {vault}", shown)
        self.assertEqual(tree(vault), before)
        source, = self.toml("Notes-context/CONTEXT.toml")["sources"]
        self.assertEqual((source["path"], source["role"]), ("../Notes", "obsidian_vault"))
        self.assertEqual(set(self.toml("home/config/knowledge.toml")["roots"]), {"notes", "notes-vault"})
        with contextlib.chdir(vault / "Ideas"):
            self.cli("start", "--owner", "Sam", "--yes", "--no-sync")
        self.assertEqual(tree(vault), before)
        self.assertEqual({path.name for path in self.base.iterdir() if path.name.startswith("Notes")}, {"Notes", "Notes-context"})

    def test_a_folder_inside_a_vault_that_the_person_chose_is_taken_as_it_is(self):
        for number, flags in enumerate((["--layout", "inline"], ["--context-repo", self.base / "ideas"])):
            self.write({f"Notes{number}/.obsidian/app.json": "{}\n", f"Notes{number}/Ideas/one.md": "One.\n"})
            self.cli("start", self.base / f"Notes{number}/Ideas", *flags, "--owner", "Sam", "--yes", "--no-sync")
            self.assertFalse((self.base / f"Notes{number}-context").exists())
        self.assertTrue((self.base / "Notes0/Ideas/AI_BOOTSTRAP.md").is_file())
        self.assertEqual(self.toml("ideas/CONTEXT.toml")["sources"][0]["path"], "../Notes1/Ideas")

    def test_projects_and_whole_accounts_belong_to_no_vault(self):
        self.write({"Notes/.obsidian/app.json": "{}\n", "Notes/app/package.json": "{}\n", "Notes/app/src/a.js": "x\n",
                    "Notes/ideas/CONTEXT.toml": "", "account/.obsidian/app.json": "{}\n", "account/garden/a.md": "Roses.\n"})
        subprocess.run(["git", "init", "-q", str(self.base / "Notes/code")], check=True)
        for name in ("Notes/app", "Notes/app/src", "Notes/ideas", "Notes/code", "account/garden", "elsewhere"):
            self.assertIsNone(start.vault_around(self.base / name), name)
        self.assertEqual(start.vault_around(self.base / "Notes/new/deep"), self.base / "Notes")  # it need not exist yet

    def test_a_code_project_is_still_one(self):
        self.write({"app/package.json": "{}\n", "app/src/a.js": "x\n"})
        self.cli("start", self.base / "app", "--name", "App", "--owner", "Sam", "--yes", "--no-sync")
        source, = self.toml("app-context/CONTEXT.toml")["sources"]
        self.assertEqual((source["id"], source["role"]), ("app-code", "code_repository"))
        self.assertEqual(list(self.toml("home/config/knowledge.toml")["roots"]), ["app"])


class NextStep(Fixture):
    def test_start_ends_with_the_way_to_connect_the_clients(self):
        (self.base / "plain").mkdir()
        shown = self.cli("start", self.base / "plain", "--name", "Plain", "--owner", "Sam", "--yes")
        self.assertIn("wayslate connect --all --dry-run", shown.splitlines()[-1])


if __name__ == "__main__":
    unittest.main()
