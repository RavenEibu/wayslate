"""Regression tests for the 0.21.0 rollout, validator, and command-line hardening."""
import contextlib
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unicodedata
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import context_lint  # noqa: E402
import framework_evolution  # noqa: E402
import manifest_check  # noqa: E402
import rollout_upgrade  # noqa: E402
import route_context  # noqa: E402
from modules.team import git_coordination as team  # noqa: E402
from tests._env import TemporaryWorkspace, isolated_env  # noqa: E402
from wayslate import __main__ as cli  # noqa: E402
from wayslate import common, team_status, upgrade  # noqa: E402

KIT_VERSION = rollout_upgrade.resolve_target_release(ROOT)["version"]
OLD_COMMIT, NEW_COMMIT = "a" * 40, "b" * 40
IDENTITY = ("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "-c", "core.autocrlf=false")


def git(repo, *args, check=True):
    return subprocess.run(["git", "-C", str(repo), *IDENTITY, *args], check=check, capture_output=True,
                          text=True, encoding="utf-8").stdout.strip()


def init_repo(path):
    path.mkdir(parents=True, exist_ok=True)
    git(path, "init", "-q", "-b", "main")
    for key, value in (("user.name", "Fixture"), ("user.email", "fixture@example.invalid"),
                       ("core.autocrlf", "false")):
        git(path, "config", key, value)
    return path


def commit_all(repo, message="Fixture transition"):
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))
    return path


def symlink(link, target):
    try:
        link.symlink_to(target)
    except OSError as error:
        raise unittest.SkipTest(f"symbolic links are unavailable: {error}")


class TempCase(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(TemporaryWorkspace())).resolve()


class CliCase(TempCase):
    def setUp(self):
        super().setUp()
        self.env = isolated_env(self.base)
        self.home = Path(self.env["WAYSLATE_HOME"])

    def cli(self, *args, env=None, input=None, code=0):
        result = subprocess.run([sys.executable, str(ROOT / "tools/bin/wayslate"), *map(str, args)], cwd=self.base,
                                env=env or self.env, input=input, capture_output=True)
        self.assertEqual(result.returncode, code, (result.stdout + result.stderr).decode("utf-8", "replace"))
        return result


class GitLocationTests(CliCase):
    """A hook or `rebase --exec` must never redirect private commits to the project repository."""

    def setUp(self):
        super().setUp()
        self.cli("init-home")
        self.project = init_repo(self.base / "project")
        write(self.project / "code.txt", "code\n")
        self.project_head = commit_all(self.project)
        self.hook_env = {**self.env, "GIT_DIR": str(self.project / ".git"), "GIT_WORK_TREE": str(self.project),
                         "GIT_INDEX_FILE": str(self.project / ".git/index"), "GIT_PREFIX": ""}

    def assert_project_untouched(self):
        self.assertEqual(git(self.project, "rev-parse", "HEAD"), self.project_head)
        self.assertEqual(git(self.project, "status", "--porcelain"), "")

    def test_learn_and_global_rules_commit_to_the_home(self):
        self.cli("learn", "from-hook", "-m", "Synthetic lesson.", env=self.hook_env)
        self.assertIn("from-hook", git(self.home, "log", "-1", "--format=%s"))
        self.cli("rules", "add", "--global", "--yes", "Prefer synthetic examples.", env=self.hook_env)
        self.assertEqual(git(self.home, "log", "-1", "--format=%s"), "rules: add a user rule")
        self.assertEqual(git(self.home, "diff", "HEAD", "--name-only"), "")
        self.assert_project_untouched()

    def test_apply_uses_the_home_index(self):
        path = self.home / "library.md"
        before = path.read_bytes()
        path.write_bytes(before + b"Synthetic entry.\n")
        write(self.home / "learning/proposals/entry.patch", git(self.home, "diff") + "\n")
        path.write_bytes(before)
        self.cli("apply", "--yes", "--no-sync", "entry.patch", env=self.hook_env)
        self.assertEqual(path.read_bytes(), before + b"Synthetic entry.\n")
        self.assertEqual(git(self.home, "log", "-1", "--format=%s"), "apply: entry")
        self.assert_project_untouched()

    def test_clean_environment_covers_every_location_variable(self):
        names = {"GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY",
                 "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_SUPER_PREFIX", "GIT_NAMESPACE", "GIT_PREFIX",
                 "GIT_QUARANTINE_PATH"}
        with patch.dict(os.environ, {**dict.fromkeys(names, "decoy"), "GIT_AUTHOR_NAME": "Sam"}):
            env = common.clean_git_env()
        self.assertFalse(names & env.keys())
        self.assertEqual(env["GIT_AUTHOR_NAME"], "Sam")

    def test_evolution_observer_ignores_the_calling_repository(self):
        with patch.dict(os.environ, {"GIT_DIR": str(self.project / ".git")}):
            bare = self.base / "observer.git"
            bare.mkdir()
            framework_evolution._git(["init", "--bare", "--quiet", "."], cwd=bare, timeout=30)
            used = framework_evolution._git(["rev-parse", "--absolute-git-dir"], cwd=bare, timeout=30)
        self.assertEqual(Path(used).resolve(), bare)


class StdioAndIdentityTests(CliCase):
    def test_redirected_streams_use_utf8_under_a_legacy_code_page(self):
        env = {**self.env, "PYTHONUTF8": "0", "PYTHONIOENCODING": "cp1252"}
        started = self.cli("start", "demo", "--name", "\u092e\u0940\u0928\u093e \u2713", "--yes", "--no-sync", env=env)
        started.stdout.decode("utf-8")
        text = "Lecci\u00f3n: se\u00f1al \u2713 \u2192 \u092e\u0940\u0928\u093e\n"
        saved = self.cli("learn", "utf8", env=env, input=text.encode("utf-8"))
        lesson = Path(saved.stdout.decode("utf-8").splitlines()[-1])
        self.assertTrue(lesson.read_bytes().endswith(text.encode("utf-8")))
        rule = "Usar se\u00f1ales \u2713."
        self.cli("rules", "add", "--global", "--yes", rule, env=env)
        self.assertIn(rule, (self.home / "rules/user.md").read_text(encoding="utf-8"))

    def test_invalid_utf8_input_is_rejected_instead_of_saved_garbled(self):
        result = self.cli("learn", "broken", env={**self.env, "PYTHONIOENCODING": "cp1252"},
                          input=b"se\xf1al\n", code=1)
        self.assertNotIn(b"Traceback", result.stderr)

    def test_streams_without_reconfigure_are_accepted(self):
        with patch.object(sys, "stdin", io.StringIO()), patch.object(sys, "stdout", io.StringIO()), \
                patch.object(sys, "stderr", None):
            cli._utf8_stdio()

    def test_user_id_without_a_passwd_entry(self):
        with patch.dict(os.environ, {}, clear=True), \
                patch.object(common.getpass, "getuser", side_effect=KeyError("getpwuid(): uid not found: 4242")), \
                patch.object(common.os, "getuid", return_value=4242, create=True):
            self.assertEqual(common.human(), "uid-4242")
            self.assertEqual(common.author(), "uid-4242")
            os.environ["USER"] = "sam"
            self.assertEqual(common.human(), "sam")

    def test_main_reports_a_missing_passwd_entry_but_not_other_key_errors(self):
        def failing(error):
            args = SimpleNamespace(run=lambda _: (_ for _ in ()).throw(error))
            return patch.object(cli, "build_parser", return_value=SimpleNamespace(parse_args=lambda _: args))

        with failing(KeyError("getpwuid(): uid not found: 4242")), \
                contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(cli.main(), 1)
        self.assertIn("no passwd entry", err.getvalue())
        with failing(KeyError("bug")), self.assertRaises(KeyError):
            cli.main()

    def test_an_error_is_the_last_line_when_both_streams_go_to_one_pipe(self):
        write(self.base / "app/package.json", "{}\n")
        write(self.base / "app-context", "a file in the place of the folder\n")
        done = subprocess.run([sys.executable, str(ROOT / "tools/bin/wayslate"), "start", str(self.base / "app"), "--yes", "--no-sync"],
                              env=isolated_env(self.base), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 1)
        lines = done.stdout.splitlines()
        self.assertTrue(lines[-1].startswith("wayslate: "), lines[-3:])
        self.assertLess(lines.index("Setting up Wayslate..."), len(lines) - 1)

    def test_a_person_can_stop_a_question_and_nothing_was_written(self):
        env = {**isolated_env(self.base), "WAYSLATE_HOME": str(self.base / "new-home")}
        terminal = SimpleNamespace(isatty=lambda: True)
        with patch.dict(os.environ, env, clear=True), patch.object(sys, "argv", ["wayslate", "start", str(self.base / "notes")]), \
                patch.object(sys, "stdin", terminal), patch("builtins.input", side_effect=KeyboardInterrupt), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(cli.main(), 130)
        self.assertEqual(err.getvalue(), "\nwayslate: stopped\n")
        self.assertFalse((self.base / "new-home").exists() or (self.base / "notes").exists())

    def test_no_command_shows_the_guide(self):
        with patch.object(sys, "argv", ["wayslate"]), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(cli.main(), 2)
        self.assertIn("wayslate start ~/my-project", out.getvalue())

    def test_author_keeps_combining_marks(self):
        def author(name):
            with patch.dict(os.environ, {"WAYSLATE_HUMAN": name}):
                return common.author()

        for left, right in (("\u092e\u0940\u0928\u093e", "\u092e\u094b\u0928\u093e"),
                            ("\u0928\u0947\u0939\u093e", "\u0928\u094b\u0939\u093e")):
            with self.subTest(left=left):
                self.assertEqual(author(left), unicodedata.normalize("NFC", left))
                self.assertNotEqual(author(left), author(right))
        self.assertEqual(author("Sam Lee/../x"), "Sam_Lee_.._x")
        self.assertEqual(author("\u0940\u093e"), "user")

    def test_ci_exercises_the_windows_code_page(self):
        workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        step = workflow.split("Verify piped UTF-8 on Windows", 1)[1].split("- name:", 1)[0]
        self.assertIn("runner.os == 'Windows'", step)
        self.assertIn('PYTHONUTF8: "0"', step)
        self.assertIn("wayslate learn", step)


class BundledRootTests(TempCase):
    def kit(self, prefix):
        write(prefix / "share/wayslate/core/CORE_RULES.md", "rules\n")
        return prefix / "share/wayslate"

    def resolve(self, module, data):
        with patch.object(common, "__file__", str(module)), \
                patch.object(common.sys, "prefix", str(self.base / "usr")), \
                patch.object(common.site, "USER_BASE", None), \
                patch("sysconfig.get_path", return_value=str(data)):
            return common.bundled_root()

    def test_debian_system_pip(self):
        kit = self.kit(self.base / "usr/local")
        module = self.base / "elsewhere/a/b/c/wayslate/common.py"
        self.assertEqual(self.resolve(module, self.base / "usr/local"), kit)

    def test_custom_prefix_wins_over_an_older_system_copy(self):
        self.kit(self.base / "usr")
        kit = self.kit(self.base / "opt/tool")
        module = self.base / "opt/tool/lib/python3.12/site-packages/wayslate/common.py"
        self.assertEqual(self.resolve(module, self.base / "usr/local"), kit)


class UpgradeAndLearnTests(CliCase):
    def setUp(self):
        super().setUp()
        self.cli("init-home")
        self.enterContext(patch.dict(os.environ, self.env, clear=True))
        self.skill = self.home / "skills/diagnose"

    def failing_hook(self):
        hook = write(self.home / ".git/hooks/pre-commit", "#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        return hook

    def test_linked_skill_tree_is_skipped_and_the_rest_is_upgraded(self):
        symlink(self.skill / "notes.md", self.home / "library.md")
        write(self.home / "rules/core.md", "outdated\n")
        for force in (False, True):
            with self.subTest(force=force):
                report = upgrade.upgrade_home(self.home, force=force)
                self.assertIn("skills/diagnose", report["skipped_modified"])
                self.assertTrue((self.skill / "notes.md").is_symlink())
        self.assertNotEqual((self.home / "rules/core.md").read_text(encoding="utf-8"), "outdated\n")
        (self.home / upgrade.STAMP_FILE).unlink()
        self.assertTrue(upgrade.record_seed_manifest(self.home))
        self.assertNotIn("skills/diagnose", upgrade.load_manifest(self.home)["entries"])

    def test_system_files_do_not_count_as_edits_and_are_not_committed(self):
        write(self.skill / ".DS_Store", "finder")
        write(self.skill / "scripts/__pycache__/x.pyc", "cache")
        report = upgrade.upgrade_home(self.home)
        self.assertNotIn("skills/diagnose", report["skipped_modified"])
        self.assertFalse(git(self.home, "ls-files", "skills/diagnose/.DS_Store", "skills/diagnose/scripts/__pycache__"))

    def test_failed_commit_is_unstaged_and_completed_by_the_next_upgrade(self):
        core = self.home / "rules/core.md"
        write(core, "outdated\n")
        commit_all(self.home)
        write(self.home / "draft.md", "personal\n")
        hook = self.failing_hook()
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertIn("rules/core.md", upgrade.upgrade_home(self.home)["updated"])
        self.assertIn("not committed", err.getvalue())
        self.assertEqual(git(self.home, "diff", "--cached", "--name-only"), "")
        hook.unlink()
        self.assertEqual(upgrade.upgrade_home(self.home)["updated"], [])
        self.assertEqual(git(self.home, "status", "--porcelain"), "?? draft.md")
        head = git(self.home, "rev-parse", "HEAD")
        upgrade.upgrade_home(self.home)
        self.assertEqual(git(self.home, "rev-parse", "HEAD"), head)

    def test_failed_learn_commit_does_not_block_apply(self):
        self.failing_hook()
        result = self.cli("learn", "unstaged", "-m", "Synthetic lesson.")
        self.assertIn(b"without a Git commit", result.stderr)
        self.assertEqual(git(self.home, "diff", "--cached", "--name-only"), "")
        self.assertEqual(len(list((self.home / "learning/inbox").glob("*-unstaged.md"))), 1)


class RolloutCase(TempCase):
    def setUp(self):
        super().setUp()
        self.registry = self.base / "adoptions.json"

    def consumer(self, name="consumer", *, lock=None, toml=None, files=()):
        repo = init_repo(self.base / name)
        write(repo / "context.md", "# Context\n")
        if lock is not None:
            write(repo / "framework/upstream.lock.json", json.dumps(lock, indent=2) + "\n")
        if toml is not None:
            write(repo / "CONTEXT.toml", toml)
        for rel, text in files:
            write(repo / rel, text)
        commit_all(repo)
        return repo

    @staticmethod
    def lock(version="0.12.0", **extra):
        return {"version": 1, "framework": "wayslate", "framework_version": version,
                "upstream_ref": OLD_COMMIT[:7], "upstream_commit": OLD_COMMIT, **extra}

    def rollout(self, repo, *, entry=None, policy=None, **options):
        row = {"repository_id": "consumer", "repository": "example/consumer", "local_path": str(repo),
               "default_branch": "main", "status": "active", "scope": "personal", "excluded": False,
               "merge_policy": "pr_only", "adopted_version": "0.12.0", **(entry or {})}
        row = {key: value for key, value in row.items() if value is not None}
        write(self.registry, json.dumps({
            "version": 1, "framework": "wayslate", "updated_at": "2026-01-01",
            "upstream": {"repository": "example/wayslate", "branch": "main", "latest_version": KIT_VERSION,
                         "latest_commit": NEW_COMMIT, "published_tag": "v" + KIT_VERSION,
                         "published_at": "2025-01-01T00:00:00Z"},
            "policy": policy or {}, "adoptions": [row]}))
        settings = {"kit_root": ROOT, "target_commit": NEW_COMMIT, "no_push": True, **options}
        with patch.object(rollout_upgrade, "verify_release_checkout"):
            return rollout_upgrade.run_rollout(self.registry, **settings)["results"][0]

    def adoption(self):
        return json.loads(self.registry.read_text(encoding="utf-8"))["adoptions"][0]

    def assert_clean(self, repo, branch="main"):
        self.assertEqual(git(repo, "status", "--porcelain"), "")
        self.assertEqual(git(repo, "symbolic-ref", "--short", "HEAD"), branch)


class RolloutMetadataTests(RolloutCase):
    def test_context_toml_formats_are_rewritten_with_comments_and_line_endings(self):
        cases = {
            "literal": "[framework]\nversion = '0.12.0'\n",
            "comment": '[framework] # pin\n  version = "0.12.0"  # adopted\nupstream_commit = "%s"\n' % OLD_COMMIT,
            "crlf": '# top\r\n[framework]\r\nversion = "0.12.0" # adopted\r\n\r\n[other]\r\nversion = "0.12.0"\r\n',
            "inline": 'framework = { name = "wayslate", version = "0.12.0" } # pin\n',
            "dotted": 'framework.version = "0.12.0"\n',
            "spaced header": '[ framework ]\n"version" = "0.12.0"\n',
        }
        target = {"version": KIT_VERSION, "ref": NEW_COMMIT[:7], "commit": NEW_COMMIT, "license": "APACHE-2.0"}
        for name, text in cases.items():
            with self.subTest(name):
                updated, changed = rollout_upgrade._update_context_toml_framework(text, target=target)
                self.assertTrue(changed)
                self.assertEqual(updated, text.replace("0.12.0", KIT_VERSION, 1).replace(OLD_COMMIT, NEW_COMMIT))
                self.assertEqual(tomllib.loads(updated)["framework"]["version"], KIT_VERSION)

    def test_crlf_survives_a_real_rollout(self):
        text = 'version = 1\r\n\r\n[framework]\r\nversion = "0.12.0" # adopted\r\n'
        repo = self.consumer(toml=text)
        self.assertEqual(self.rollout(repo)["status"], "COMMITTED_LOCAL")
        self.assertEqual((repo / "CONTEXT.toml").read_bytes().decode(), text.replace("0.12.0", KIT_VERSION))

    def test_unsupported_metadata_is_never_reported_as_current(self):
        formats = {
            "multiline": '[framework]\nversion = """0.12.0"""\n',
            "decoy": '[framework]\nversion = """0.12.0"""\nnote = """\nversion = "0.12.0"\n"""\n',
        }
        for name, text in formats.items():
            repo = self.consumer(name.replace(" ", "-"), toml=text)
            for dry_run in (True, False):
                with self.subTest(name, dry_run=dry_run):
                    row = self.rollout(repo, dry_run=dry_run, update_registry=True)
                    self.assertEqual(row["status"], "PENDING_UNSUPPORTED_METADATA")
                    self.assertTrue(row["pending"])
                    self.assertEqual(self.adoption()["adopted_version"], "0.12.0")
                    self.assertEqual((repo / "CONTEXT.toml").read_text(encoding="utf-8"), text)
                    self.assert_clean(repo)
                    self.assertEqual(git(repo, "branch", "--list", "wayslate/*"), "")

    def test_lock_with_only_adoption_metadata_is_unsupported(self):
        repo = self.consumer(lock={"version": 1, "adoption": {"framework_version": "0.12.0"}})
        self.assertEqual(self.rollout(repo, dry_run=True)["status"], "PENDING_UNSUPPORTED_METADATA")

    def test_version_is_detected_again_after_writing(self):
        repo = self.consumer(lock=self.lock())
        before = (repo / "framework/upstream.lock.json").read_bytes()
        real = rollout_upgrade.detect_installed_version
        calls = []

        def stale(path):
            calls.append(path)
            return real(path) if len(calls) == 1 else {**real(path), "version": "0.12.0"}

        with patch.object(rollout_upgrade, "detect_installed_version", side_effect=stale):
            row = self.rollout(repo, update_registry=True)
        self.assertEqual(row["status"], "PENDING_UNSUPPORTED_METADATA")
        self.assertEqual(self.adoption()["adopted_version"], "0.12.0")
        self.assertEqual((repo / "framework/upstream.lock.json").read_bytes(), before)
        self.assert_clean(repo)

    def test_downgrade_is_refused(self):
        repo = self.consumer(lock=self.lock("99.0.0"))
        for dry_run in (True, False):
            row = self.rollout(repo, dry_run=dry_run, update_registry=True)
            self.assertEqual(row["status"], "PENDING_DOWNGRADE")
        self.assertEqual(self.adoption()["adopted_version"], "0.12.0")
        self.assert_clean(repo)

    def test_target_version_must_match_the_kit(self):
        repo = self.consumer(lock=self.lock())
        with self.assertRaisesRegex(ValueError, "does not match this kit"):
            self.rollout(repo, target_version="0.14.0")
        self.assert_clean(repo)
        self.assertEqual(self.rollout(repo, target_version=KIT_VERSION)["status"], "COMMITTED_LOCAL")

    def test_target_is_checked_against_the_registry_schema_before_any_change(self):
        repo = self.consumer(lock=self.lock())
        head = git(repo, "rev-parse", "HEAD")
        with self.assertRaisesRegex(ValueError, "latest_commit"):
            self.rollout(repo, target_commit="c" * 64, update_registry=True)
        self.assertEqual(git(repo, "rev-parse", "HEAD"), head)
        self.assert_clean(repo)

    def test_stale_lock_files_entries_need_manual_review(self):
        text = "old rules\n"
        shipped = hashlib.sha256((ROOT / "core/AUTHORITY.md").read_bytes()).hexdigest()
        repo = self.consumer(
            lock=self.lock(files={"legacy/rules.md": hashlib.sha256(text.encode()).hexdigest(),
                                  "core/AUTHORITY.md": shipped}),
            files=[("legacy/rules.md", text)])
        row = self.rollout(repo, dry_run=True)
        note = next(item for item in row["pending"] if "`files` entries" in item)
        self.assertIn("legacy/rules.md", note)
        self.assertNotIn("core/AUTHORITY.md", note)

    def test_registry_default_merge_policy_applies_when_an_entry_omits_it(self):
        repo = self.consumer(lock=self.lock())
        row = self.rollout(repo, entry={"merge_policy": None}, policy={"default_merge_policy": "auto_merge"},
                           dry_run=True)
        self.assertEqual((row["merge_policy"], row["status"]), ("auto_merge", "WOULD_AUTO_MERGE"))
        self.assertEqual(self.rollout(repo, entry={"merge_policy": None}, dry_run=True)["status"], "WOULD_OPEN_PR")

    def test_any_retired_development_pointer_is_removed(self):
        target = {"version": "1.0.0", "ref": "v1", "commit": NEW_COMMIT, "license": ""}
        for value, kept in (("example-org/old-workspace", False), (rollout_upgrade.UPSTREAM_REPOSITORY, True)):
            data = rollout_upgrade._update_lock_data(self.lock(development_repository=value), target=target,
                                                     today="2026-01-01")
            self.assertEqual("development_repository" in data, kept)

    def test_no_private_legacy_name_remains(self):
        name = "-".join(("ai", "context"))
        for rel in ("tools/rollout_upgrade.py", "tools/framework_evolution.py", "tests/test_rollout_upgrade.py",
                    "tests/framework/test_framework_evolution.py"):
            self.assertNotIn(name, (ROOT / rel).read_text(encoding="utf-8"), rel)


class TaskTemplateTests(RolloutCase):
    SOURCE = "templates/task-context.md"
    INSTALLED = "tasks/task-context.md"

    def migrate(self, blob, text):
        repo = self.consumer(lock=self.lock("0.18.0", blobs=[blob]), files=[(self.INSTALLED, text)])
        row = self.rollout(repo)
        self.assertEqual(row["status"], "COMMITTED_LOCAL", row)
        self.assertEqual((repo / self.INSTALLED).read_text(encoding="utf-8"),
                         (ROOT / self.SOURCE).read_text(encoding="utf-8") if "old" in text else text)
        lock = json.loads((repo / "framework/upstream.lock.json").read_text(encoding="utf-8"))
        return lock["blobs"][0]

    def test_legacy_entry_stays_editable_after_migration(self):
        old = "old template\n"
        blob = self.migrate({"path": self.SOURCE, "sha256": hashlib.sha256(old.encode()).hexdigest()}, old)
        self.assertEqual((blob["path"], blob["source"], blob["editable"]), (self.INSTALLED, self.SOURCE, True))

    def test_entry_migrated_without_the_flag_is_recognized_and_repaired(self):
        blob = self.migrate({"path": self.INSTALLED, "source": self.SOURCE,
                             "sha256": hashlib.sha256(b"template").hexdigest()}, "# My notes\n")
        self.assertIs(blob["editable"], True)

    def test_an_explicit_flag_is_respected(self):
        repo = self.consumer(lock=self.lock(blobs=[{
            "path": self.INSTALLED, "source": self.SOURCE, "editable": False,
            "sha256": hashlib.sha256(b"template").hexdigest()}]), files=[(self.INSTALLED, "# My notes\n")])
        self.assertEqual(self.rollout(repo)["status"], "PENDING_CONFLICT")


class RolloutGitTests(RolloutCase):
    PR = "https://example.invalid/pull/7"

    def with_origin(self, **settings):
        source = self.consumer("source", lock=self.lock(), **settings)
        self.bare = self.base / "origin.git"
        git(self.base, "clone", "-q", "--bare", str(source), str(self.bare))
        repo = self.base / "consumer"
        git(self.base, "clone", "-q", str(self.bare), str(repo))
        return init_repo(repo)

    @contextlib.contextmanager
    def gh(self, *, open_prs=None, create=0):
        """Stand in for the GitHub CLI. open_prs=None makes `gh pr list` fail, as it does offline."""
        real, calls = rollout_upgrade.run_cmd, []

        def run(cmd, **kwargs):
            if cmd[0] != "fake-gh":
                return real(cmd, **kwargs)
            calls.append(cmd[2])
            if cmd[2] == "create":
                return subprocess.CompletedProcess(cmd, create, self.PR + "\n", "")
            if cmd[2] == "list" and open_prs is not None:
                return subprocess.CompletedProcess(cmd, 0, json.dumps([{"url": url} for url in open_prs]), "")
            return subprocess.CompletedProcess(cmd, 1, "", "offline")

        with patch.object(rollout_upgrade.shutil, "which", return_value="fake-gh"), \
                patch.object(rollout_upgrade, "run_cmd", side_effect=run):
            yield calls

    def test_failed_commit_restores_every_written_file(self):
        old = "old conventions\n"
        repo = self.consumer(
            lock=self.lock(blobs=[{"path": "core/CONVENTIONS.md", "sha256": hashlib.sha256(old.encode()).hexdigest()}]),
            toml="[framework]\nversion = '0.12.0'\n", files=[("core/CONVENTIONS.md", old)])
        git(repo, "checkout", "-q", "-b", "feat/topic")
        write(repo / "topic.md", "topic\n")
        commit_all(repo)
        hook = write(repo / ".git/hooks/pre-commit", "#!/bin/sh\necho rejected >&2\nexit 1\n")
        hook.chmod(0o755)
        for _ in range(2):  # the second run must not find a dirty checkout
            row = self.rollout(repo)
            self.assertEqual(row["status"], "PENDING_COMMIT_ERROR", row)
            self.assert_clean(repo, "feat/topic")
            self.assertEqual((repo / "core/CONVENTIONS.md").read_text(encoding="utf-8"), old)
            self.assertEqual(git(repo, "branch", "--list", "wayslate/*"), "")
        hook.unlink()
        self.assertEqual(self.rollout(repo)["status"], "COMMITTED_LOCAL")

    def test_open_pr_returns_to_the_original_branch_and_survives_reruns(self):
        repo = self.with_origin()
        git(repo, "checkout", "-q", "-b", "feat/topic")
        with self.gh() as calls:
            row = self.rollout(repo, no_push=False, update_registry=True)
        self.assertEqual((row["status"], row["pr"], calls), ("PR_OPEN", self.PR, ["create"]))
        self.assert_clean(repo, "feat/topic")
        saved = self.adoption()
        self.assertEqual((saved["last_status"], saved["adopted_version"]), ("PR_OPEN", "0.12.0"))

        for label, open_prs in (("gh lists it", [self.PR]), ("gh is offline", None)):
            with self.subTest(label), self.gh(open_prs=open_prs) as calls:
                row = self.rollout(repo, entry=saved, no_push=False)
                self.assertEqual((row["status"], row["pr"], calls), ("PR_OPEN", self.PR, ["list"]))
                self.assert_clean(repo, "feat/topic")
        # A temporary clone has no local upgrade branch, only the one on origin.
        with self.gh(open_prs=[self.PR]):
            row = self.rollout(self.base / "missing", entry={"clone_url": str(self.bare)}, no_push=False)
        self.assertEqual(row["status"], "PR_OPEN")
        with self.gh(open_prs=[]):  # closed without merging
            self.assertEqual(self.rollout(repo, entry=saved, no_push=False)["status"], "PENDING_BRANCH_EXISTS")

    def test_failed_pr_creation_returns_to_the_original_branch(self):
        repo = self.with_origin()
        with self.gh(create=1):
            self.assertEqual(self.rollout(repo, no_push=False)["status"], "PENDING_PR_ERROR")
        self.assert_clean(repo)

    def test_base_behind_origin_stops_the_rollout(self):
        repo = self.with_origin()
        other = self.base / "other"
        git(self.base, "clone", "-q", str(self.bare), str(other))
        write(other / "new.md", "new\n")
        commit_all(other)
        git(other, "push", "-q", "origin", "main")
        tracking = git(repo, "rev-parse", "origin/main")
        self.assertEqual(self.rollout(repo, dry_run=True)["status"], "PENDING_BASE_BEHIND")
        self.assertEqual(git(repo, "rev-parse", "origin/main"), tracking)  # a dry run changes no refs
        self.assertEqual(self.rollout(repo)["status"], "PENDING_BASE_BEHIND")
        self.assert_clean(repo)
        git(repo, "merge", "-q", "--ff-only", "origin/main")
        self.assertEqual(self.rollout(repo)["status"], "COMMITTED_LOCAL")

    def test_unreachable_origin_blocks_a_push_but_not_a_local_run(self):
        repo = self.with_origin()
        git(repo, "remote", "set-url", "origin", str(self.base / "missing.git"))
        self.assertEqual(self.rollout(repo, no_push=False)["status"], "PENDING_FETCH_ERROR")
        self.assert_clean(repo)
        row = self.rollout(repo)
        self.assertEqual(row["status"], "COMMITTED_LOCAL")
        self.assertTrue(any("Could not reach origin" in item for item in row["pending"]))

    def test_inherited_git_location_does_not_redirect_the_rollout(self):
        repo = self.consumer(lock=self.lock())
        other = self.consumer("other")
        head = git(other, "rev-parse", "HEAD")
        with patch.dict(os.environ, {"GIT_DIR": str(other / ".git"), "GIT_WORK_TREE": str(other)}):
            self.assertEqual(self.rollout(repo)["status"], "COMMITTED_LOCAL")
        self.assertEqual(git(other, "rev-parse", "HEAD"), head)
        self.assertEqual(git(other, "branch", "--list", "wayslate/*"), "")


class ManifestMarkerTests(TempCase):
    def check(self, files, **env):
        root = Path(tempfile.mkdtemp(dir=self.base))
        write(root / "MANIFEST.toml", "schema = 1\n")
        for rel, text in files.items():
            write(root / rel, text)
        keep = {key: value for key, value in os.environ.items() if not key.startswith("WAYSLATE_PRIVATE_MARKERS")}
        with patch.dict(os.environ, {**keep, **env}, clear=True):
            return manifest_check.check_root(root)

    def test_configured_marker_file_must_be_readable(self):
        rc, output = self.check({}, WAYSLATE_PRIVATE_MARKERS_FILE=str(self.base / "missing.txt"))
        self.assertEqual(rc, 1)
        self.assertIn("WAYSLATE_PRIVATE_MARKERS_FILE", output)
        self.assertEqual(self.check({}, WAYSLATE_PRIVATE_MARKERS_FILE=str(self.base))[0], 1)
        self.assertEqual(self.check({}, WAYSLATE_PRIVATE_MARKERS_FILE="")[0], 0)

    def test_markers_next_to_symbols_and_underscores(self):
        listed = write(self.base / "markers.txt", "# comment\nacmecorp\nacme\n@example-handle\n")
        for env in ({"WAYSLATE_PRIVATE_MARKERS": "acmecorp|acme|@example-handle"},
                    {"WAYSLATE_PRIVATE_MARKERS_FILE": str(listed)}):
            for text in ("ping @acmecorp now", "db acme_prod", "ACME", "ask @example-handle."):
                with self.subTest(env=env, text=text):
                    self.assertEqual(self.check({"notes.txt": text + "\n"}, **env)[0], 1)
            self.assertEqual(self.check({"notes.txt": "acmes and pacme\n"}, **env)[0], 0)

    def test_file_paths_are_scanned_without_repeating_the_marker(self):
        for rel in ("clients/acme_plan.md", "acme/image.bin", "tests/acme-fixture.txt"):
            with self.subTest(rel):
                rc, output = self.check({rel: "clean\n"}, WAYSLATE_PRIVATE_MARKERS="acme")
                self.assertEqual(rc, 1)
                self.assertIn("file path: ", output)
                self.assertNotIn("acme", output)


class RouteContextTests(TempCase):
    def registry(self, body):
        write(self.base / "repo/inside.md", "x\n")
        write(self.base / "outside.md", "x\n")
        write(self.base / "repo/CONTEXT.toml", body)
        root = self.base / "repo"
        return route_context.load_registry(root), root

    def test_paths_outside_the_repository_are_rejected(self):
        outside = (self.base / "outside.md").as_posix()
        for rel in ("../outside.md", "/etc/passwd", outside, "C:/Windows/win.ini"):
            for field in (f'startup = ["{rel}"]', f'readme = "{rel}"',
                          f'startup = ["inside.md"]\nroutes = {{ notes = "{rel}" }}'):
                with self.subTest(field):
                    registry, root = self.registry(f'[[projects]]\nid = "demo"\n{field}\n')
                    errors = route_context.check_registry(registry, root=root)
                    self.assertTrue(any("outside the repository" in error for error in errors), errors)
                    project = route_context.explicit_project(registry, "demo")
                    with self.assertRaisesRegex(RuntimeError, "outside the repository"):
                        route_context.result_for(registry, *project, "demo", root=root)
                    if "readme" not in field:
                        self.assertTrue(any("outside the repository" in item["message"]
                                            for item in context_lint.check_registry(root)))

    def test_link_that_leaves_the_repository_is_rejected(self):
        registry, root = self.registry('[[projects]]\nid = "demo"\nstartup = ["link.md"]\n')
        symlink(root / "link.md", self.base / "outside.md")
        self.assertTrue(any("outside" in error for error in route_context.check_registry(registry, root=root)))

    def test_contained_paths_still_pass(self):
        registry, root = self.registry('[[projects]]\nid = "demo"\nstartup = ["inside.md"]\n')
        self.assertEqual(route_context.check_registry(registry, root=root), [])
        project = route_context.explicit_project(registry, "demo")
        self.assertEqual(route_context.result_for(registry, *project, "demo", root=root)["startup"], ["inside.md"])

    def test_topic_aliases_share_the_project_namespace(self):
        def topic(name, alias):
            return (f'[[topics]]\nid = "{name}"\nlabel = "{name}"\naliases = ["{alias}"]\ncard = "inside.md"\n'
                    'truth = "inside.md"\nentry = "inside.md"\n')

        project = '[[projects]]\nid = "ledger"\naliases = ["Stock list"]\nstartup = ["inside.md"]\n'
        for body, collides in ((project + topic("inventory", "stock-list"), True),
                               (topic("one", "stock list") + topic("two", "Stock List"), True),
                               (project + topic("inventory", "shelves"), False)):
            with self.subTest(body):
                registry, root = self.registry(body)
                errors = route_context.check_registry(registry, root=root)
                self.assertEqual(any("duplicate alias" in error for error in errors), collides, errors)


class ContextLintLinkTests(TempCase):
    def links(self, text):
        write(self.base / "c.md", "x\n")
        write(self.base / "my notes (v1).md", "x\n")
        write(self.base / "AI_BOOTSTRAP.md", text)
        return ([item["message"] for item in context_lint.check_links(self.base)],
                [item["message"] for item in context_lint.check_bootstrap_targets(self.base, None)])

    def test_valid_links_are_not_reported(self):
        for text in ('[a](c.md "Title")', "[a](c.md 'Title')", '[a](c.md "Title (v1)")', "[a](my%20notes%20(v1).md)",
                     "[a](<my notes (v1).md>)", "[a](c.md#part)", "[a](c.md?plain=1)", "[a](tel:+15550100)",
                     "[a](sms:+15550100)", "[a](mailto:sam@example.invalid)", "[a](//example.invalid/x)",
                     "```md\n[a](missing.md)\n```", "~~~\n```\n[a](missing.md)\n~~~", "- item\n  ```\n  [a](missing.md)\n  ```",
                     "````\n```\n[a](missing.md)\n````", "Write `[a](missing.md)` here."):
            with self.subTest(text):
                self.assertEqual(self.links(text + "\n"), ([], []))

    def test_broken_links_are_still_reported(self):
        for text in ("[a](missing.md)", '[a](missing.md "Title")', "[`code`](missing.md)",
                     "```\nexample\n```\n[a](missing.md)", "[a](missing%20file.md)"):
            with self.subTest(text):
                links, bootstrap = self.links(text + "\n")
                self.assertEqual((len(links), len(bootstrap)), (1, 1), (links, bootstrap))


class EvolutionManifestTests(TempCase):
    def manifest(self, **changes):
        return {"channel_id": "wayslate-framework-evolution", "generation": 2, "features": ["one"],
                "source": {"transport_ref": "framework-evolution"}, **changes}

    def test_features_must_be_a_list_of_strings(self):
        for features in (None, "one", {"one": True}, [{"id": "one"}], [None], [""], [["one"]]):
            with self.subTest(features=features):
                with self.assertRaisesRegex(framework_evolution.EvolutionError, "features"):
                    framework_evolution.validate_manifest(self.manifest(features=features))
                write(self.base / "framework/evolution.json", json.dumps(self.manifest(features=features)))
                result = subprocess.run(
                    [sys.executable, str(ROOT / "tools/framework_evolution.py"), "--root", str(self.base), "classify",
                     "--adopted-generation", "1", "--candidate-feature", "one"], capture_output=True, text=True)
                self.assertEqual(result.returncode, 1)
                self.assertEqual(json.loads(result.stdout)["status"], "FAIL_CLOSED")
        framework_evolution.validate_manifest(self.manifest())

    def test_channel_id_accepts_older_names_but_not_other_channels(self):
        framework_evolution.validate_manifest(self.manifest(channel_id="legacy-framework-evolution"))
        for channel in ("framework-evolution", "other-channel", None, "x-framework-evolution\n"):
            with self.subTest(channel=channel), self.assertRaises(framework_evolution.EvolutionError):
                framework_evolution.validate_manifest(self.manifest(channel_id=channel))


@unittest.skipUnless(shutil.which("git"), "Git is required")
class TeamStatusTests(TempCase):
    def setUp(self):
        super().setUp()
        self.repo = init_repo(self.base / "team")
        write(self.repo / "shared.txt", "shared\n")
        commit_all(self.repo)
        git(self.repo, "checkout", "-q", "-b", "user/carol/topic")

    def status(self, *args, code=0):
        import argparse

        parser = argparse.ArgumentParser()
        team_status.register(parser.add_subparsers())
        with contextlib.redirect_stdout(io.StringIO()) as out:
            options = parser.parse_args(["team-status", "--repo", str(self.repo), "--json", *args])
            self.assertEqual(options.run(options), code)
        return json.loads(out.getvalue())

    def commit_receipt(self, user):
        value = team.make_receipt(user_id=user, epoch=1, updated_at="2026-01-01T00:00:00Z", active_task="",
                                  branch="user/carol/topic")
        write(self.repo / "receipts/carol.json", json.dumps(value))
        commit_all(self.repo)

    def test_topic_branch_uses_its_owner_receipt(self):
        self.commit_receipt("carol")
        row = self.status("--receipt", "receipts/{user}.json")["branches"][0]
        self.assertEqual((row["receipt_path"], row["receipt_status"]), ("receipts/carol.json", "OK"))

    def test_receipt_from_another_user_is_invalid(self):
        self.commit_receipt("dave")
        row = self.status("--receipt", "receipts/{user}.json", code=1)["branches"][0]
        self.assertEqual(row["receipt_status"], "INVALID")
        self.assertIn("does not match branch owner", row["receipt_error"])
        self.assertNotIn("receipt", row)

    def test_omitted_task_keeps_the_previous_one(self):
        write_receipt = ("--write-receipt", "receipts/carol.json", "--user", "carol")
        self.assertEqual(self.status(*write_receipt, "--epoch", "1")["active_task"], "active-work")
        self.assertEqual(self.status(*write_receipt, "--epoch", "2", "--task", "Draft plan")["active_task"], "Draft plan")
        self.assertEqual(self.status(*write_receipt, "--epoch", "3")["active_task"], "Draft plan")


if __name__ == "__main__":
    unittest.main()
