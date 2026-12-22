import json
import os
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

from tests._env import isolated_env

TOOLS = Path(__file__).resolve().parents[1] / "tools"


class CLI(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name).resolve()
        self.root = self.directory / "wayslate home"
        self.env = isolated_env(self.directory, wayslate_home=self.root)
        self.env["PYTHONPATH"] = str(TOOLS)
        self.cli("init-home")

    def cli(self, *args, data="", code=0, cwd=None):
        result = subprocess.run([sys.executable, "-m", "wayslate", *args], input=data,
                                cwd=cwd or self.directory, env=self.env, text=True, capture_output=True)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result

    def git(self, *args, code=0):
        result = subprocess.run(["git", "-C", str(self.root), *args], env=self.env, text=True, capture_output=True)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result.stdout.strip()

    def write(self, relative, contents):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(contents, encoding="utf-8")
        return path

    def repo(self):
        self.git("init", "-q")
        self.git("config", "user.name", "Wayslate Test")
        self.git("config", "user.email", "test@example.invalid")
        self.git("add", "-A")
        if self.git("status", "--porcelain"):
            self.git("commit", "-qm", "Initial home")

    def test_stale_metadata_and_missing_schemas_do_not_block_cli_startup(self):
        from tools.wayslate._version import __version__

        stale = self.directory / "wayslate.egg-info"
        stale.mkdir()
        (stale / "PKG-INFO").write_text("Name: wayslate\nVersion: 0.0.1\n", encoding="utf-8")
        self.env["WAYSLATE_KIT"] = str(self.directory / "missing")
        self.assertEqual(self.cli("--version").stdout.strip(), f"wayslate {__version__}")
        self.assertIn("everyday commands", self.cli("--help").stdout)
        failure = self.cli("review", "decide", "candidate", "REJECT", "--reason", "test", code=1)
        self.assertIn("steward-decision.schema.json", failure.stderr)
        self.assertNotIn("Traceback", failure.stderr)

    def test_secret_values_are_rejected_without_echoing_matches(self):
        samples = (
            ("password = abcd", "abcd"),
            ('"api_key": "xy 9"', "xy 9"),
            ("credential token: `efgh`", "efgh"),
            ("Key sk-synthetic0123456789", "sk-synthetic0123456789"),
            ("Key ghp_synthetic0123456789", "ghp_synthetic0123456789"),
            ("Key glrt-synthetic0123456789", "glrt-synthetic0123456789"),
            ("Key eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.c3ludGhldGlj", "eyJhbGciOiJIUzI1NiJ9"),
            ("-----BEGIN OPENSSH PRIVATE KEY-----", "BEGIN OPENSSH PRIVATE KEY"),
        )
        for body, secret in samples:
            with self.subTest(secret_type=body.split()[0]):
                rejected = self.cli("learn", "example", data=f"First line\n{body}", code=3)
                self.assertIn("input lines 2", rejected.stderr)
                self.assertNotIn(secret, rejected.stdout + rejected.stderr)
        self.assertEqual(list((self.root / "learning/inbox").iterdir()), [])
        accepted = self.cli("learn", "prose", data="Rotate the token before the next release.\npwd=123\n")
        self.assertTrue(Path(accepted.stdout.strip()).is_file())

    def test_learn_exact_duplicate_across_inbox_and_applied(self):
        self.repo()
        body = "Keep a record of each token rotation.\n"
        lesson = Path(self.cli("learn", "one", data=body).stdout.strip())
        head = self.git("rev-parse", "HEAD")
        self.assertEqual(self.git("show", "--pretty=", "--name-only", "HEAD"), lesson.relative_to(self.root).as_posix())
        self.assertIn("NOOP", self.cli("learn", "two", data=body).stdout)
        self.assertEqual(self.git("rev-parse", "HEAD"), head)
        lesson.rename(self.root / "learning/applied" / lesson.name)
        self.assertIn("NOOP", self.cli("learn", "three", data=body).stdout)
        other = Path(self.cli("learn", "one", data=body + "\n").stdout.strip())
        self.assertTrue(other.is_file())

    def test_learn_inline_message_normalizes_dedups_and_guards(self):
        self.repo()
        text = "Check documented routes before asking for manual access."
        lesson = Path(self.cli("learn", "routes-first", "-m", f"  {text}  ").stdout.strip())
        self.assertTrue(lesson.is_file())
        self.assertIn("NOOP", self.cli("learn", "routes-dup-stdin", data=text + "\n").stdout)
        self.assertIn("NOOP", self.cli("learn", "routes-dup-flag", "--message", text).stdout)

        rejected = self.cli("learn", "secret-inline", "-m", "password = synth-secret", code=3)
        self.assertNotIn("synth-secret", rejected.stdout + rejected.stderr)
        self.cli("learn", "empty-inline", "-m", "   ", code=1)
        # --message is the only source: piped input is neither read nor mixed in.
        inline = Path(self.cli("learn", "both-sources", "-m", "inline", data="piped\n").stdout.strip())
        self.assertTrue(inline.read_text(encoding="utf-8").endswith("\n---\n\ninline\n"))

    def test_review_list_inbox_preserves_default_and_surfaces_pending(self):
        self.repo()
        first = Path(self.cli("learn", "alpha", "-m", "First pending lesson\nSecond line").stdout.strip())
        second = Path(self.cli("learn", "beta", "-m", "Second pending lesson").stdout.strip())

        # Default output stays a plain JSON list of nominated candidates.
        self.assertEqual(json.loads(self.cli("review", "list").stdout), [])

        with_inbox = json.loads(self.cli("review", "list", "--inbox").stdout)
        self.assertEqual(with_inbox["candidates"], [])
        self.assertEqual([item["lesson"] for item in with_inbox["pending"]], sorted([first.name, second.name]))
        by_name = {item["lesson"]: item for item in with_inbox["pending"]}
        self.assertEqual(by_name[first.name]["summary"], "First pending lesson")

        self.cli("review", "nominate", first.name, "--origin", "HUMAN_NOMINATED",
                 "--ownership-level", "PROJECT", "--severity", "LOW")
        after = json.loads(self.cli("review", "list", "--inbox").stdout)
        self.assertEqual(len(after["candidates"]), 1)
        self.assertEqual([item["lesson"] for item in after["pending"]], [second.name])

        link = self.root / "learning/inbox/bad-link.md"
        try:
            link.symlink_to(second)
        except (OSError, NotImplementedError):
            return
        self.cli("review", "list", "--inbox", code=1)

    def test_sync_links_and_only_prunes_owned_direct_children(self):
        active = self.write("skills/current/SKILL.md", "---\nname: current\n---\n").parent
        self.write("config/providers.toml", "[providers.claude]\nenabled=false\n[providers.gemini]\nenabled=false\n")
        destination = Path(self.env["CODEX_HOME"]) / "skills"
        destination.mkdir(parents=True)
        links = {
            "retired": self.root / "skills/retired",
            "relative": os.path.relpath(self.root / "skills/old", destination),
            "escape": self.root / "skills/../other/old",
            "nested": self.root / "skills/old/nested",
            "foreign": self.directory / "other/skills/old",
        }
        try:
            for name, target in links.items():
                (destination / name).symlink_to(target, target_is_directory=True)
        except (OSError, NotImplementedError) as error:
            self.skipTest(f"symlinks unavailable: {error}")
        self.cli("sync", "--only", "codex", "--dry-run")
        self.assertTrue((destination / "retired").is_symlink())
        self.assertFalse((destination / "current").exists())
        self.cli("sync", "--only", "codex")
        self.cli("sync", "--only", "codex")
        self.assertEqual((destination / "current").resolve(), active)
        for name in ("retired", "relative"):
            self.assertFalse((destination / name).is_symlink())
        for name in ("escape", "nested", "foreign"):
            self.assertTrue((destination / name).is_symlink())

    def test_lang_explicit_session_default_and_auto(self):
        self.write("config/humans.toml", '[default]\nlanguage = "fr"\n[humans.sam]\nlanguage = "es-AR"\n'
                   '[humans.pat]\nname = "Pat"\nlanguage = "en-GB"\n')
        self.cli("init-home")
        self.assertEqual(self.cli("lang").stdout.strip(), "es-AR")
        self.assertEqual(json.loads(self.cli("lang", "--human", "pat", "--json").stdout),
                         {"human": "pat", "name": "Pat", "language": "en-GB"})
        self.assertEqual(self.cli("lang", "--human", "other").stdout.strip(), "fr")
        (self.root / "config/humans.toml").unlink()
        self.assertEqual(self.cli("lang").stdout.strip(), "auto")

    def test_goal_hooks_for_every_format_and_fail_open(self):
        event = json.dumps({"cwd": str(self.directory)})
        antigravity_event = json.dumps({"cwd": str(self.directory), "terminationReason": "NO_TOOL_CALL"})
        cases = (("--format", "agy", event, "continue"), ("--format", "antigravity", event, "continue"),
                 ("--format", "gemini-cli", event, "deny"), ("--format", "claude", event, "block"),
                 ("--format", "codex", event, "block"), ("--format", "generic", event, "block"),
                 (event, "block"), (antigravity_event, "continue"))
        self.cli("goal", "set", "A check passes", "--check", "exit 7", "--max", str(len(cases)))
        for *options, stdin, decision in cases:
            with self.subTest(options=options, stdin=stdin):
                payload = json.loads(self.cli("goal", "stop-hook", *options, data=stdin).stdout)
                self.assertEqual(payload["decision"], decision)
                self.assertIn("code 7", payload["reason"])
        self.assertEqual(json.loads(self.cli("goal", "stop-hook", data=event).stdout), {})
        self.cli("goal", "set", "Still pending", "--check", "exit 9")
        self.assertEqual(json.loads(self.cli("goal", "stop-hook", data="malformed").stdout), {})
        self.assertIn("0/8", self.cli("goal", "status").stdout)
        self.cli("goal", "set", "Passes", "--check", "exit 0")
        self.assertEqual(json.loads(self.cli("goal", "stop-hook", data=event).stdout), {})
        self.assertIn("Objective (met", self.cli("goal", "status").stdout)

    def test_proposals_pass_git_check_and_apply_commits_archives(self):
        self.write("catalog/example/SKILL.md", "---\nname: example\ndescription: Example\n---\n")
        (self.root / "catalog/example/fixture.bin").write_bytes(b"\x00\x01\xff")
        self.repo()
        for action, source, destination in (
            ("activate", "catalog/example", "skills/renamed"),
            ("retire", "skills/renamed", "catalog/retired/renamed"),
        ):
            name = Path(source).name
            args = ("--name", "renamed") if action == "activate" else ()
            self.cli("skills", action, "example" if action == "activate" else name, *args)
            patch, = (self.root / "learning/proposals").glob(f"*-{action}-*.patch")
            self.assertTrue((self.root / source).exists())
            self.assertFalse((self.root / destination).exists())
            self.git("apply", "--check", str(patch))
            self.cli("apply", "--yes", patch.name)
            self.assertTrue((self.root / "learning/applied" / patch.name).exists())
            self.assertFalse(patch.exists())
            self.assertIn("name: renamed", (self.root / destination / "SKILL.md").read_text())
            self.assertEqual((self.root / destination / "fixture.bin").read_bytes(), b"\x00\x01\xff")
            self.assertEqual(self.git("status", "--porcelain"), "")

    def test_apply_commits_unlisted_areas_and_preserves_untracked_work(self):
        self.repo()
        self.write("other/one.txt", "one\n")
        self.write("config/new.toml", "one = 1\n")
        self.git("add", "other/one.txt", "config/new.toml")
        diff = self.git("diff", "--cached", "--binary") + "\n"
        self.git("rm", "-f", "other/one.txt", "config/new.toml")
        patch = self.write("learning/proposals/change.patch", diff)
        self.git("add", str(patch))
        self.git("commit", "-qm", "Track proposal")
        self.write("other/untouched.txt", "existing untracked work")
        self.cli("apply", "--yes", str(patch))
        committed = set(self.git("ls-tree", "-r", "--name-only", "HEAD").splitlines())
        self.assertTrue({"other/one.txt", "config/new.toml", "learning/applied/change.patch"} <= committed)
        self.assertNotIn("learning/proposals/change.patch", committed)
        self.assertEqual(self.git("status", "--porcelain"), "?? other/untouched.txt")

    def test_apply_restores_worktree_and_proposal_when_commit_fails(self):
        self.write("catalog/example/SKILL.md", "---\nname: example\n---\n")
        self.repo()
        self.cli("skills", "activate", "example")
        patch, = (self.root / "learning/proposals").glob("*.patch")
        head = self.git("rev-parse", "HEAD")
        self.git("config", "commit.gpgSign", "true")
        self.git("config", "gpg.program", str(self.directory / "missing-signer"))
        self.cli("apply", "--yes", patch.name, code=128)
        self.assertEqual(self.git("rev-parse", "HEAD"), head)
        self.assertEqual(self.git("status", "--porcelain", "--untracked-files=no"), "")
        self.assertTrue(patch.is_file())
        self.assertFalse((self.root / "skills/example").exists())
        self.assertFalse((self.root / "learning/applied" / patch.name).exists())
        self.git("config", "commit.gpgSign", "false")
        self.cli("apply", "--yes", patch.name)
        self.assertTrue((self.root / "skills/example/SKILL.md").is_file())

    def test_usage_and_route_log(self):
        self.write("skills/example/SKILL.md", "---\nname: example\n---\n")
        logs = self.directory / "logs"
        logs.mkdir()
        (logs / "session.jsonl").write_text(
            '{"input":{"skill":"example"}}\n'
            '{"text":"<command-name>/example</command-name>"}\n'
            '{"arguments":"{\\"cmd\\":\\"cat skills/example/SKILL.md\\"}"}\n', encoding="utf-8")
        config = f'session_log_dirs = [{json.dumps(str(logs))}]\n'
        self.write("config/providers.toml", f"[providers.claude]\n{config}[providers.codex]\n{config}")
        self.assertRegex(self.cli("skills", "usage").stdout, r"example +3")
        args = ("--type", "impl-scoped", "--model", "other:example:medium", "--first-try", "yes", "--verdict", "ok")
        self.cli("route-log", "log", *args, "--risk", "low")
        self.cli("route-log", "log", *args, "--risk", "bajo", code=2)
        summary = self.cli("route-log", "summary").stdout
        self.assertIn("1 tasks", summary)
        self.assertIn("other:example:medium", summary)


if __name__ == "__main__":
    unittest.main()


class InitHomeSeedTest(unittest.TestCase):
    def test_init_home_seeds_skills_catalog_and_library(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = isolated_env(tmp)
            env["PYTHONPATH"] = str(TOOLS)
            subprocess.run([sys.executable, "-m", "wayslate", "init-home"], env=env, check=True, capture_output=True)
            h = Path(tmp) / "home"
            self.assertTrue((h / "skills" / "learn" / "SKILL.md").is_file())
            self.assertTrue((h / "skills" / "cooperative-sync" / "SKILL.md").is_file())
            self.assertTrue((h / "library.md").is_file())
            self.assertTrue(any((h / "catalog").iterdir()))
            self.assertTrue((h / "rules" / "core.md").is_file())
            self.assertTrue((h / "rules" / "user.md").is_file())
            self.assertTrue((h / "rules" / "AGENTS.md").is_file())
            (h / "skills" / "learn" / "SKILL.md").write_text("mine", encoding="utf-8")
            (h / "rules" / "user.md").write_text("my-rule", encoding="utf-8")
            subprocess.run([sys.executable, "-m", "wayslate", "init-home"], env=env, check=True, capture_output=True)
            self.assertEqual((h / "skills" / "learn" / "SKILL.md").read_text(encoding="utf-8"), "mine")   # never overwritten
            self.assertEqual((h / "rules" / "user.md").read_text(encoding="utf-8"), "my-rule")            # never overwritten


class InitProjectTest(unittest.TestCase):
    def test_init_writes_bootstrap_adapters_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = isolated_env(tmp)
            env["PYTHONPATH"] = str(TOOLS)
            repo = Path(tmp) / "proj"
            cmd = [sys.executable, "-m", "wayslate", "init", str(repo), "--name", 'Garden "Log"', "--owner", "Sam", "--language", "en-US"]
            subprocess.run(cmd, env=env, check=True, capture_output=True)
            text = (repo / "AI_BOOTSTRAP.md").read_text()
            self.assertIn('Garden "Log"', text); self.assertNotIn("{{", text)
            for f in ("AGENTS.md", "CLAUDE.md", "GEMINI.md", "CONTEXT.toml", "context.md"):
                self.assertTrue((repo / f).is_file(), f)
            parsed = tomllib.loads((repo / "CONTEXT.toml").read_text())
            self.assertEqual(parsed["project"], 'Garden "Log"')
            self.assertEqual(parsed["projects"][0]["id"], "garden-log")
            (repo / "context.md").write_text("mine")
            out = subprocess.run(cmd, env=env, check=True, capture_output=True, text=True).stdout
            self.assertIn("nothing new", out)
            self.assertEqual((repo / "context.md").read_text(), "mine")


class StartWizardTest(unittest.TestCase):
    def test_start_sets_up_home_project_deployment_index_and_passes_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            h = t / "home"
            proj = t / "demo-garden"
            env = isolated_env(tmp)
            env["PYTHONPATH"] = str(TOOLS)
            cmd = [
                sys.executable, "-m", "wayslate", "start", str(proj),
                "--name", "Demo Garden", "--owner", "Alex", "--language", "es-AR", "--mode", "solo", "--full", "--yes",
            ]
            res = subprocess.run(cmd, env=env, check=True, capture_output=True, text=True)
            self.assertIn("Ready.", res.stdout)
            self.assertIn("WAYSLATE_CHECK=PASS", res.stdout)
            self.assertTrue((h / "rules" / "core.md").is_file())
            self.assertTrue((h / "rules" / "user.md").is_file())
            self.assertTrue((proj / "AI_BOOTSTRAP.md").is_file())
            dep = json.loads((proj / "deployment.json").read_text(encoding="utf-8"))
            self.assertEqual(dep["mode"], "INDIVIDUAL_WORK")
            self.assertEqual(dep["users"][0]["language"], "es-AR")
            pf = subprocess.run([sys.executable, "-m", "wayslate", "preflight", str(proj), "--user-id", "alex"],
                                env=env, check=True, capture_output=True, text=True)
            self.assertIn('"ready": true', pf.stdout)
            ask = subprocess.run([sys.executable, "-m", "wayslate", "ask", "Demo Garden"],
                                 env=env, check=True, capture_output=True, text=True)
            self.assertIn("demo-garden:", ask.stdout)


