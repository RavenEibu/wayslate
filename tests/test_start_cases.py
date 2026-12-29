"""`wayslate start` for each case, from the menu, from the options and for an assistant that sees no terminal."""
import contextlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from unittest import mock

from tests.test_start import ROOT, Fixture, tree

from wayslate import common, init_project, setup_cases, start

BIN = ROOT / "tools/bin/wayslate"
FILES = {"README.md", "AI_BOOTSTRAP.md", "AGENTS.md", "CLAUDE.md", "GEMINI.md", "context.md", "RULES.md", "CONTEXT.toml"}


class Cases(Fixture):
    def setUp(self):
        super().setUp()
        self.write({"app/main.lua": "print('hi')\n", "app/README.md": "# App\n", "api/a.go": "package a\n", "web/b.pl": "1;\n",
                    "notes/ideas.md": "# Ideas\n"})

    def git(self, folder, *args):
        subprocess.run(["git", "-C", str(self.base / folder), *args], check=True, capture_output=True)

    def remote(self, folder):
        self.git(folder, "init", "-q")
        self.git(folder, "remote", "add", "origin", "https://user:secret@example.invalid/app.git")

    def json(self, *argv, code=0):
        """Run it as an assistant does: another process, no terminal, and only standard output read as JSON."""
        result = subprocess.run([sys.executable, str(BIN), *map(str, argv)], capture_output=True, text=True, encoding="utf-8",
                                stdin=subprocess.DEVNULL, timeout=120)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def linked(self, context, *projects):
        """The context is complete and passes its check. Each project finds it and got no files."""
        self.assertEqual({path.name for path in context.iterdir()}, FILES)
        self.assertEqual(setup_cases.linked_projects(context), [Path(os.path.relpath(project, context)).as_posix() for project in projects])
        for project in projects:
            self.assertFalse((project / "AI_BOOTSTRAP.md").exists())
            self.assertEqual(common.companion_for(project), (project, context))
            self.assertIn("WAYSLATE_CHECK=PASS", self.cli("check", project))
            with contextlib.chdir(project):
                pack = json.loads(self.cli("ask", "Project rules", "--json").splitlines()[-1])
            self.assertIn("RULES.md", {chunk["path"] for chunk in pack["chunks"]})


class WhatAFolderIs(Cases):
    def test_no_language_has_to_be_known(self):
        for number, name in enumerate(("main.lua", "App.swift", "index.php", "probe.rules", "model.xyz123", "Dockerfile", "a.sql",
                                       "deep/er/part.unknown", ".github/workflows/ci.yml")):
            self.write({f"p{number}/README.md": "# P\n", f"p{number}/{name}": "x\n"})
            self.assertEqual(setup_cases.folder_kind(self.base / f"p{number}"), "project", name)

    def test_documents_pictures_and_wayslate_itself_make_no_project(self):
        self.write({f"docs/{name}": "x\n" for name in ("a.md", "LICENSE", "plan.PDF", "budget.xlsx", "photo.jpeg", "talk.m4a",
                                                       "wayslate.pyz", "CONTEXT.toml", ".gitignore", ".hidden/tool.py", "deep/notes.txt")})
        self.git("docs", "init", "-q")
        self.assertEqual(setup_cases.folder_kind(self.base / "docs"), "documents")

    def test_a_repository_of_dotfiles_is_a_project(self):
        self.write({"dots/.bashrc": "x\n", "dots/.config/nvim/init.lua": "x\n", "dots/.gitignore": "x\n", "dots/README.md": "# D\n"})
        self.assertEqual(setup_cases.folder_kind(self.base / "dots"), "documents")  # hidden files of any folder say nothing
        self.git("dots", "init", "-q")
        self.git("dots", "add", "-A")
        self.assertEqual(setup_cases.project_files(self.base / "dots"), [".bashrc", ".config/"])
        self.remote("dots")
        result = self.json("start", self.base / "dots", "--yes", "--json", "--no-sync")
        self.assertEqual(result["context"], str(self.base / "dots-context"))
        self.assertFalse((self.base / "dots/AI_BOOTSTRAP.md").exists())

    def test_settings_in_a_repository_of_notes_make_no_project(self):
        self.write({f"diary/{name}": "x\n" for name in (
            "a.md", ".gitignore", ".gitattributes", ".editorconfig", ".DS_Store", ".trash/old.py", ".vscode/settings.json",
            ".claude/settings.json", ".github/FUNDING.yml", "garden/.obsidian/app.json", ".drafts/b.md")})
        self.git("diary", "init", "-q")
        self.git("diary", "add", "-A")
        self.write({"diary/.cache/tool.bin": "x\n"})  # nobody added it to Git
        self.assertEqual(setup_cases.folder_kind(self.base / "diary"), "documents")

    def test_new_folders_and_contexts(self):
        (self.base / "empty").mkdir()
        self.write({"app-context/tool.py": "x\n"})
        kinds = {name: setup_cases.folder_kind(self.base / name) for name in ("empty", "missing", "app-context")}
        self.assertEqual(kinds, {"empty": "new", "missing": "new", "app-context": "context"})

    def test_a_folder_that_only_collects_projects_is_none(self):
        self.write({"all/one/package.json": "{}\n", "all/two/a.c": "x\n", "mono/packages/one/package.json": "{}\n"})
        self.git("all/two", "init", "-q")
        self.git("mono", "init", "-q")
        self.assertEqual(setup_cases.folder_kind(self.base / "all"), "documents")
        self.assertEqual(setup_cases.folder_kind(self.base / "mono"), "project")  # one repository with its packages


class Menu(Cases):
    def test_each_case_from_the_menu(self):
        app, api, web = (self.base / name for name in ("app", "api", "web"))
        shown = self.cli("start", app, "--no-sync", answers={"Your choice": "", "alias": "Sam", "Goal": "Ship it."})
        self.assertIn("It holds a project (main.lua).", shown)
        self.assertIn("1. A project that I already have (suggested)", shown)
        self.linked(self.base / "app-context", app)
        self.assertIn("Ship it.", (self.base / "app-context/context.md").read_text(encoding="utf-8"))

        others = iter((web, ""))
        with mock.patch.object(setup_cases, "input", lambda question: "2" if "Your choice" in question else str(next(others)),
                               create=True):
            self.cli("start", api, "--no-sync", answers={})
        self.linked(self.base / "api-context", api, web)

        shown = self.cli("start", self.base / "notes", "--no-sync", answers={"Your choice": ""})
        self.assertIn("3. Everything in one folder (suggested)", shown)
        self.assertTrue((self.base / "notes/CONTEXT.toml").is_file())
        self.assertFalse((self.base / "notes-context").exists())

        self.write({"late/x.zig": "x\n"})
        self.cli("start", self.base / "late", "--no-sync",
                 answers={"Your choice": "4", "Folder of that context": str(self.base / "app-context")})
        self.linked(self.base / "app-context", app, self.base / "late")

    def test_an_empty_context_asks_for_its_project(self):
        self.cli("start", self.base / "app-context", "--no-sync", answers={"Your choice": "", "Folder of the project": ""})
        self.assertIn(f"[{self.base / 'app'}]", next(text for text in self.asked if "Folder of the project" in text))
        self.linked(self.base / "app-context", self.base / "app")

    def test_a_no_and_wrong_answers_change_nothing(self):
        before = tree(self.base)
        for answers, code in (({"Set it up?": "no"}, 2), ({"Your choice": "9"}, 1), ({"Your choice": "2", "Folder": "nowhere"}, 1),
                              ({"Your choice": "4", "Folder": str(self.base / "api")}, 1)):
            shown = self.cli("start", self.base / "app", answers=answers, code=code)
            self.assertEqual(tree(self.base), before, shown)
        self.assertIn('git clone ADDRESS "', shown)

    def test_a_second_run_says_what_is_there_and_asks_nothing(self):
        self.cli("start", self.base / "app", "--name", "App", "--owner", "Sam", "--yes", "--no-sync")
        self.write({"app-context/RULES.md": "# Mine\n"})
        before = tree(self.base / "app-context")
        for folder in ("app", "app-context"):
            shown = self.cli("start", self.base / folder, "--no-sync", answers={})
            self.assertEqual(self.asked, [])
            self.assertIn("Wayslate is already set up here.", shown)
            self.assertIn("Projects in it: ../app", shown)
            self.assertNotIn("What do you want to set up?", shown)
        self.assertEqual(tree(self.base / "app-context"), before)

    def test_it_fits_a_narrow_terminal(self):
        with mock.patch.dict(os.environ, {"COLUMNS": "44"}):
            shown = self.cli("start", self.base / "app", answers={"Set it up?": "no"}, code=2)
        menu = shown[shown.index("What do you want"):shown.index("This will be set up")].split("warning:")[0]
        self.assertLess(max(map(len, menu.splitlines())), 44)
        self.assertTrue(shown.isascii())


class Options(Cases):
    def test_each_case_from_options_and_from_a_file(self):
        app, api, web = (self.base / name for name in ("app", "api", "web"))
        result = self.json("start", app, "--case", "project", "--goal", "Ship it.", "--yes", "--json", "--no-sync")
        self.assertEqual((result["status"], result["context"]), ("READY", str(self.base / "app-context")))
        self.linked(self.base / "app-context", app)
        self.write({"answers.json": json.dumps({"case": "several", "projects": [str(web)], "name": "Shop", "mode": "team"})})
        self.assertEqual(self.json("start", api, "--answers", self.base / "answers.json", "--json", "--no-sync")["mode"], "team")
        self.assertEqual(setup_cases.linked_projects(self.base / "api-context"), ["../api", "../web"])
        self.json("start", self.base / "notes", "--case", "single", "--yes", "--json", "--no-sync")
        self.assertTrue((self.base / "notes/CONTEXT.toml").is_file())
        self.write({"late/x.zig": "x\n"})
        self.json("start", self.base / "late", "--case", "join", "--context-repo", self.base / "app-context", "--yes", "--json",
                  "--no-sync")
        self.linked(self.base / "app-context", app, self.base / "late")

    def test_a_folder_of_its_own_for_several_projects(self):
        self.json("start", self.base / "shared", "--project-repo", self.base / "api", "--project-repo", self.base / "web",
                  "--yes", "--json", "--no-sync")
        self.linked(self.base / "shared", self.base / "api", self.base / "web")

    def test_a_missing_answer_stops_with_its_name(self):
        before = tree(self.base)
        for folder, case, answer in (("app", "several", "projects"), ("app", "join", "context"), ("empty", "project", "projects")):
            for flags in ((), ("--yes",), ("--json",)):
                result = self.json("start", self.base / folder, "--case", case, *flags, code=2)
                self.assertEqual((result["status"], [item["id"] for item in result["missing"]]), ("MISSING_ANSWERS", [answer]))
                self.assertIn(result["missing"][0]["option"], ("--project-repo", "--context-repo"))
        self.assertEqual(tree(self.base), before)

    def test_wrong_answers_stop(self):
        for answers, said in (('{"case": "projekt"}', "case has to be one of"), ('{"projects": "app"}', "a list of texts"),
                              ('{"colour": "red"}', "unknown answers: colour"), ("[]", "one JSON object"), ("{", "not valid JSON")):
            self.write({"answers.json": answers})
            result = self.json("start", self.base / "app", "--answers", self.base / "answers.json", "--json", code=1)
            self.assertEqual(result["status"], "ERROR")
            self.assertIn(said, result["message"])
        self.assertIn("contradict", self.json("start", self.base / "app", "--case", "single", "--layout", "companion", "--json",
                                              code=1)["message"])
        self.assertIn("holds no Wayslate context", self.json(
            "start", self.base / "app", "--case", "join", "--context-repo", self.base / "api", "--json", code=1)["message"])

    def test_a_preview_writes_nothing_and_tells_the_truth(self):
        for folder, flags in (("app", ()), ("notes", ()), ("api", ("--mode", "team")), ("web", ("--profile", "lite"))):
            before = tree(self.base)
            preview = self.json("start", self.base / folder, *flags, "--dry-run", "--json", "--no-sync")
            self.assertEqual((preview["status"], tree(self.base)), ("PREVIEW", before))
            context = Path(preview["context"])
            had = set(tree(context)) if context.is_dir() else set()
            self.json("start", self.base / folder, *flags, "--yes", "--json", "--no-sync")
            self.assertEqual(set(tree(context)) - had, set(preview["files"]))
        self.assertEqual(self.json("start", self.base / "app", "--dry-run", "--json")["files"], [])

    def test_the_same_answers_give_the_same_files(self):
        trees = []
        for place in ("one", "two"):
            self.write({f"{place}/app/a.x": "x\n", f"{place}/lib/b.y": "y\n"})
            self.json("start", self.base / place / "app", "--project-repo", self.base / place / "lib", "--owner", "Sam", "--goal", "G",
                      "--mode", "team", "--yes", "--json", "--no-sync")
            trees.append(tree(self.base / place))
        self.assertEqual(*trees)

    def test_the_options_from_before_mean_the_same(self):
        for flags, context in ((("--layout", "inline"), "app"), (("--layout", "companion"), "app-context"),
                               (("--context-repo", self.base / "elsewhere/ctx"), "elsewhere/ctx"), ((), "app-context")):
            preview = self.json("start", self.base / "app", *flags, "--dry-run", "--json")
            self.assertEqual(preview["context"], str(self.base / context))


class Questions(Cases):
    def test_an_assistant_gets_all_it_has_to_ask(self):
        before = tree(self.base)
        found = self.json("start", self.base / "app", "--questions")
        self.assertEqual((found["status"], found["found"], found["evidence"], found["suggested"]),
                         ("NEW", "project", ["main.lua"], "project"))
        self.assertEqual([case["id"] for case in found["cases"]], list(setup_cases.CASE))
        for case in found["cases"]:
            self.assertLessEqual(set(case["required"]), set(case["questions"]))
            self.assertLessEqual(set(case["questions"]), set(found["questions"]))
        self.assertEqual(found["cases"][0]["required"], [])
        self.assertEqual(found["questions"]["mode"]["options"], ["solo", "team"])
        self.assertEqual(self.json("start", self.base / "empty", "--questions")["cases"][0]["required"], ["projects"])
        self.assertEqual(self.json("start", self.base / "app-context", "--questions")["questions"]["projects"]["default"],
                         [str(self.base / "app")])
        self.assertEqual(tree(self.base), before)

    def test_what_is_set_up_already_is_said(self):
        self.json("start", self.base / "app", "--yes", "--json", "--no-sync")
        found = self.json("start", self.base / "app", "--questions")
        self.assertEqual((found["status"], found["context"], found["projects"]),
                         ("CONFIGURED", str(self.base / "app-context"), ["../app"]))
        self.assertNotIn("cases", found)

    def test_every_option_that_a_question_names_exists(self):
        shown = subprocess.run(
            [sys.executable, str(BIN), "start", "--help"], capture_output=True, text=True, encoding="utf-8").stdout
        for option in ("--case", "--questions", "--answers", *(question.option for question in setup_cases.QUESTIONS.values())):
            self.assertIn(option, shown)

    def test_the_guide_has_the_same_cases(self):
        self.assertIn(setup_cases.guide_table(), (ROOT / "docs/cli.md").read_text(encoding="utf-8"))


class Publishing(Cases):
    def test_a_context_inside_a_repository_with_a_remote_warns(self):
        self.remote("app")
        shown = self.cli("start", self.base / "app", answers={"Your choice": "3", "Set it up?": "no"}, code=2)
        self.assertIn("choose this only if that repository is private", " ".join(shown.split()))
        warnings = self.json("start", self.base / "app", "--layout", "inline", "--dry-run", "--json")["warnings"]
        self.assertEqual(len(warnings), 1)
        self.assertIn("If that repository is public, everybody can read them.", warnings[0])
        self.assertNotIn("secret", shown + warnings[0])
        beside = self.json("start", self.base / "app", "--dry-run", "--json")["warnings"]
        self.assertFalse([text for text in beside if "public" in text])

    def test_a_context_next_to_a_package_of_a_published_repository_warns(self):
        self.write({"mono/packages/one/package.json": "{}\n"})
        self.remote("mono")
        warnings = self.json("start", self.base / "mono/packages/one", "--dry-run", "--json")["warnings"]
        self.assertTrue([text for text in warnings if "public" in text])


class Team(Cases):
    def test_a_teammate_joins_and_keeps_rules_of_their_own(self):
        self.json("start", self.base / "app", "--mode", "team", "--yes", "--json", "--no-sync")
        self.write({"home/rules/user.md": "# Sam\n"})
        shared = self.base / "app-context"
        self.git("app-context", "init", "-q")
        self.git("app-context", "-c", "user.name=T", "-c", "user.email=t@example.invalid", "add", "-A")
        self.git("app-context", "-c", "user.name=T", "-c", "user.email=t@example.invalid", "commit", "-qm", "context")
        files = tree(shared)
        self.write({"other/app/main.lua": "print('hi')\n"})
        self.git("other", "clone", "-q", str(shared), "app-context")
        with mock.patch.dict(os.environ, {"WAYSLATE_HOME": str(self.base / "other-home")}):
            result = self.json("start", self.base / "other/app", "--case", "join", "--context-repo", self.base / "other/app-context",
                               "--yes", "--json", "--no-sync")
            self.assertEqual((result["mode"], result["files"]), ("team", []))
            self.assertIn("WAYSLATE_CHECK=PASS", self.cli("check", self.base / "other/app"))
            self.assertNotIn("Sam", (self.base / "other-home/rules/user.md").read_text(encoding="utf-8"))
        clone = tree(self.base / "other/app-context")
        self.assertEqual({name: clone[name] for name in FILES}, {name: files[name] for name in FILES})


class Interrupted(Cases):
    def test_a_failure_leaves_no_half_of_a_context(self):
        real, calls = init_project.write_new, []

        def full(path, text):
            calls.append(path)
            if len(calls) == 4:
                raise OSError(28, "No space left on device")
            return real(path, text)

        for folder, context in (("app", "app-context"), ("notes", "notes")):
            calls.clear()
            before = tree(self.base / folder)
            with mock.patch.object(init_project, "write_new", full):
                self.cli("start", self.base / folder, "--yes", "--no-sync", code=1)
            self.assertEqual(tree(self.base / folder), before)
            self.assertFalse([path for path in self.base.iterdir() if path.name.endswith(".unfinished")])
            self.assertEqual((self.base / context).exists(), context == folder)
            self.cli("start", self.base / folder, "--yes", "--no-sync")
            self.assertIn("WAYSLATE_CHECK=PASS", self.cli("check", self.base / context))

    def test_a_cut_at_any_file_is_repaired_by_the_same_command(self):
        """The process ends without a chance to clean up, as with a power cut."""
        script = ("import os, sys; sys.path.insert(0, sys.argv.pop(1)); at = int(sys.argv.pop(1))\n"
                  "from wayslate import init_project; from wayslate.__main__ import main\n"
                  "real, calls = init_project.write_new, []\n"
                  "def cut(path, text):\n"
                  "    calls.append(path)\n"
                  "    if len(calls) == at: os._exit(9)\n"
                  "    return real(path, text)\n"
                  "init_project.write_new = cut\n"
                  "sys.exit(main())\n")
        expected = {}
        for at in (0, 1, 4, len(FILES) - 1):
            for folder, context in (("p", "p-context"), ("n", "n")):
                shutil.rmtree(self.base / "run", ignore_errors=True)
                self.write({"run/p/a.x": "x\n", "run/n/a.md": "# A\n"})
                command = [sys.executable, "-c", script, str(ROOT / "tools"), str(at), "start", str(self.base / "run" / folder),
                           "--owner", "Sam", "--yes", "--no-sync"]
                first = subprocess.run(command, capture_output=True, stdin=subprocess.DEVNULL)
                self.assertEqual(first.returncode, 9 if at else 0, first.stderr)
                if at:
                    self.assertFalse((self.base / "run" / context / "CONTEXT.toml").exists())
                    self.cli("start", self.base / "run" / folder, "--owner", "Sam", "--yes", "--no-sync")
                self.assertEqual({path.name for path in (self.base / "run").iterdir()}, {"p", "n", *([context] if context != "n" else [])})
                self.assertEqual(expected.setdefault(folder, tree(self.base / "run")), tree(self.base / "run"), at)


class NoTerminal(Cases):
    def test_it_never_waits(self):
        with mock.patch.object(start, "input", side_effect=AssertionError("asked"), create=True):
            self.cli("start", self.base / "app", "--no-sync")
            self.cli("start", self.base / "notes", "--no-sync")
        self.assertTrue((self.base / "app-context/CONTEXT.toml").is_file())
        self.assertTrue((self.base / "notes/CONTEXT.toml").is_file())

    def test_the_null_device_is_no_terminal(self):
        result = subprocess.run([sys.executable, str(BIN), "start", str(self.base / "app"), "--no-sync"], stdin=subprocess.DEVNULL,
                                capture_output=True, text=True, encoding="utf-8", timeout=120)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("What do you want to set up?", result.stdout)
        self.assertTrue((self.base / "app-context/CONTEXT.toml").is_file())

    def test_a_context_without_its_project_says_how_to_link_it(self):
        shown = self.cli("start", self.base / "app-context", "--yes", "--no-sync")
        self.assertIn(f'wayslate start "{self.base / "app"}" --context-repo "{self.base / "app-context"}"', shown)


if __name__ == "__main__":
    import unittest

    unittest.main()
