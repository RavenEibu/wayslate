"""Workspace, validator, encoding and locking fixes before 0.21.0. Every case runs in a disposable home."""
import argparse
import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch

from tests._env import isolated_env

ROOT = Path(__file__).resolve().parents[1]
BIN = ROOT / "tools/bin/wayslate"
BOM = b"\xef\xbb\xbf"
# The AI_BOOTSTRAP text of the Lite prompt in START_WITH_AI.md, normalized by init_project._meaningful_lines.
STARTER_SHA256 = "edcd8436ee9f62f9c41011722ced47255368d2a0a0c782912bc3600ee0da449a"
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "examples/storage-connector")]

import context_doctor
import context_lint
import rollout_upgrade
import route_context
import storage_connector_drivers
from wayslate import (apply, check, client_config, common, floor, goal, init_project, lang, mcp_server, review,
                      standing_rules, start)

VALIDATORS = ("context_doctor.py", "context_lint.py", "route_context.py", "manifest_check.py")
# What those four import from their own folder.
SIBLINGS = ("profile_fit.py", "secret_patterns.py", "storage_connector.py", "structured_index_check.py", "upstream_lock.py")


class Fixture(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.env = isolated_env(self.base)
        self.enterContext(patch.dict(os.environ, self.env, clear=True))
        self.home, self.account = self.base / "home", self.base / "account"

    def write(self, files):
        for name, text in files.items():
            path = self.base / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))

    def cli(self, *args, code=0, cwd=None, **options):
        result = subprocess.run([sys.executable, str(BIN), *map(str, args)], env=self.env, cwd=cwd or self.base,
                                capture_output=True, text=True, encoding="utf-8", **options)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result

    def start(self, folder, *args, **options):
        return self.cli("start", folder, "--yes", "--no-sync", "--owner", "Sam", *args, **options)

    def git(self, root, *args):
        return subprocess.run(["git", "-C", str(root), *args], env=self.env, check=True, capture_output=True,
                              text=True, encoding="utf-8").stdout.strip()


class ValidatorProcess(Fixture):
    def test_validators_run_in_utf_8_whatever_the_code_page(self):
        with patch.object(check.subprocess, "run") as run:
            run.return_value = subprocess.CompletedProcess([], 0, "", "")
            check._run_tool(ROOT / "tools/context_lint.py", [], self.base)
        command, options = run.call_args.args[0], run.call_args.kwargs
        self.assertEqual(command[1:5], ["-I", "-X", "utf8", "-B"])
        self.assertEqual((options["encoding"], options["errors"]), ("utf-8", "replace"))
        self.assertNotIn("text", options)

    def test_a_file_name_in_another_script_is_reported(self):
        self.start(self.base / "notes")
        self.write({"notes/計画.md": "[plan](missing.md)\n"})
        report = json.loads(self.cli("check", self.base / "notes", "--json").stdout)
        self.assertEqual(report["status"], "PASS")
        self.assertIn("計画.md", " ".join(item["stdout"] for item in report["checks"]))

    def test_a_folder_without_context_gets_no_pass(self):
        def status(folder, code=0):
            return json.loads(self.cli("check", folder, "--json", code=code).stdout)

        self.write({"app/README.md": "# App\n"})
        report = status(self.base / "app")
        self.assertEqual(report["status"], "NO_CONTEXT")
        self.assertIn("Set it up with `wayslate start .`", report["next"])
        self.assertIn("as app-context", report["next"])
        self.write({"app/storage-connector.json": "{"})  # what the general checks find still counts
        self.assertEqual(status(self.base / "app", code=1)["status"], "FAIL")
        self.cli("init-home")
        self.assertEqual(status(self.home)["status"], "PASS")

    def test_a_subfolder_is_checked_with_the_workspace_around_it(self):
        workspace = self.base / "notes"
        self.start(workspace)
        self.write({"notes/Tasks/deep/x.md": "x\n", "notes/RULES.md": "[gone](missing.md)\n"})
        for folder in (workspace, workspace / "Tasks/deep"):
            report = json.loads(self.cli("check", folder, "--json").stdout)
            self.assertEqual((report["repo"], report["status"]), (str(workspace), "PASS"))
            self.assertIn("missing.md", " ".join(item["stdout"] for item in report["checks"]))
        shown = self.cli("check", workspace / "Tasks/deep").stdout
        self.assertIn(f"This folder belongs to the workspace {workspace}, so that is what was checked", shown)
        self.write({"notes/Tasks/deep/CONTEXT.toml": '[pr_check]\nprotect = ["x.md"]\n'})  # settings are no workspace
        self.assertEqual(self.cli("check", workspace / "Tasks/deep").stdout, shown)
        # A repository of its own inside it is another project.
        subprocess.run(["git", "init", "-q", str(workspace / "Tasks/app")], check=True)
        report = json.loads(self.cli("check", workspace / "Tasks/app", "--json").stdout)
        self.assertEqual((report["repo"], report["status"]), (str(workspace / "Tasks/app"), "NO_CONTEXT"))

    def test_ci_checks_such_a_name_with_the_windows_code_page(self):
        workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        step = workflow.split("non-Latin file names on Windows", 1)[1].split("- name:", 1)[0]
        for text in ("runner.os == 'Windows'", 'PYTHONUTF8: "0"', "wayslate check", "\\u8a08\\u753b.md"):
            self.assertIn(text, step)


class Standalone(Fixture):
    """The validators also travel alone, under `python -I` and without the wayslate package."""

    def setUp(self):
        super().setUp()
        self.tools = self.base / "kit/tools"
        self.tools.mkdir(parents=True)
        for name in (*VALIDATORS, *SIBLINGS):
            shutil.copy(ROOT / "tools" / name, self.tools / name)
        shutil.copytree(ROOT / "contracts", self.base / "kit/contracts")

    def run_tool(self, name, *args, code=0):
        result = subprocess.run([sys.executable, "-I", "-X", "utf8", "-B", str(self.tools / name), *map(str, args)],
                                cwd=self.base, env=self.env, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result.stdout

    def test_every_validator_starts_without_the_package(self):
        probe = subprocess.run([sys.executable, "-I", "-c", "import wayslate"], cwd=self.base, capture_output=True)
        if probe.returncode == 0:
            self.skipTest("wayslate is installed in this interpreter")
        self.assertFalse((self.tools / "wayslate").exists())
        for name in VALIDATORS:
            self.assertIn("usage:", self.run_tool(name, "--help"))

    def test_fixes_hold_without_the_package(self):
        self.start(self.base / "ws")
        self.write({
            "ws/CONTEXT.toml": BOM + (self.base / "ws/CONTEXT.toml").read_bytes()
                               + '\n[aliases]\n"庭の計画" = "ws"\n'.encode("utf-8"),
            "ws/node_modules/pkg/README.md": "[gone](missing.md)\n",
            "ws/node_modules/pkg/connector.json": "{broken",
            "ws/note.md": "<!-- [draft](missing.md) -->\n",
        })
        self.assertIn("OK: no mechanical context lint findings", self.run_tool("context_lint.py", "--root", self.base / "ws"))
        self.assertIn("0 findings", self.run_tool("context_doctor.py", self.base / "ws"))
        self.assertIn("ROUTING_CHECK=PASS", self.run_tool("route_context.py", "--root", self.base / "ws", "--check"))
        self.assertIn("PROJECT=ws", self.run_tool("route_context.py", "--root", self.base / "ws",
                                                  "--query", "来週の庭の計画はどこ"))


class ThirdPartyFolders(Fixture):
    def test_dependencies_never_fail_a_workspace(self):
        self.start(self.base / "app", "--layout", "inline")
        for folder in ("node_modules", "venv", ".venv", "lib/site-packages", "__pycache__", "deep/node_modules"):
            self.write({f"app/{folder}/pkg/README.md": "[gone](missing.md)\n-----BEGIN " + "PRIVATE KEY-----\n",
                        f"app/{folder}/pkg/connector.json": "{broken"})
        self.assertIn("WAYSLATE_CHECK=PASS", self.cli("check", self.base / "app").stdout)
        self.assertIn("0 findings", self.cli("doctor", self.base / "app").stdout)
        self.write({"app/docs/README.md": "[gone](missing.md)\n"})  # your own files are still checked
        self.assertIn("BROKEN_LOCAL_LINK", self.cli("doctor", self.base / "app").stdout)

    def test_a_workspace_inside_such_a_folder_is_checked(self):
        self.write({"venv/ws/a.md": "[gone](missing.md)\n"})
        self.assertEqual([finding["code"] for finding in context_lint.check_links(self.base / "venv/ws")],
                         ["BROKEN_LOCAL_LINK"])


@unittest.skipIf(os.name == "nt", "POSIX permissions")
class ApprovedStorage(Fixture):
    def test_commits_keep_permissions_and_new_files_get_the_usual_ones(self):
        self.addCleanup(os.umask, os.umask(0o022))
        root = self.base / "drive"
        self.write({"drive/doc.md": "one"})
        (root / "doc.md").chmod(0o664)
        os.environ.pop("CODEX_HOME")  # the CODEX_ prefix marks an agent session, which may not approve
        connector = storage_connector_drivers.open_connector({
            "schema_version": "wayslate-storage-connector/v1", "connector_id": "demo", "backend_type": "local_fs",
            "root_locator": str(root), "approval_mode": "proposal_folder", "write_policy": "approved_apply",
            "capabilities": {"versioning": False, "atomic_cas": True, "offline_cache": True, "branch_review": False,
                             "binary_attachments": True},
            "auth": {"mode": "none"}}, approval_state=self.base / "approvals")
        for proposal, target, mode in (("p", "doc.md", 0o664), ("q", "new.md", 0o644)):
            revision = connector.stat_revision(target)["revision"]
            connector.stage_proposal(proposal, "two")
            storage_connector_drivers.issue_approval_receipt(connector, proposal, target, expected_revision=revision,
                                                             confirm=lambda *_: True)
            connector.commit_approved(proposal, target, expected_revision=revision)
            self.assertEqual((root / target).read_text(encoding="utf-8"), "two")
            self.assertEqual(stat.S_IMODE((root / target).stat().st_mode), mode, target)
            self.assertEqual(stat.S_IMODE((root / "applied" / proposal).stat().st_mode), 0o644)


class GitEnvironment(Fixture):
    def test_validators_ignore_an_inherited_git_location(self):
        for name in ("ours", "other"):
            self.write({f"{name}/a.md": name})
            self.git(self.base / name, "init", "-q", "-b", name)
        # A second spelling only in the other repository's index must not be blamed on this one.
        self.write({"other/context.md": "x", "ours/CONTEXT.md": "x"})
        self.git(self.base / "other", "add", "-A")
        location = {name: str(self.base / "other/.git") for name in ("GIT_DIR", "GIT_COMMON_DIR")}
        location |= {"GIT_WORK_TREE": str(self.base / "other"), "GIT_INDEX_FILE": str(self.base / "other/.git/index"),
                     "GIT_OBJECT_DIRECTORY": str(self.base / "other/.git/objects")}
        with patch.dict(os.environ, location):
            self.assertEqual(context_doctor._git_readonly(self.base / "ours", "symbolic-ref", "--short", "HEAD"), "ours")
            self.assertFalse(set(location) & context_lint.clean_git_env().keys())
            # The fallback runs only without the wayslate package, so load the file that way.
            names = {"__name__": "standalone", "__file__": str(ROOT / "tools/context_lint.py"), "__package__": ""}
            with patch.dict(sys.modules, {"wayslate": None, "wayslate.common": None}):
                exec(compile((ROOT / "tools/context_lint.py").read_text(encoding="utf-8"), "context_lint", "exec"), names)
            self.assertIsNot(names["workspace_entries"], common.workspace_entries)
            self.assertIn("context.md", names["workspace_entries"](self.base / "ours"))
        self.assertEqual(context_lint.GIT_LOCATION_VARS, common.GIT_LOCATION_VARS)


class ByteOrderMarks(Fixture):
    LITE = '[framework]\r\nname = "wayslate"\r\nversion = "0.12.0"\r\n\r\n[[projects]]\r\nid = "a"\r\ncontext = "CONTEXT.md"\r\n'

    def test_edit_text_keeps_the_mark_the_line_endings_and_the_mode(self):
        for before, after in ((BOM + b"a\r\nb\r\n", BOM + b"a\r\nb\r\nc\r\n"), (b"a\nb\n", b"a\nb\nc\n"),
                              (b"a\r\nb\n", b"a\r\nb\nc\n"), (BOM, BOM + b"c\n")):
            path = self.base / "file"
            path.write_bytes(before)
            path.chmod(0o640)
            common.edit_text(path, lambda text: text + "c\n")
            self.assertEqual(path.read_bytes(), after)
            if os.name != "nt":
                self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o640)

    def test_registries_with_a_mark_are_read(self):
        self.write({"ws/CONTEXT.toml": BOM + b'profile = "lite"\nmode = "GIT_REVIEWED_TEAM"\n[[projects]]\nid = "a"\n'})
        folder = self.base / "ws"
        self.assertEqual(common.workspace_profile(folder), "lite")
        self.assertTrue(standing_rules.is_team(folder))
        self.assertEqual(route_context.load_registry(folder)["profile"], "lite")
        self.assertEqual(context_lint.load_registry(folder)[1], [])
        self.write({"home/config/autonomy.toml": BOM + b'[autonomy]\ndisabled_triggers = ["audit"]\n'})
        self.assertEqual(floor.disabled_triggers(root=self.home), {"audit"})
        self.write({"ws/CONTEXT.toml": b"\xff"})
        with self.assertRaises(RuntimeError):
            route_context.load_registry(folder)

    def test_a_lite_registry_keeps_its_mark_when_upgraded(self):
        self.start(self.base / "ws", "--profile", "lite")
        registry = self.base / "ws/CONTEXT.toml"
        registry.write_bytes(BOM + registry.read_bytes().replace(b"\n", b"\r\n"))
        self.start(self.base / "ws", "--profile", "full")
        raw = registry.read_bytes()
        self.assertTrue(raw.startswith(BOM))
        self.assertEqual(raw.count(b"\n"), raw.count(b"\r\n"))
        self.assertNotIn("profile", tomllib.loads(raw.decode("utf-8-sig")))

    def test_home_configuration_with_a_mark_works_and_is_kept(self):
        self.write({"home/config/knowledge.toml": BOM + b"# Roots\r\n",
                    "home/config/humans.toml": BOM + b'[humans.sam]\r\nlanguage = "es"\r\n',
                    "app/package.json": "{}"})
        with contextlib.redirect_stdout(io.StringIO()) as shown:
            lang.run(argparse.Namespace(human=None, json=False))
        self.assertEqual(shown.getvalue().strip(), "es")
        self.start(self.base / "app", "--language", "pt")
        self.assertEqual(common.read_config("humans")["humans"]["sam"]["language"], "pt")
        for name in ("knowledge", "humans"):
            raw = (self.home / f"config/{name}.toml").read_bytes()
            self.assertTrue(raw.startswith(BOM), name)
            self.assertEqual(raw.count(b"\n"), raw.count(b"\r\n"), name)
        companions = self.home / ".wayslate-state/companions.toml"
        companions.write_bytes(BOM + companions.read_bytes())
        context = self.base / "app-context"
        self.assertEqual(common.companion_for(self.base / "app"), (self.base / "app", context))
        # Linking a second repository rewrites the registry of the context.
        registry = context / "CONTEXT.toml"
        registry.write_bytes(BOM + registry.read_bytes().replace(b"\n", b"\r\n"))
        self.write({"api/package.json": "{}"})
        self.assertEqual(start._link_code_source(context, "app", self.base / "api"), "created")
        raw = registry.read_bytes()
        self.assertTrue(raw.startswith(BOM))
        self.assertEqual(raw.count(b"\n"), raw.count(b"\r\n"))
        self.assertEqual([source["repository"] for source in common.read_toml(registry)["sources"]], ["app", "api"])
        self.assertIn("0 findings", self.cli("doctor", context, "--home").stdout.replace("1 findings", "0 findings"))

    def test_client_configuration_with_a_mark_is_edited_in_place(self):
        cases = (("claude-desktop", b'{\r\n  "theme": "dark"\r\n}\r\n'), ("codex", b'model = "x"\r\n'))
        for client, contents in cases:
            path = self.base / client
            path.write_bytes(BOM + contents)
            self.cli("mcp", "--install", client, "--config-path", path)
            raw = path.read_bytes()
            self.assertTrue(raw.startswith(BOM), client)
            text = raw.decode("utf-8-sig")
            data = tomllib.loads(text) if client == "codex" else json.loads(text)
            self.assertIn("wayslate", next(value for value in data.values() if isinstance(value, dict)))
            self.cli("mcp", "--uninstall", client, "--config-path", path)
            self.assertNotIn(b"wayslate", path.read_bytes())
        self.assertIn("wayslate", json.loads(client_config.edit_json("\ufeff", "x", {"a": 1}, jsonc=False)[1:])["x"])

    def test_rollout_reads_and_keeps_the_mark(self):
        target = {"version": "0.20.0", "ref": "", "commit": "", "license": ""}
        updated, changed = rollout_upgrade._update_context_toml_framework("\ufeff" + self.LITE, target=target)
        self.assertTrue(changed)
        self.assertEqual(updated, "\ufeff" + self.LITE.replace("0.12.0", "0.20.0"))
        self.assertEqual(rollout_upgrade._toml_version(updated), "0.20.0")
        self.write({"ws/CONTEXT.toml": BOM + self.LITE.encode()})
        self.assertEqual(rollout_upgrade.detect_installed_version(self.base / "ws")["version"], "0.12.0")


def lock_is_free(path):
    with path.open("a+b") as stream:
        try:
            if os.name == "nt":
                import msvcrt

                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return False
    return True


class OpenQuestions(Fixture):
    """A question that waits for a person must not hold the lock that every other command needs."""

    def setUp(self):
        super().setUp()
        self.cli("init-home", "--no-seed")
        self.lock = self.home / ".wayslate-state/home.lock"

    @contextlib.contextmanager
    def terminal(self, answer="y", meanwhile=None):
        asked = []

        def reply(question):
            asked.append(question)
            self.lock.parent.mkdir(exist_ok=True)
            self.assertTrue(lock_is_free(self.lock), "the lock is held while the question is open")
            if meanwhile:
                meanwhile()
            return answer

        class Screen(io.StringIO):
            def isatty(self):
                return True

        with patch.object(sys, "stdin", Screen()), contextlib.redirect_stdout(Screen()) as out, \
                contextlib.redirect_stderr(io.StringIO()), patch("builtins.input", reply):
            yield out
        self.assertEqual(len(asked), 1)

    def test_rules_add(self):
        rules, workspace = self.home / "rules/user.md", self.base / "ws"
        self.write({"ws/CONTEXT.toml": "version = 1\n"})
        with self.terminal():
            self.assertEqual(standing_rules.add("Use euros", workspace=None, confirmed=False), 0)
        self.assertIn("- Use euros", rules.read_text(encoding="utf-8"))
        with self.terminal():
            self.assertEqual(standing_rules.add("Prune in March", workspace=workspace, confirmed=False), 0)
        self.assertIn("- Prune in March", (workspace / "RULES.md").read_text(encoding="utf-8"))
        with self.terminal("n"):
            self.assertEqual(standing_rules.add("Never this", workspace=None, confirmed=False), 2)
        self.assertNotIn("Never this", rules.read_text(encoding="utf-8"))

    def test_rules_add_looks_again_after_the_answer(self):
        rules, workspace = self.home / "rules/user.md", self.base / "ws"
        self.write({"ws/CONTEXT.toml": "version = 1\n"})

        def another_session():
            with rules.open("a", encoding="utf-8") as stream:
                stream.write("- Use euros\n")

        with self.terminal(meanwhile=another_session) as shown:
            self.assertEqual(standing_rules.add("Use euros", workspace=None, confirmed=False), 0)
        self.assertIn("NOOP", shown.getvalue())
        self.assertEqual(rules.read_text(encoding="utf-8").count("Use euros"), 1)

        def becomes_a_team():
            self.write({"ws/CONTEXT.toml": 'mode = "GIT_REVIEWED_TEAM"\n'})

        with self.terminal(meanwhile=becomes_a_team), self.assertRaisesRegex(ValueError, "Nothing was saved"):
            standing_rules.add("Prune in March", workspace=workspace, confirmed=False)
        self.assertEqual([path.name for path in workspace.iterdir()], ["CONTEXT.toml"])

    def proposal(self):
        text = "From nobody\n\ndiff --git a/notes.md b/notes.md\nnew file mode 100644\n--- /dev/null\n+++ b/notes.md\n@@ -0,0 +1 @@\n+note\n"
        self.write({"home/learning/proposals/add.patch": text})
        return argparse.Namespace(patch="add.patch", yes=False, candidate=None, no_sync=True)

    def test_apply(self):
        arguments = self.proposal()
        with self.terminal("n"):
            self.assertEqual(apply.run(arguments), 2)

        def edited():
            self.write({"home/learning/proposals/add.patch": "other"})

        with self.terminal(meanwhile=edited), self.assertRaisesRegex(ValueError, "Nothing was applied"):
            apply.run(arguments)
        self.assertFalse((self.home / "notes.md").exists())
        self.proposal()

        def staged():
            self.write({"home/other.md": "x"})
            self.git(self.home, "add", "other.md")

        with self.terminal(meanwhile=staged):
            self.assertEqual(apply.run(arguments), 4)
        self.assertFalse((self.home / "notes.md").exists())
        self.git(self.home, "rm", "-q", "-f", "other.md")
        with self.terminal():
            self.assertEqual(apply.run(arguments), 0)
        self.assertEqual((self.home / "notes.md").read_text(encoding="utf-8"), "note\n")

    def test_review_decide(self):
        self.cli("learn", "slug", input="A lesson.\n")
        lesson, = (self.home / "learning/inbox").glob("*.md")
        candidate = json.loads(self.cli("review", "nominate", lesson.name, "--origin", "AI_DETECTED",
                                        "--ownership-level", "PROJECT", "--severity", "LOW").stdout)["candidate_id"]
        arguments = argparse.Namespace(action="decide", candidate_id=candidate, decision="KEEP_LOCAL", reason="Fine",
                                       patch=None, yes=False)

        def decided_elsewhere():
            self.cli("review", "decide", candidate, "REJECT", "--reason", "No", "--yes")

        with self.terminal(meanwhile=decided_elsewhere), self.assertRaisesRegex(ValueError, "Nothing was saved"):
            review.run(arguments)
        with self.terminal():
            self.assertEqual(review.run(arguments), 0)
        decisions = json.loads(self.cli("review", "history", candidate).stdout)["decisions"]
        self.assertEqual([item["decision"] for item in decisions], ["REJECT", "KEEP_LOCAL"])


class UnicodeRouting(Fixture):
    REGISTRY = {"projects": [
        {"id": "garden", "label": "庭の計画", "aliases": ["Jardín", "сад", "बगीचा", "정원"]},
        {"id": "python-notes", "label": "Python"}], "aliases": {"予算": "garden"}}

    def route(self, query):
        try:
            return route_context.resolve_project(self.REGISTRY, query, root=self.base)[0]
        except LookupError as error:
            return str(error).split(":")[0]

    def test_any_script_routes_and_whole_words_still_count(self):
        for query in ("来週の庭の計画はどこ", "庭の計画", "¿Dónde está el JARDIN?", "Где Сад?", "मेरा बगीचा कहाँ है",
                      "정원을 보여줘", "来月の予算を見せて"):
            self.assertEqual(self.route(query), "garden", query)
        for query in ("садовник", "jardinero", "庭", "pythonic", "बगीचावाला"):
            self.assertEqual(self.route(query), "UNKNOWN", query)
        self.assertEqual(self.route("用Python写代码"), "python-notes")

    def test_normalization(self):
        for value, expected in (("Ｗａｙｓｌａｔｅ", "wayslate"), ("Señal_ÚNICA", "senal unica"), ("STRASSE", "strasse"),
                                ("Straße", "strasse"), ("ｶﾞｲﾄﾞ", "ガイド"), ("Йога", "йога"), ("!?…", "")):
            self.assertEqual(route_context.normalize(value), expected)

    def test_a_project_in_another_script_passes_every_check(self):
        folder = self.base / "庭"
        self.start(folder, "--name", "庭の計画")
        with (folder / "CONTEXT.toml").open("a", encoding="utf-8", newline="\n") as stream:
            stream.write('\n[aliases]\n"予算" = "庭の計画"\n')
        self.assertIn("WAYSLATE_CHECK=PASS", self.cli("check", folder).stdout)
        found = json.loads(self.cli("route", "--root", folder, "--query", "来月の予算は", "--json").stdout)
        self.assertEqual((found["status"], found["label"]), ("RESOLVED", "庭の計画"))

    def test_aliases_without_letters_or_that_collide_are_still_refused(self):
        errors = route_context.extension_errors({"aliases": {"!!": "a", "計画": "b", "計画・": "c"}})
        self.assertEqual(len(errors), 2)
        self.assertIn("letter or digit", errors[0])
        self.assertIn("collides", errors[1])


class GoalProcesses(Fixture):
    def spawner(self):
        """A check whose real work runs in a grandchild, like `make test` or a shell pipeline."""
        self.write({
            "child.py": "import pathlib, time\nbeat = pathlib.Path('beat')\n"
                        "for _ in range(200):\n    beat.open('a').write('x')\n    time.sleep(0.1)\n",
            "parent.py": "import subprocess, sys\nsubprocess.Popen([sys.executable, 'child.py']).wait()\n"})
        return f'"{sys.executable}" parent.py && echo done'

    def assert_quiet(self):
        beat = self.base / "beat"
        self.assertTrue(beat.exists(), "the child never started")
        time.sleep(0.3)
        size = beat.stat().st_size
        time.sleep(0.5)
        self.assertEqual(beat.stat().st_size, size, "the child is still running")

    def test_a_timeout_ends_the_whole_group(self):
        started = time.monotonic()
        code, output = goal.run_command(self.spawner(), self.base, 3)
        self.assertEqual((code, output), (124, "Timed out after 3 seconds."))
        self.assertLess(time.monotonic() - started, 15)
        self.assert_quiet()

    def test_an_interruption_ends_it_too(self):
        real = subprocess.Popen.communicate

        def interrupted(process, *args, **options):
            if not (self.base / "beat").exists():
                while not (self.base / "beat").exists():
                    time.sleep(0.05)
                raise KeyboardInterrupt
            return real(process, *args, **options)

        with patch.object(subprocess.Popen, "communicate", interrupted), self.assertRaises(KeyboardInterrupt):
            goal.run_command(self.spawner(), self.base, 60)
        self.assert_quiet()

    @unittest.skipIf(os.name == "nt", "POSIX signals")
    def test_a_check_can_clean_up_first(self):
        self.write({"clean.py": "import pathlib, signal, sys, time\n"
                                "def stop(*_):\n    pathlib.Path('cleaned').touch()\n    sys.exit()\n"
                                "signal.signal(signal.SIGTERM, stop)\npathlib.Path('ready').touch()\ntime.sleep(30)\n"})
        self.assertEqual(goal.run_command(f'"{sys.executable}" clean.py; true', self.base, 2)[0], 124)
        self.assertTrue((self.base / "cleaned").exists())

    def test_ordinary_checks_are_unchanged(self):
        self.assertEqual(goal.run_command("echo ok", self.base, 30)[0], 0)
        self.assertEqual(goal.run_command("exit 3", self.base, 30)[0], 3)


class TeamMode(Fixture):
    KUBERNETES = '{"kind": "Deployment", "mode": ["rolling"]}'
    BROKEN = '{"deployment_id": "a", "context_registry": "CONTEXT.toml", "mode": "GIT_REVIEWED"}'

    def add(self, folder, code=0):
        return self.cli("rules", "add", "Prune in March", "--workspace", folder, "--yes", code=code)

    def test_a_deployment_file_of_another_tool_is_ignored_everywhere(self):
        for name, contents in (("k8s", self.KUBERNETES), ("text", '{"mode": "rolling"}'), ("list", "[1]")):
            self.write({f"{name}/deployment.json": contents, f"{name}/CONTEXT.toml": "version = 1\n"})
            folder = self.base / name
            self.assertIsNone(standing_rules.declared_mode(folder), name)
            self.assertIsNone(init_project.existing_mode(folder), name)
            self.assertIn("saved:", self.add(folder).stdout)

    def test_a_broken_wayslate_file_stops_setup_and_rules(self):
        for number, contents in enumerate(("{broken", self.BROKEN, '{"mode": "MY_TEAM"}')):
            folder = self.base / f"broken{number}"
            self.write({f"{folder.name}/deployment.json": contents})
            for command in (lambda: self.add(folder, code=1), lambda: self.start(folder, code=1),
                            lambda: self.cli("init", folder, "--name", "A", "--owner", "Sam", code=1)):
                self.assertIn("cannot tell whether this is a team workspace", command().stderr)
            self.assertEqual([path.name for path in folder.iterdir()], ["deployment.json"])

    def test_setup_honors_the_local_team_file(self):
        repo = self.base / "repo"
        repo.mkdir()
        self.git(repo, "init", "-q")
        self.write({"repo/.git/wayslate-team.toml":
                    'branch_prefix = "user/"\ntarget_branch = "main"\nremote = "origin"\n'})
        self.assertEqual(init_project.existing_mode(repo), "team")
        self.assertIn("would contradict it", self.start(repo, "--mode", "solo", code=1).stderr)
        self.start(repo, "--minimal")
        self.assertEqual(common.read_toml(repo / "CONTEXT.toml")["mode"], common.TEAM_MODE)
        self.assertIn("proposal:", self.add(repo).stdout)


class TriggerText(Fixture):
    def test_both_copies_name_both_switches(self):
        template = (ROOT / "core/AI_BOOTSTRAP.template.md").read_text(encoding="utf-8")
        section = floor.bootstrap_section()
        self.assertIn(section, template)
        for text in ("`[autonomy] disabled_triggers`", "`[learning] auto_triggers = false`",
                     "Skip this when `skill-forge` is off."):
            self.assertIn(text, section)
        for name in floor.LEARNING:
            self.assertIn(f"`{name}`", section.split("switches off", 2)[2].split("\n")[0])
        self.assertLessEqual(len(floor.render().encode()), floor.MAX_BYTES)
        self.assertLessEqual(len(floor.lite_bootstrap().encode()), floor.LITE_MAX_BYTES)


class DoctorFindings(Fixture):
    def test_encodings_and_binary_archives(self):
        accepted = ("open('a', encoding='utf-8-sig')", "open('a', encoding='utf_8')", "p.read_text(encoding='utf_8_sig')",
                    "tarfile.open('a', 'r:gz')", "zipfile.open('a')", "gzip.open('a')", "bz2.open('a', 'rb')",
                    "os.open('a', os.O_RDWR, 0o600)", "gzip.open('a', 'rt', encoding='utf-8')")
        for source in accepted:
            self.assertEqual(list(context_doctor.encoding_gaps(source)), [], source)
        for source in ("open('a')", "open('a', encoding='latin-1')", "p.read_text()", "io.open('a', 'w')",
                       "gzip.open('a', 'rt')", "p.open()"):
            self.assertEqual(list(context_doctor.encoding_gaps(source)), [1], source)

    def test_links_in_comments_are_not_links(self):
        text = ("<!-- [a](x.md) --> [kept](1.md)\n<!--\n[b](x.md)\n```\n-->\n[kept](2.md)\n"
                "`<!--` [kept](3.md)\n```\n<!--\n```\n[kept](4.md) <!-- open\n[c](x.md)\n")
        self.assertEqual(re.findall(r"\((.*?)\)", context_lint.markdown_prose(text)), ["1.md", "2.md", "3.md", "4.md"])
        self.assertEqual(len(context_lint.markdown_prose(text).split("\n")), len(text.splitlines()))

    def test_this_repository_has_no_findings(self):
        self.assertEqual(context_doctor.diagnose(ROOT), [])


class PortableToLite(Fixture):
    def setUp(self):
        super().setUp()
        page = (ROOT / "START_WITH_AI.md").read_text(encoding="utf-8")
        self.starter = page.split("\nAI_BOOTSTRAP:\n", 1)[1].split("\n```", 1)[0] + "\n"

    def adopt(self, name, bootstrap, *args):
        self.write({f"{name}/AI_BOOTSTRAP.md": bootstrap, f"{name}/CONTEXT.md": "# State\n", f"{name}/RULES.md": "- Mine\n"})
        shown = self.start(self.base / name, *args).stdout
        return (self.base / name / "AI_BOOTSTRAP.md").read_text(encoding="utf-8"), shown

    def test_an_untouched_starter_becomes_the_short_bootstrap(self):
        released = re.sub(r"/v[\d.]+/", "/v0.19.3/", self.starter)
        earlier = self.starter.replace("- a person or agent finishes a piece of work, or before commit: ", "- before commit: ")  # to 0.29.0
        self.assertNotEqual(earlier, self.starter)
        for number, text in enumerate((self.starter, released, earlier, "# AI_BOOTSTRAP\n\n" + self.starter,
                                       BOM + self.starter.replace("\n", "\r\n").encode())):
            self.assertGreater(len(self.starter.encode()), floor.LITE_MAX_BYTES)
            result, shown = self.adopt(f"ws{number}", text, "--profile", "lite")
            self.assertEqual(result, floor.lite_bootstrap())
            self.assertLessEqual(len(result.encode()), floor.LITE_MAX_BYTES)
            self.assertNotIn("Note:", shown.replace("Note: some provider", ""))
        self.assertIn("WAYSLATE_CHECK=PASS", self.cli("check", self.base / "ws0").stdout)

    def test_the_starter_text_is_pinned_apart_from_its_release(self):
        """Chats saved this text word for word, and only an exact match is replaced by the short bootstrap.

        If this fails, the prose changed: folders started with the earlier text stop being recognized. Teach
        `is_portable_starter` the earlier text first, and then change this digest. A new release number does not change it.
        """
        for release in ("v0.23.1", "v0.23.2", "v1.0.0"):
            text = re.sub(r"(?<=/RavenEibu/wayslate/)v[\d.]+(?=/)", release, self.starter)
            self.assertIn(f"/{release}/SKILLS_INDEX.md", text)
            self.assertTrue(init_project.is_portable_starter(text), release)
            lines = "\n".join(init_project._meaningful_lines(text))
            self.assertEqual(hashlib.sha256(lines.encode("utf-8")).hexdigest(), STARTER_SHA256, release)
        self.assertFalse(init_project.is_portable_starter(self.starter + "Call me Captain.\n"))

    def test_a_personal_line_is_kept_and_explained(self):
        for number, text in enumerate((self.starter + "Call me Captain.\n", "Garden plans.\n" + self.starter,
                                       self.starter.replace("- readiness check: `audit`\n", ""))):
            result, shown = self.adopt(f"ws{number}", text, "--profile", "lite")
            self.assertTrue(result.startswith(text), number)
            self.assertIn("it was kept", shown)
            self.assertIn("delete the file and run this command again", shown)
        (self.base / "ws0/AI_BOOTSTRAP.md").unlink()  # the advice in that note works
        self.start(self.base / "ws0")
        self.assertEqual((self.base / "ws0/AI_BOOTSTRAP.md").read_text(encoding="utf-8"), floor.lite_bootstrap())

    def test_the_full_profile_keeps_the_starter(self):
        result, _ = self.adopt("full", self.starter)
        self.assertTrue(result.startswith(self.starter))


class ClaudeConfigDir(Fixture):
    def test_the_variable_moves_skills_rules_logs_and_the_server_entry(self):
        chosen = self.base / "claude-work"
        chosen.mkdir()
        with patch.dict(os.environ, CLAUDE_CONFIG_DIR=str(chosen)):
            provider = common.resolve_providers(self.home, {})["claude"]
            self.assertEqual((provider.skills_dir, provider.rules_file, provider.session_log_dirs),
                             (chosen / "skills", chosen / "CLAUDE.md", (chosen / "projects",)))
            self.assertEqual(mcp_server._client_config_spec("claude-code")[0], chosen / ".claude.json")
        self.assertNotIn("claude", common.resolve_providers(self.home, {}))
        (self.account / ".claude").mkdir()
        self.assertEqual(common.resolve_providers(self.home, {})["claude"].skills_dir, self.account / ".claude/skills")
        self.assertEqual(mcp_server._client_config_spec("claude-code")[0], self.account / ".claude.json")

    def test_the_test_environment_never_inherits_it(self):
        with patch.dict(os.environ, CLAUDE_CONFIG_DIR="/real", CODEX_HOME="/real"):
            env = isolated_env(self.base)
        self.assertNotIn("CLAUDE_CONFIG_DIR", env)
        self.assertTrue(Path(env["CODEX_HOME"]).is_relative_to(self.base))


class SiteStyles(unittest.TestCase):
    def test_every_page_selector_names_a_real_page(self):
        used = set(re.findall(r'data-page="([^"]+)"', (ROOT / "site/css/style.css").read_text(encoding="utf-8")))
        pages = [*(ROOT / "site").glob("*.html"), *(ROOT / "site/docs").glob("*.html")]
        real = {name for page in pages for name in re.findall(r'data-page="([^"]+)"', page.read_text(encoding="utf-8"))}
        self.assertLessEqual(used, real)
        self.assertLessEqual({"doc-page", "docs-index"}, used)


if __name__ == "__main__":
    unittest.main()
