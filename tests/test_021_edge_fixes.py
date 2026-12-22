"""Edge cases found in review: workspace lookup, team mode, start, unsync, connectors and unusual installs."""
import contextlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch

from tests._env import isolated_env

ROOT = Path(__file__).resolve().parents[1]
BIN = ROOT / "tools/bin/wayslate"
BEGIN = "<!-- wayslate:rules:begin -->"
sys.path.insert(0, str(ROOT / "tools"))

import context_doctor
import eval_integrity
from wayslate import common, index, standing_rules, start


class Base(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.env = isolated_env(self.base)
        self.enterContext(patch.dict(os.environ, self.env, clear=True))
        self.home = self.base / "home"
        self.account = self.base / "account"

    def put(self, path, text=""):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
        return path

    def cli(self, *args, code=0, cwd=None, data="", env=None):
        result = subprocess.run([sys.executable, str(BIN), *map(str, args)], input=data, cwd=cwd or self.base,
                                env=env or self.env, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result

    def git(self, root, *args):
        return subprocess.run(["git", "-c", "core.autocrlf=false", "-C", str(root), *args], env=self.env, check=True,
                              capture_output=True, text=True, encoding="utf-8").stdout.strip()

    def repository(self, name):
        root = self.base / name
        root.mkdir(parents=True, exist_ok=True)
        self.git(root, "init", "-q")
        return root

    def names(self, folder):
        return {path.name for path in folder.iterdir()}

    def link(self, path, target):
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            path.symlink_to(target, target_is_directory=target.is_dir())
        except (OSError, NotImplementedError):
            self.skipTest("symbolic links are not available")
        return path

    def toml(self, path):
        return tomllib.loads(path.read_text(encoding="utf-8"))


CONTEXT = "version = 1\n"


class StandingRules(Base):
    def add(self, rule, workspace, **options):
        return self.cli("rules", "add", rule, "--workspace", workspace, "--yes", **options)

    def test_rules_from_a_subfolder_reach_the_workspace(self):
        work = self.base / "garden"
        self.put(work / "CONTEXT.toml", CONTEXT)
        (work / "notes/spring").mkdir(parents=True)
        self.add("Prune in March", work / "notes/spring")
        self.assertIn("- Prune in March", (work / "RULES.md").read_text(encoding="utf-8"))
        self.assertEqual(self.names(work / "notes/spring"), set())
        self.assertIn("Prune in March", self.cli("rules", "list", cwd=work / "notes/spring").stdout)

    def test_team_review_cannot_be_avoided_from_a_subfolder(self):
        work = self.base / "garden"
        self.put(work / "CONTEXT.toml", 'mode = "GIT_REVIEWED_TEAM"\n' + CONTEXT)
        self.put(work / "Rules.md", "# Ours\n")
        (work / "notes").mkdir()
        self.assertIn("proposal:", self.add("Prune in March", work / "notes").stdout)
        proposal, = (work / "learning/proposals").glob("*.md")
        self.assertIn("add this line to `Rules.md`", proposal.read_text(encoding="utf-8"))
        self.assertEqual((work / "Rules.md").read_text(encoding="utf-8"), "# Ours\n")

    def test_the_search_stops_at_a_nested_repository(self):
        self.put(self.base / "outer/CONTEXT.toml", CONTEXT)
        nested = self.repository("outer/nested")
        (nested / "src").mkdir()
        self.assertEqual(standing_rules.project_directory(nested), nested)
        self.assertIsNone(standing_rules.nearest_workspace(nested / "src"))

    def test_the_existing_spelling_of_the_rules_file_is_kept(self):
        for name in ("Rules.md", "rules.md"):
            work = self.base / name.removesuffix(".md") / name[0]
            self.put(work / "CONTEXT.toml", CONTEXT)
            self.put(work / name, "# Ours\n")
            self.add("Prune in March", work)
            self.assertEqual(self.names(work), {"CONTEXT.toml", name})
            self.assertIn("Prune in March", self.cli("rules", "list", cwd=work).stdout)
            self.assertIn("NOOP", self.add("prune in march.", work).stdout)

    def companion(self):
        code, context = self.repository("app"), self.base / "app-context"
        self.put(context / "CONTEXT.toml", CONTEXT)
        self.put(context / "RULES.md", "- From the companion.\n")
        self.put(self.home / "config/knowledge.toml", '[roots.app]\npath="../app-context"\nvisibility="shared"\n')
        self.put(self.home / ".wayslate-state/companions.toml",
                 f"[companions]\n{json.dumps(str(code))} = {json.dumps(str(context))}\n")
        return code, context

    def test_a_companion_wins_over_a_rules_file_in_the_code(self):
        code, _ = self.companion()
        self.put(code / "RULES.md", "- Local leftover.\n")
        shown = self.cli("rules", "list", cwd=code).stdout
        self.assertIn("From the companion", shown)
        self.assertNotIn("Local leftover", shown)

    def test_a_broken_companion_stops_the_write(self):
        code, context = self.companion()
        (code / "src").mkdir()
        context.rename(self.base / "moved")
        for folder in (code, code / "src"):
            shown = self.add("Prune in March", folder, code=1).stderr
            self.assertIn("missing or no longer valid", shown)
            self.assertIn(str(context), shown)
        self.assertEqual(self.names(code), {".git", "src"})
        self.cli("rules", "list", cwd=code)  # reading still works


class Mode(Base):
    def init(self, repo, *args, **options):
        return self.cli("init", repo, "--name", "Garden", "--owner", "Sam", *args, **options)

    def test_minimal_team_still_requires_review(self):
        for command in ("init", "start"):
            repo = self.base / command
            if command == "init":
                self.init(repo, "--mode", "team", "--minimal")
            else:
                self.cli("start", repo, "--yes", "--no-sync", "--mode", "team", "--minimal")
            self.assertEqual(self.toml(repo / "CONTEXT.toml")["mode"], "GIT_REVIEWED_TEAM")
            self.assertFalse((repo / "deployment.json").exists())
            self.assertIn("WAYSLATE_CHECK=PASS", self.cli("check", repo).stdout)
            self.assertIn("ROUTING_CHECK=PASS", self.cli("route", "--root", repo, "--check").stdout)
            self.assertIn("proposal:", self.cli("rules", "add", "Prune", "--workspace", repo, "--yes").stdout)

    def test_solo_declares_no_mode(self):
        self.init(self.base / "solo")
        self.assertNotIn("mode", self.toml(self.base / "solo/CONTEXT.toml"))

    def test_a_contradicting_mode_changes_nothing(self):
        for declared, asked in (("GIT_REVIEWED_TEAM", "solo"), ("INDIVIDUAL_WORK", "team")):
            repo = self.base / asked
            self.put(repo / "deployment.json", json.dumps({"mode": declared}))
            for command in (lambda: self.init(repo, "--mode", asked, code=1),
                            lambda: self.cli("start", repo, "--yes", "--no-sync", "--mode", asked, code=1)):
                self.assertIn("would contradict it", command().stderr)
                self.assertEqual(self.names(repo), {"deployment.json"})

    def test_without_a_flag_the_declared_mode_is_kept(self):
        repo = self.base / "team"
        self.cli("start", repo, "--yes", "--no-sync", "--mode", "team")
        self.assertIn("Ready.", self.cli("start", repo, "--yes", "--no-sync").stdout)
        self.assertEqual(json.loads((repo / "deployment.json").read_text(encoding="utf-8"))["mode"], "GIT_REVIEWED_TEAM")
        adopted = self.base / "adopted"
        self.put(adopted / "deployment.json", '{"mode": "GIT_REVIEWED_TEAM"}')
        self.init(adopted)
        self.assertEqual(self.toml(adopted / "CONTEXT.toml")["mode"], "GIT_REVIEWED_TEAM")

    def test_an_existing_registry_is_not_left_without_the_gate(self):
        repo = self.base / "solo"
        self.init(repo)
        self.assertIn("does not declare team mode", self.init(repo, "--mode", "team", "--minimal", code=1).stderr)
        self.init(repo, "--mode", "team")  # deployment.json records it
        self.assertTrue(standing_rules.is_team(repo))

    def test_a_deployment_file_of_another_tool_is_ignored(self):
        repo = self.base / "service"
        self.put(repo / "deployment.json", '{"kind": "Deployment", "mode": ["rolling"]}')
        self.init(repo)
        self.assertTrue((repo / "CONTEXT.toml").is_file())


class Home(Base):
    def test_a_personal_gitignore_does_not_leave_the_home_uncommitted(self):
        ignore = self.put(self.base / "ignore", "AGENTS.md\n*.toml\nskills/\n")
        config = self.put(self.base / "gitconfig", f"[core]\n\texcludesFile = {json.dumps(ignore.as_posix())}\n")
        env = {**self.env, "GIT_CONFIG_GLOBAL": str(config)}
        shown = self.cli("init-home", env=env)
        self.assertNotIn("warning", shown.stderr)
        tracked = self.git(self.home, "ls-files").splitlines()
        for name in ("rules/AGENTS.md", "config/humans.toml", "skills/learn/SKILL.md"):
            self.assertIn(name, tracked)
        self.assertNotIn(".wayslate-state", " ".join(tracked))


class Connectors(Base):
    def test_only_real_manifests_are_validated(self):
        repo = self.base / "app"
        self.cli("init", repo, "--name", "App", "--owner", "Sam")
        self.put(repo / "src/connectors/kafka.json", '{"topic": "orders"}')
        self.put(repo / "src/connectors/broken.json", "{")
        self.assertIn("WAYSLATE_CHECK=PASS", self.cli("check", repo).stdout)
        for name, text in (("connectors/drive.json", "{}"), ("src/connectors/drive.json", '{"connector_id": "drive"}'),
                           ("connectors/broken.json", "{")):
            path = self.put(repo / name, text)
            found = [f["path"] for f in context_doctor.diagnose(repo) if f["id"].startswith("STORAGE_CONNECTOR")]
            self.assertEqual(set(found), {name})
            path.unlink()


class Unsync(Base):
    def setUp(self):
        super().setUp()
        self.put(self.home / "skills/alpha/SKILL.md", "---\nname: alpha\n---\n")
        self.put(self.home / "config/providers.toml", "")
        (self.account / ".claude").mkdir()
        self.skills = self.account / ".claude/skills"

    def test_a_client_turned_off_can_still_be_cleaned(self):
        for only in ((), ("--only", "claude")):
            self.put(self.home / "config/providers.toml", "")
            self.cli("sync")
            self.assertTrue((self.skills / "alpha").exists())
            self.put(self.skills / "mine/SKILL.md", "mine")
            self.put(self.home / "config/providers.toml", "[providers.claude]\nenabled = false\n")
            self.assertIn("claude/alpha: would remove", self.cli("sync", "--unsync", "--dry-run", *only).stdout)
            self.cli("sync", "--unsync", *only)
            self.assertEqual(self.names(self.skills), {"mine"})

    def test_a_folder_an_enabled_client_uses_is_kept(self):
        self.put(self.home / "config/providers.toml",
                 '[providers.claude]\nenabled = false\n[providers.other]\nskills_dir = "../account/.claude/skills"\n')
        self.cli("sync")
        self.assertIn("still used by other", self.cli("sync", "--unsync", "--only", "claude").stdout)
        self.assertTrue((self.skills / "alpha").exists())

    def test_chained_links_are_removed_and_other_links_kept(self):
        checkout = self.put(self.base / "checkout/beta/SKILL.md", "beta").parent
        self.link(self.home / "skills/beta", checkout)
        # beta leaves the home again, and gamma arrives through the user's dotfiles.
        self.link(self.skills / "beta", self.home / "skills/beta")
        self.link(self.base / "dotfiles/gamma", self.home / "skills/alpha")
        self.link(self.skills / "gamma", self.base / "dotfiles/gamma")
        self.link(self.skills / "direct", checkout)
        self.cli("sync", "--unsync")
        self.assertEqual(self.names(self.skills), {"direct"})
        self.assertEqual((self.skills / "direct").resolve(), checkout.resolve())
        self.assertTrue((self.home / "skills/beta/SKILL.md").is_file())
        self.assertTrue((self.base / "dotfiles/gamma").is_symlink())


class StartFolder(Base):
    def test_a_subfolder_belongs_to_its_repository(self):
        code = self.repository("app")
        self.put(code / "package.json", "{}")
        for name in ("main.py", "util.py", "Makefile"):
            self.put(code / "src" / name)
        shown = self.cli("start", "--yes", "--no-sync", cwd=code / "src").stdout
        self.assertIn(f"Using the project folder that contains this one: {code}", shown)
        self.assertTrue((self.base / "app-context/CONTEXT.toml").is_file())
        self.assertEqual(self.names(code), {".git", "package.json", "src"})
        self.assertEqual(self.names(code / "src"), {"main.py", "util.py", "Makefile"})

    def test_plain_repositories_and_nearer_entry_points(self):
        notes = self.repository("notes")
        (notes / "garden/spring").mkdir(parents=True)
        self.assertEqual(start.project_folder(notes / "garden/spring"), notes)
        for name in ("CONTEXT.toml", "AI_BOOTSTRAP.md", "package.json"):
            entry = self.put(notes / "garden" / name)
            self.assertEqual(start.project_folder(notes / "garden/spring"), notes / "garden", name)
            self.assertEqual(start.project_folder(notes / "garden"), notes / "garden", name)
            entry.unlink()

    def test_a_home_folder_kept_in_git_is_not_a_project(self):
        self.git(self.account, "init", "-q")
        (self.account / "garden").mkdir()
        self.assertEqual(start.project_folder(self.account / "garden"), self.account / "garden")
        self.assertEqual(start.project_folder(self.base), self.base)

    def test_git_variables_of_a_hook_do_not_reach_the_setup(self):
        code, other = self.repository("app"), self.repository("other")
        self.put(code / "package.json", "{}")
        env = {**self.env, "GIT_DIR": str(other / ".git"), "GIT_WORK_TREE": str(other)}
        self.cli("start", code, "--yes", "--no-sync", "--link-code-pointer", env=env)
        self.assertTrue((code / "AGENTS.md").is_file())
        self.assertEqual(self.git(code, "status", "--porcelain"), "?? package.json")

    def test_a_linked_worktree_is_not_a_second_source(self):
        code = self.repository("app")
        self.put(code / "package.json", "{}")
        self.git(code, "add", ".")
        self.git(code, "commit", "-qm", "One")
        self.cli("start", code, "--yes", "--no-sync")
        context = self.base / "app-context"
        tree = self.base / "app-fix"
        self.git(code, "worktree", "add", "-q", str(tree))
        self.cli("start", "--yes", "--no-sync", cwd=tree)
        self.assertEqual([s["repository"] for s in self.toml(context / "CONTEXT.toml")["sources"]], ["app"])
        self.assertFalse((self.base / "app-fix-context").exists())
        # Two folders of one repository are different sources, and so is another clone.
        for folder in (code / "one", code / "two"):
            folder.mkdir()
            self.assertEqual(start._link_code_source(context, "app", folder), "created")
        self.assertEqual(start._link_code_source(context, "app", self.repository("clone")), "created")


class StartLanguage(Base):
    def language(self):
        return self.cli("lang").stdout.strip()

    def test_a_later_run_honors_the_flag_and_only_the_flag(self):
        garden = self.base / "garden"
        self.cli("start", garden, "--yes", "--no-sync", "--language", "es")
        self.cli("start", garden, "--yes", "--no-sync")
        self.assertEqual(self.language(), "es")
        humans = self.home / "config/humans.toml"
        before = humans.read_text(encoding="utf-8")
        self.cli("start", garden, "--yes", "--no-sync", "--language", "ja")
        self.assertEqual(self.language(), "ja")
        self.assertEqual(humans.read_text(encoding="utf-8"), before.replace('language = "es"', 'language = "ja"'))
        self.assertEqual(self.git(self.home, "status", "--porcelain", "--", "config/humans.toml"), "")

    def test_hand_written_files_keep_their_layout(self):
        text = '# mine\r\n[humans.sam] # me\r\naliases = [\r\n  "s",\r\n]\r\n\r\n[humans.robin]\r\nlanguage = "es"\r\n'
        updated = start._replace_language(text, "sam", "pt-BR")
        self.assertEqual(updated, text.replace("# me\r\n", '# me\r\nlanguage = "pt-BR"\r\n'))
        self.assertEqual(tomllib.loads(start._replace_language(text, "robin", "fr"))["humans"]["robin"]["language"], "fr")
        self.assertEqual(start._replace_language("[humans.sam]", "sam", "fr"), '[humans.sam]\nlanguage = "fr"\n')
        with self.assertRaisesRegex(ValueError, "cannot update the language"):
            start._replace_language('humans = {sam = {language = "es"}}\n', "sam", "fr")


class StartRules(Base):
    def setUp(self):
        super().setUp()
        self.put(self.home / "config/providers.toml", "")
        self.garden = self.base / "garden"
        self.claude = self.account / ".claude/CLAUDE.md"
        self.put(self.claude, "# Mine\n")

    def begin(self, *args, **options):
        return self.cli("start", self.garden, "--yes", *args, **options).stdout

    def test_rules_are_previewed_and_copied_by_default(self):
        shown = self.begin()
        self.assertLess(shown.index("rules would write in"), shown.index("rules wrote in"))
        self.assertIn("--unsync", shown)
        text = self.claude.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# Mine\n"))
        self.assertIn(BEGIN, text)
        self.assertNotIn("rules would write", self.begin(), "nothing is left to offer")
        self.cli("sync", "--rules", "--unsync")
        self.assertEqual(self.claude.read_text(encoding="utf-8"), "# Mine\n")

    def test_both_flags_leave_the_file_alone(self):
        self.begin("--no-sync")
        self.assertFalse((self.account / ".claude/skills").exists())
        shown = self.begin("--no-sync-rules")
        self.assertTrue((self.account / ".claude/skills/learn").exists())
        self.assertEqual(self.claude.read_text(encoding="utf-8"), "# Mine\n")
        self.assertIn("wayslate sync --rules --dry-run", shown)

    def test_the_answer_decides(self):
        for answer, copied in (("no", False), ("", True)):
            with patch("builtins.input", return_value=answer), contextlib.redirect_stdout(io.StringIO()) as shown:
                self.put(self.home / "rules/user.md", "- Mine.\n")
                start._offer_rule_copies(self.home, {"claude"}, False)
            self.assertIn("would write", shown.getvalue())
            self.assertEqual(BEGIN in self.claude.read_text(encoding="utf-8"), copied)

    def test_links_and_uninstalled_clients_are_never_touched(self):
        real = self.put(self.base / "dotfiles/CLAUDE.md", "# Shared\n")
        self.claude.unlink()
        self.link(self.claude, real)
        # Configured by hand, but not installed on this machine.
        self.put(self.home / "config/providers.toml", "[providers.windsurf]\nenabled = true\n")
        shown = self.begin()
        self.assertNotIn("rules wrote", shown)
        self.assertTrue(self.claude.is_symlink())
        self.assertEqual(real.read_text(encoding="utf-8"), "# Shared\n")
        self.assertFalse((self.account / ".codeium/windsurf/memories").exists())
        self.assertFalse((self.account / "codex").exists())

    def test_a_secret_in_the_rules_does_not_stop_the_setup(self):
        self.begin("--no-sync")
        self.put(self.home / "rules/user.md", "- password=" + "hunter2222\n")
        result = self.cli("start", self.garden, "--yes")
        self.assertIn("Ready.", result.stdout)
        self.assertIn("were not copied", result.stderr)
        self.assertEqual(self.claude.read_text(encoding="utf-8"), "# Mine\n")


class UnusualInstalls(Base):
    @unittest.skipIf(os.name == "nt", "POSIX user IDs")
    def test_a_user_id_without_a_passwd_entry_can_ask(self):
        import pwd
        self.put(self.home / "library.md", "needle\n")
        self.put(self.home / "config/knowledge.toml", "")
        with patch.object(pwd, "getpwuid", side_effect=KeyError("getpwuid(): uid not found")):
            os.environ["USER"] = "root"  # a name the session chooses is not an identity
            self.assertEqual(index.login(), f"uid-{os.getuid()}")
            sources = index.sources()
            self.assertEqual(sources[0].owner, index.login())
            with index.database(self.home) as db:
                index.update(db, sources)
                rows, _ = index.projection(db, sources, index.login())
        self.assertEqual([row["text"] for row in rows.values()], ["needle"])

    def test_tools_find_the_kit_wherever_it_was_installed(self):
        kit = self.base / "usr/local/share/wayslate"
        self.put(kit / "core/CORE_RULES.md")
        self.put(kit / "tests/replay_fixtures/a.json", "{}")
        schema = self.put(kit / "contracts/benchmark-evaluation.schema.json", "{}")
        module = self.base / "usr/lib/python3/dist-packages"
        module.mkdir(parents=True)
        shutil.copy2(ROOT / "tools/replay_harness.py", module)
        with patch.object(common, "bundled_root", return_value=kit), \
                patch.object(eval_integrity, "__file__", str(module / "eval_integrity.py")):
            self.assertEqual(eval_integrity._schema_path(), schema)
            spec = importlib.util.spec_from_file_location("replay_harness_elsewhere", module / "replay_harness.py")
            harness = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(harness)
        self.assertEqual(harness.ROOT, kit)


if __name__ == "__main__":
    unittest.main()
