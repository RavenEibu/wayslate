"""Rules recall, transactional learning, and provider neutrality."""
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tests._env import isolated_env

BIN = Path(__file__).resolve().parents[1] / "tools/bin/wayslate"
BEGIN, END = "<!-- wayslate:rules:begin -->", "<!-- wayslate:rules:end -->"


class Base(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.env = isolated_env(self.base)
        self.home = Path(self.env["WAYSLATE_HOME"])
        self.account = Path(self.env["HOME"])
        self.codex = Path(self.env["CODEX_HOME"])
        self.configure("")
        self.cli("init-home", "--no-seed")

    def configure(self, text):
        (self.home / "config/providers.toml").write_text(text, encoding="utf-8")

    def cli(self, *args, code=0, data="", cwd=None):
        result = subprocess.run([sys.executable, str(BIN), *map(str, args)], input=data, cwd=cwd or self.base,
                                env=self.env, text=True, capture_output=True)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result

    def git(self, *args, root=None):
        return subprocess.run(["git", "-C", str(root or self.home), *args], env=self.env, check=True,
                              text=True, capture_output=True).stdout.strip()

    def put(self, path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
        return path

    def link(self, path, target, directory=False):
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            path.symlink_to(target, target_is_directory=directory)
        except (OSError, NotImplementedError) as error:
            self.skipTest(f"symlinks unavailable: {error}")

    def user_rule(self, text):
        self.cli("rules", "add", text, "--global", "--yes")

    def receipt(self):
        path = self.home / ".wayslate-state/sync-receipt.json"
        return json.loads(path.read_text(encoding="utf-8"))["rules"] if path.exists() else {}


class LearnAndReview(Base):
    def test_message_returns_while_stdin_stays_open(self):
        read, write = os.pipe()
        self.addCleanup(os.close, write)
        with os.fdopen(read, "rb") as stdin:
            process = subprocess.run([sys.executable, str(BIN), "learn", "open-pipe", "-m", "Do not wait for stdin."],
                                     stdin=stdin, env=self.env, cwd=self.base, text=True, capture_output=True,
                                     timeout=30)
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertTrue(Path(process.stdout.strip()).is_file())

    def test_line_ending_conversion_keeps_the_lesson_identity(self):
        path = Path(self.cli("learn", "endings", "-m", "First line\nSecond line").stdout.strip())
        digest = hashlib.sha256(b"First line\nSecond line\n").hexdigest()
        path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
        self.assertIn("NOOP", self.cli("learn", "again", "-m", "First line\nSecond line").stdout)
        pending, = json.loads(self.cli("review", "list", "--inbox").stdout)["pending"]
        self.assertEqual((pending["sha256"], pending["verified"], pending["provider"], pending["summary"]),
                         (digest, True, "unknown", "First line"))
        candidate = json.loads(self.cli("review", "nominate", path.name, "--origin", "HUMAN_NOMINATED",
                                        "--ownership-level", "PROJECT", "--severity", "LOW").stdout)
        self.assertEqual(candidate["candidate_id"], digest)

    def test_inbox_digest_is_recomputed(self):
        path = Path(self.cli("learn", "edited", "-m", "Original").stdout.strip())
        self.cli("review", "nominate", path.name, "--origin", "HUMAN_NOMINATED",
                 "--ownership-level", "PROJECT", "--severity", "LOW")
        self.assertEqual(json.loads(self.cli("review", "list", "--inbox").stdout)["pending"], [])
        path.write_bytes(path.read_bytes().replace(b"Original", b"Tampered"))
        pending, = json.loads(self.cli("review", "list", "--inbox").stdout)["pending"]
        self.assertEqual(pending["sha256"], hashlib.sha256(b"Tampered\n").hexdigest())
        self.assertFalse(pending["verified"])


class Rules(Base):
    def test_scope_confirmation_and_secrets(self):
        self.cli("rules", "add", "No scope", "--yes", code=2)
        self.cli("rules", "add", "Two scopes", "--global", "--workspace", self.base, "--yes", code=2)
        rejected = self.cli("rules", "add", "password = hunter22", "--global", "--yes", code=3)
        self.assertNotIn("hunter22", rejected.stdout + rejected.stderr)
        before = (self.home / "rules/user.md").read_bytes()
        # The same answer for every client: no terminal means the human's yes must be explicit.
        for session in ({}, {"CLAUDECODE": "1"}, {"CODEX_SANDBOX": "x"}, {"GEMINI_CLI": "1"}):
            with patch.dict(self.env, session):
                self.assertIn("--yes", self.cli("rules", "add", "Unconfirmed", "--global", code=1).stderr)
                self.assertEqual((self.home / "rules/user.md").read_bytes(), before)
                self.cli("rules", "add", f"Confirmed {len(session)} {list(session)}", "--global", "--yes")
            before = (self.home / "rules/user.md").read_bytes()

    def test_terminal_confirmation(self):
        try:
            import pty
        except ImportError:
            self.skipTest("pseudo-terminals unavailable")
        for answer, code in ((b"n\n", 2), (b"y\n", 0)):
            main, child = pty.openpty()
            process = subprocess.Popen([sys.executable, str(BIN), "rules", "add", "Typed yes", "--global"],
                                       stdin=child, stdout=child, stderr=child, env=self.env, cwd=self.base)
            os.close(child)
            os.write(main, answer)
            self.assertEqual(process.wait(timeout=30), code)
            os.close(main)
            self.assertEqual("- Typed yes" in (self.home / "rules/user.md").read_text(encoding="utf-8"), code == 0)

    def test_global_rule_commits_only_the_rules_file(self):
        self.put(self.home / "library.md", "one\n")
        self.git("add", "library.md")
        self.git("commit", "-qm", "library")
        self.put(self.home / "staged.txt", "staged\n")
        self.git("add", "staged.txt")
        self.put(self.home / "library.md", "edited\n")
        self.user_rule("- Cite   the source.")
        self.assertEqual(self.git("show", "--pretty=", "--name-only", "HEAD"), "rules/user.md")
        self.assertEqual(self.git("diff", "--cached", "--name-only"), "staged.txt")
        self.assertEqual(self.git("diff", "--name-only"), "library.md")
        self.assertTrue((self.home / "rules/user.md").read_text(encoding="utf-8").endswith("\n- Cite the source.\n"))
        head = self.git("rev-parse", "HEAD")
        self.assertIn("NOOP", self.cli("rules", "add", "cite the source", "--global", "--yes").stdout)
        self.assertEqual(self.git("rev-parse", "HEAD"), head)

    def test_global_rule_updates_an_existing_index_only(self):
        self.user_rule("First")
        self.assertFalse((self.home / ".wayslate-state/index.sqlite").exists())
        self.cli("index", "build")
        self.assertNotIn("warning", self.cli("rules", "add", "Second", "--global", "--yes").stderr)

    def test_solo_workspace_is_written_but_not_committed(self):
        repo = self.base / "solo"
        repo.mkdir()
        self.git("init", "-q", root=repo)
        self.cli("rules", "add", "Use metric units", "--workspace", repo, "--yes")
        self.assertIn("\n- Use metric units\n", (repo / "RULES.md").read_text(encoding="utf-8"))
        self.assertEqual(self.git("status", "--porcelain", root=repo), "?? RULES.md")
        self.put(repo / "RULES.md", b"\xef\xbb\xbf# Rules\r\n\r\n1. Keep receipts")
        os.chmod(repo / "RULES.md", 0o640)
        self.cli("rules", "add", "--workspace", repo, "--yes", "Use metric units")
        self.assertEqual((repo / "RULES.md").read_bytes(),
                         b"\xef\xbb\xbf# Rules\r\n\r\n1. Keep receipts\r\n\r\n- Use metric units\r\n")
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE((repo / "RULES.md").stat().st_mode), 0o640)
        self.assertIn("NOOP", self.cli("rules", "add", "keep receipts", "--workspace", repo, "--yes").stdout)

    def test_team_workspace_gets_a_proposal(self):
        by_deployment = self.base / "team"
        self.put(by_deployment / "deployment.json", '{"mode": "GIT_REVIEWED_TEAM"}')
        by_hooks = self.base / "hooks"
        by_hooks.mkdir()
        self.git("init", "-q", root=by_hooks)
        self.put(by_hooks / ".git/wayslate-team.toml", "")
        for repo in (by_deployment, by_hooks):
            self.put(repo / "RULES.md", "# Shared\n")
            self.cli("rules", "add", "Review twice", "--workspace", repo, "--yes")
            self.assertEqual((repo / "RULES.md").read_text(encoding="utf-8"), "# Shared\n")
            proposal, = (repo / "learning/proposals").iterdir()
            self.assertIn("- Review twice", proposal.read_text(encoding="utf-8"))
            self.assertIn("NOOP", self.cli("rules", "add", "review twice.", "--workspace", repo, "--yes").stdout)
        self.put(by_deployment / "deployment.json", "{broken")
        self.cli("rules", "add", "Another", "--workspace", by_deployment, "--yes", code=1)

    def test_linked_rules_files_are_not_replaced(self):
        source = self.put(self.base / "dotfiles/RULES.md", "# Mine\n")
        self.link(self.base / "ws/RULES.md", source)
        self.cli("rules", "add", "New", "--workspace", self.base / "ws", "--yes", code=1)
        self.assertTrue((self.base / "ws/RULES.md").is_symlink())
        self.assertEqual(source.read_text(encoding="utf-8"), "# Mine\n")

    def test_list_labels_each_scope(self):
        self.put(self.base / "ws/RULES.md", "- Project choice\n")
        self.put(self.home / "rules/core.md", "- Core choice\n")
        self.user_rule("User choice")
        output = self.cli("rules", "list", "--workspace", self.base / "ws").stdout
        positions = [output.index(text) for text in ("=== Project rules", "Project choice", "=== User rules",
                                                     "User choice", "=== Core rules", "Core choice")]
        self.assertEqual(positions, sorted(positions))
        self.assertEqual(self.cli("rules", "list", cwd=self.base / "ws").stdout, output)
        self.assertNotIn("Project", self.cli("rules", "list", "--global", cwd=self.base / "ws").stdout)

    def test_private_method_commands_keep_their_interface(self):
        project = self.put(self.base / "CONTEXT.toml", '[personal_methods]\nplanning = ["checklist"]\n')
        private = self.put(self.base / "personal.toml",
                           '[[rules]]\nclass = "methodology"\nkey = "planning"\nvalue = "checklist"\n')
        files = ("--project", project, "--private", private)
        self.assertEqual(self.cli("rules", "check", *files).stdout, "[]\n")
        for order in (("explain", *files), (*files, "explain")):
            self.assertEqual(json.loads(self.cli("rules", *order).stdout),
                             {"effective": {"planning": "checklist"}, "rejected": []})
        self.assertIn("required: --private", self.cli("rules", "check", *files[:2], code=2).stderr)

    def test_companion_code_repo_routes_rules_for_solo_and_team_and_refreshes_index(self):
        # Team companion: running rules add from the code repo must hit the proposal gate in <project>-context.
        team_code = self.base / "team-app"
        self.put(team_code / "pyproject.toml", '[project]\nname = "team-app"\n')
        (team_code / "src").mkdir()
        self.cli("start", team_code, "--yes", "--mode", "team", "--name", "Team App", "--no-sync")
        team_ctx = self.base / "team-app-context"
        self.assertTrue((team_ctx / "CONTEXT.toml").is_file())

        added_team = self.cli("rules", "add", "Require two reviewers", "--workspace", ".", "--yes", cwd=team_code)
        self.assertIn("proposal:", added_team.stdout)
        self.assertFalse((team_code / "RULES.md").exists())
        proposals = list((team_ctx / "learning" / "proposals").glob("*-rule-*.md"))
        self.assertEqual(len(proposals), 1)
        self.assertIn("- Require two reviewers", proposals[0].read_text(encoding="utf-8"))
        self.assertIn("NOOP", self.cli("rules", "add", "require two reviewers.", "--workspace", ".", "--yes",
                                       cwd=team_code / "src").stdout)
        self.assertIn(str(team_ctx / "RULES.md"), self.cli("rules", "list", cwd=team_code).stdout)

        # Solo companion: rules add from code repo writes to <project>-context/RULES.md and refreshes the index.
        solo_code = self.base / "solo-app"
        self.put(solo_code / "pyproject.toml", '[project]\nname = "solo-app"\n')
        (solo_code / "sub").mkdir()
        self.cli("start", solo_code, "--yes", "--name", "Solo App", "--no-sync")
        solo_ctx = self.base / "solo-app-context"
        self.cli("index", "build")

        added_solo = self.cli("rules", "add", "Measure rainfall in millimetres", "--workspace", ".", "--yes", cwd=solo_code)
        self.assertIn(str(solo_ctx / "RULES.md"), added_solo.stdout)
        self.assertFalse((solo_code / "RULES.md").exists())
        self.assertIn("- Measure rainfall in millimetres", (solo_ctx / "RULES.md").read_text(encoding="utf-8"))
        self.assertIn("Measure rainfall in millimetres", self.cli("rules", "list", cwd=solo_code / "sub").stdout)

        ask_out = json.loads(self.cli("ask", "rainfall millimetres", "--json", cwd=solo_code).stdout)
        rule_hits = [c for c in ask_out["chunks"] if c["path"] == "RULES.md" and "millimetres" in c["text"]]
        self.assertTrue(rule_hits, ask_out)
        self.assertTrue(all(c.get("freshness") != "STALE" for c in rule_hits), rule_hits)

    def test_unicode_author_stays_distinct_in_audit_records(self):
        team_dir = self.base / "unicode-team"
        self.put(team_dir / "deployment.json", '{"mode": "GIT_REVIEWED_TEAM"}')
        self.put(team_dir / "RULES.md", "# Shared\n")

        seen_authors = set()
        for idx, (human_name, expected) in enumerate((
            ("Zoë", "Zoë"),
            ("Zoé", "Zoé"),
            ("東京", "東京"),
            ("大阪", "大阪"),
            ("Ana López", "Ana_López"),
        )):
            with patch.dict(self.env, {"WAYSLATE_HUMAN": human_name}):
                lesson_path = Path(self.cli("learn", f"note-{idx}", "-m", f"Distinct rule {idx}.").stdout.strip())
                self.assertIn(f"\nuser: {expected}\n", lesson_path.read_text(encoding="utf-8"))
                self.cli("rules", "add", f"Team rule {idx} for {human_name}", "--workspace", team_dir, "--yes")
                seen_authors.add(expected)
        self.assertEqual(len(seen_authors), 5)

        proposals_text = "\n".join(p.read_text(encoding="utf-8") for p in (team_dir / "learning/proposals").glob("*.md"))
        for expected in ("Zoë", "Zoé", "東京", "大阪", "Ana_López"):
            self.assertIn(f"**Proposed by:** {expected}", proposals_text)

        # Confirm nominated_by and steward preserve Unicode and pass review commands cleanly.
        with patch.dict(self.env, {"WAYSLATE_HUMAN": "Zoë"}):
            pending = json.loads(self.cli("review", "list", "--inbox").stdout)["pending"]
            first = pending[0]
            self.cli("review", "nominate", first["lesson"], "--origin", "HUMAN_NOMINATED",
                     "--ownership-level", "PROJECT", "--severity", "LOW")
        with patch.dict(self.env, {"WAYSLATE_HUMAN": "Zoé"}):
            self.cli("review", "decide", first["sha256"], "KEEP_LOCAL", "--reason", "Reviewed", "--yes")
        inbox = json.loads(self.cli("review", "list", "--inbox").stdout)
        record = next(item for item in inbox["candidates"] if item["candidate"]["candidate_id"] == first["sha256"])
        self.assertEqual(record["candidate"]["nominated_by"], "Zoë")
        self.assertEqual(record["decisions"][0]["steward"], "Zoé")

    def test_user_rules_header_and_start_next_step_are_current_and_neutral(self):
        header = (self.home / "rules/user.md").read_text(encoding="utf-8")
        self.assertIn("`RULES.md`", header)
        self.assertNotIn("`AI_BOOTSTRAP.md`", header)
        started = self.cli("start", self.base / "neutral-proj", "--yes", "--no-sync").stdout
        self.assertIn("Next step: open any AI client", started)
        self.assertNotIn("OpenRouter", started)


class Providers(Base):
    def setUp(self):
        super().setUp()
        self.put(self.home / "skills/alpha/SKILL.md", "---\nname: alpha\n---\n")

    def test_uninstalled_clients_get_no_directories(self):
        before = sorted(self.account.rglob("*"))
        self.assertIn("No installed AI clients", self.cli("sync", "--rules").stdout)
        self.assertEqual(sorted(self.account.rglob("*")), before)
        (self.account / ".cursor").mkdir()
        self.assertIn("cursor/alpha", self.cli("sync").stdout)
        self.assertEqual({p.name for p in self.account.iterdir() if p.name.startswith(".")} - {".cache"}, {".cursor"})
        self.cli("sync", "--only", "codex", code=1)
        self.assertFalse(self.codex.exists())

    def test_each_client_uses_its_own_directory(self):
        self.put(self.account / ".gemini/settings.json", "{}")
        (self.account / ".gemini/antigravity").mkdir()
        for name in (".claude", ".codeium/windsurf", ".config/opencode", ".copilot"):
            (self.account / name).mkdir(parents=True)
        self.codex.mkdir()
        self.cli("sync")
        for skills in (".claude/skills", "codex/skills", ".gemini/skills", ".gemini/config/skills",
                       ".codeium/windsurf/skills", ".config/opencode/skills", ".copilot/skills"):
            self.assertTrue((self.account / skills / "alpha/SKILL.md").is_file(), skills)
        self.assertFalse((self.account / ".gemini/antigravity-cli").exists())

    def test_gemini_clients_are_told_apart(self):
        (self.account / ".gemini/config").mkdir(parents=True)
        self.cli("sync")
        self.assertTrue((self.account / ".gemini/config/skills/alpha").exists())
        self.assertFalse((self.account / ".gemini/skills").exists())

    def test_legacy_alias(self):
        self.put(self.account / ".gemini/settings.json", "{}")
        (self.account / ".gemini/antigravity").mkdir()
        self.configure("[providers.gemini]\nenabled = false\n")
        self.assertIn("No installed", self.cli("sync").stdout)
        self.cli("sync", "--only", "gemini", code=1)
        self.configure("[providers.gemini]\nenabled = false\n[providers.antigravity]\nenabled = true\n")
        self.cli("sync", "--only", "gemini")
        self.assertTrue((self.account / ".gemini/config/skills/alpha").exists())
        self.assertFalse((self.account / ".gemini/skills").exists())
        custom = self.base / "custom"
        self.configure(f"[providers.gemini]\nskills_dir = {json.dumps(str(custom))}\n")
        self.cli("sync", "--only", "gemini")
        self.assertTrue((custom / "alpha").exists())
        self.assertFalse((self.account / ".gemini/skills").exists())
        # Both clients share the directory, so one leaving keeps it.
        self.assertIn("still used by antigravity", self.cli("sync", "--only", "gemini-cli", "--unsync").stdout)
        self.assertTrue((custom / "alpha").exists())
        self.cli("sync", "--only", "gemini", "--unsync")
        self.assertFalse((custom / "alpha").exists())

    def test_previous_antigravity_directory_is_migrated(self):
        legacy = self.account / ".gemini/antigravity-cli/skills"
        for name in ("alpha", "retired"):
            self.link(legacy / name, self.home / "skills" / name, True)
        self.link(legacy / "foreign", self.base / "elsewhere", True)
        self.put(legacy / "mine/SKILL.md", "mine")
        self.cli("sync", "--dry-run")
        self.assertTrue((legacy / "alpha").is_symlink())
        self.cli("sync")
        self.assertEqual({p.name for p in legacy.iterdir()}, {"foreign", "mine"})
        self.assertTrue((self.account / ".gemini/config/skills/alpha").exists())

    def test_links_from_an_older_release_do_not_count_as_an_installation(self):
        legacy = self.account / ".gemini/antigravity-cli/skills"
        self.link(legacy / "alpha", self.home / "skills/alpha", True)
        self.cli("sync")
        self.assertFalse((legacy / "alpha").is_symlink())
        self.assertFalse((self.account / ".gemini/config").exists())

    def test_previous_directory_is_kept_when_configured_or_shared(self):
        legacy = self.account / ".gemini/antigravity-cli/skills"
        self.configure('[providers.gemini]\nskills_dir = "~/.gemini/antigravity-cli/skills"\n')
        self.cli("sync")
        self.cli("sync")
        self.assertTrue((legacy / "alpha").exists())

    def test_doctor_uses_the_same_registry(self):
        self.put(self.account / ".gemini/config/hooks.json", "{}")
        skills = self.account / ".gemini/config/skills"
        self.link(skills / "gone", self.home / "skills/gone", True)
        found = json.loads(self.cli("doctor", self.base / "home", "--home", "--json").stdout)["findings"]
        self.assertIn("provider/antigravity/gone", [item["path"] for item in found])
        self.configure("[providers.gemini]\nenabled = false\n")
        found = json.loads(self.cli("doctor", self.base / "home", "--home", "--json").stdout)["findings"]
        self.assertNotIn("BROKEN_PROVIDER_SKILL_LINK", [item["id"] for item in found])

    def test_usage_reports_missing_coverage(self):
        (self.account / ".claude/projects").mkdir(parents=True)
        self.assertNotIn("retire", self.cli("skills", "usage").stdout)
        (self.account / ".cursor").mkdir()
        self.codex.mkdir()
        output = self.cli("skills", "usage").stdout
        self.assertIn("not instrumented for cursor", output)
        self.assertIn("no session logs found for codex", output)
        self.assertNotIn("claude", output)
        self.assertIn("not a reason to retire", output)


class RuleCopies(Base):
    def setUp(self):
        super().setUp()
        self.user_rule("Prefer short answers")

    def gemini(self):
        self.put(self.account / ".gemini/settings.json", "{}")
        (self.account / ".gemini/config").mkdir()
        return self.account / ".gemini/GEMINI.md"

    def claude(self, data=None):
        path = self.account / ".claude/CLAUDE.md"
        path.parent.mkdir()
        return self.put(path, data) if data is not None else path

    def test_opt_in_round_trip_preserves_the_file(self):
        for name, original in {"plain": b"# Mine\n", "bare": b"# Mine", "empty": b"", "bom": b"\xef\xbb\xbf# Mine\r\nx\r\n"}.items():
            with self.subTest(name):
                folder = self.base / name
                path = self.put(folder / "CLAUDE.md", original)
                os.chmod(path, 0o640)
                self.configure(f"[providers.claude]\nskills_dir = {json.dumps(str(folder / 'skills'))}\n"
                               f"rules_file = {json.dumps(str(path))}\n")
                self.cli("sync")
                self.assertEqual(path.read_bytes(), original)
                self.cli("sync", "--rules", "--dry-run")
                self.assertEqual(path.read_bytes(), original)
                self.cli("sync", "--rules")
                written = path.read_bytes()
                self.assertTrue(written.startswith(original))
                self.assertIn(b"- Prefer short answers", written)
                if name == "bom":
                    self.assertEqual(written.count(b"\n"), written.count(b"\r\n"))
                self.cli("sync", "--rules")
                self.assertEqual(path.read_bytes(), written)
                if os.name != "nt":
                    self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o640)
                self.assertIn("Add --rules", self.cli("sync", "--unsync").stdout)
                self.assertEqual(path.read_bytes(), written)
                self.cli("sync", "--rules", "--unsync")
                self.assertEqual(path.read_bytes(), original)
                self.assertEqual(self.receipt(), {})

    def test_created_file_is_removed_and_later_text_is_kept(self):
        path = self.claude()
        self.cli("sync", "--rules")
        self.cli("sync", "--rules", "--unsync")
        self.assertFalse(path.exists())
        self.cli("sync", "--rules")
        path.write_bytes(path.read_bytes() + b"Added later\n")
        self.cli("sync", "--rules", "--unsync")
        self.assertEqual(path.read_bytes(), b"Added later\n")

    def test_new_rules_refresh_recorded_copies_only(self):
        path = self.claude(b"# Mine\n")
        self.user_rule("Before opting in")
        self.assertEqual(path.read_bytes(), b"# Mine\n")
        self.cli("sync", "--rules")
        self.user_rule("After opting in")
        self.assertIn("- After opting in", path.read_text(encoding="utf-8"))
        path.write_bytes(b"# Mine\n")
        self.assertIn("was removed", self.cli("rules", "add", "Third", "--global", "--yes").stderr)
        self.assertEqual(path.read_bytes(), b"# Mine\n")
        self.cli("sync", "--rules")
        self.assertIn("- Third", path.read_text(encoding="utf-8"))
        written = path.read_bytes()
        self.configure("[providers.claude]\nenabled = false\n")
        self.user_rule("Fourth")
        self.assertEqual(path.read_bytes(), written)
        self.cli("sync", "--rules", "--unsync", "--only", "claude")
        self.assertEqual(path.read_bytes(), b"# Mine\n")

    def test_shared_file_counts_its_owners(self):
        path = self.gemini()
        self.cli("sync", "--rules")
        self.assertEqual(path.read_text(encoding="utf-8").count(BEGIN), 1)
        record = self.receipt()[str(path)]
        self.assertEqual(record["owners"], ["antigravity", "gemini-cli"])
        block = path.read_text(encoding="utf-8").strip()
        self.assertEqual(record["sha256"], hashlib.sha256(block.encode()).hexdigest())
        self.cli("sync", "--rules", "--only", "gemini-cli", "--unsync")
        self.assertIn(BEGIN, path.read_text(encoding="utf-8"))
        self.assertEqual(self.receipt()[str(path)]["owners"], ["antigravity"])
        self.cli("sync", "--rules", "--only", "antigravity", "--unsync")
        self.assertFalse(path.exists())
        self.assertEqual(self.receipt(), {})

    def test_links_are_never_replaced(self):
        source = self.put(self.base / "dotfiles/CLAUDE.md", "# Dotfiles\n")
        path = self.claude()
        self.link(path, source)
        self.assertIn("symbolic link", self.cli("sync", "--rules").stderr)
        self.assertTrue(path.is_symlink())
        self.assertEqual(source.read_text(encoding="utf-8"), "# Dotfiles\n")
        self.assertEqual(self.receipt(), {})

    def test_follow_links_writes_into_the_real_file_and_keeps_the_link(self):
        source = self.put(self.base / "dotfiles/CLAUDE.md", "# Dotfiles\n")
        path = self.claude()
        self.link(path, source)
        preview = self.cli("sync", "--rules", "--dry-run")
        self.assertIn(str(source.resolve()), preview.stdout)
        self.assertEqual(source.read_text(encoding="utf-8"), "# Dotfiles\n")  # a preview never writes
        done = self.cli("sync", "--rules", "--follow-links")
        self.assertIn(str(source.resolve()), done.stdout)
        self.assertTrue(path.is_symlink())
        self.assertEqual(path.resolve(), source.resolve())
        text = source.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# Dotfiles\n"))
        self.assertEqual(text.count(BEGIN), 1)
        self.assertIn(str(source.resolve()), self.receipt())
        self.cli("sync", "--rules", "--unsync")  # the receipt names the real file, so removal finds it
        self.assertNotIn(BEGIN, source.read_text(encoding="utf-8"))
        self.assertTrue(path.is_symlink())

    def test_a_dangling_link_is_skipped_even_with_follow_links(self):
        path = self.claude()
        self.link(path, self.base / "dotfiles/missing.md")
        result = self.cli("sync", "--rules", "--follow-links")
        self.assertIn("symbolic link", result.stderr)
        self.assertEqual(self.receipt(), {})

    def test_edited_or_duplicate_blocks_are_refused(self):
        path = self.claude(b"# Mine\n")
        self.cli("sync", "--rules")
        good = path.read_bytes()
        edited = good.replace(b"Prefer short", b"Prefer long")
        for broken in (edited, good + good, good.replace(END.encode(), b""), b"\xff\xfe" + good):
            path.write_bytes(broken)
            for args in (("sync", "--rules"), ("sync", "--rules", "--unsync")):
                self.assertIn("left unchanged", self.cli(*args, code=1).stderr)
                self.assertEqual(path.read_bytes(), broken)
        path.write_bytes(good)
        self.cli("sync", "--rules")
        receipt = self.home / ".wayslate-state/sync-receipt.json"
        receipt.write_text("broken", encoding="utf-8")
        self.cli("sync", "--rules", code=1)
        self.assertEqual(path.read_bytes(), good)

    def test_long_rules_are_capped_with_a_notice(self):
        path = self.claude()
        (self.account / ".codeium/windsurf").mkdir(parents=True)
        rules = "".join(f"- Rule number {n} é\n" for n in range(2000))
        self.put(self.home / "rules/user.md", rules)
        self.assertIn("capped", self.cli("sync", "--rules").stderr)
        text = path.read_text(encoding="utf-8")
        self.assertIn("**Truncated:**", text)
        self.assertIn((self.home / "rules/user.md").as_posix(), text)
        self.assertLess(len(text.encode()), 17_000)
        windsurf = self.account / ".codeium/windsurf/memories/global_rules.md"
        self.assertLess(len(windsurf.read_text(encoding="utf-8")), 6_000)
        self.put(self.home / "rules/user.md", "password = hunter22\n")
        self.assertNotIn("hunter22", self.cli("sync", "--rules", code=1).stderr)
        self.assertNotIn("hunter22", path.read_text(encoding="utf-8"))

    def test_codex_override_and_opencode_fallback_warn(self):
        self.put(self.codex / "AGENTS.override.md", "mine")
        self.claude(b"mine")
        (self.account / ".config/opencode").mkdir(parents=True)
        warnings = self.cli("sync", "--rules").stderr
        self.assertIn("AGENTS.override.md", warnings)
        self.assertIn("stops reading", warnings)
        self.assertIn(BEGIN, (self.codex / "AGENTS.md").read_text(encoding="utf-8"))


class Apply(Base):
    def setUp(self):
        super().setUp()
        self.put(self.home / "skills/alpha/SKILL.md", "".join(f"line {n}\n" for n in range(20)))
        self.git("add", "-A")
        self.git("commit", "-qm", "setup")
        self.lesson = Path(self.cli("learn", "linked", "-m", "Verified finding").stdout.strip())
        self.applied = self.home / "learning/applied"

    def digest(self):
        return self.lesson.name.split("-")[1]

    def patch(self, header="", name="change.patch"):
        """Build a proposal that renames a file, edits one, and adds one."""
        self.git("mv", "skills/alpha/SKILL.md", "skills/alpha/MOVED.md")
        self.put(self.home / "new/deep/file.txt", "new\n")
        self.git("add", "new")
        diff = self.git("diff", "--cached", "-M") + "\n"
        self.git("reset", "-q", "--hard")
        self.assertIn("rename from", diff)
        return self.put(self.home / "learning/proposals" / name, header + diff)

    def header(self, digest=None):
        return f"X-Wayslate-Lessons: {self.lesson.name}:{digest or self.digest()}\n\n"

    def assertUntouched(self, proposal, head):
        self.assertEqual(self.git("rev-parse", "HEAD"), head)
        self.assertEqual(self.git("status", "--porcelain", "--untracked-files=no"), "")
        self.assertTrue(proposal.is_file() and self.lesson.is_file())
        self.assertEqual(list(self.applied.iterdir()), [])
        self.assertTrue((self.home / "skills/alpha/SKILL.md").is_file())
        self.assertFalse((self.home / "skills/alpha/MOVED.md").exists())
        self.assertFalse((self.home / "new").exists())

    def test_linked_lesson_is_archived_in_the_same_commit(self):
        for digest in (self.digest(), hashlib.sha256(self.lesson.read_bytes()).hexdigest()):
            with self.subTest(digest):
                proposal = self.patch(self.header(digest))
                start = self.git("rev-parse", "HEAD")
                self.cli("apply", proposal.name, "--yes")
                self.assertFalse(self.lesson.exists())
                names = self.git("show", "--pretty=", "--name-only", "--no-renames", "HEAD").splitlines()
                self.assertEqual(set(names), {
                    "skills/alpha/SKILL.md", "skills/alpha/MOVED.md", "new/deep/file.txt",
                    f"learning/applied/{proposal.name}", f"learning/applied/{self.lesson.name}",
                    f"learning/inbox/{self.lesson.name}"})
                self.assertEqual(self.git("status", "--porcelain"), "")
                self.git("reset", "-q", "--hard", start)

    def test_lesson_archived_earlier_is_verified_but_not_moved(self):
        proposal = self.patch(self.header())
        relative = f"learning/applied/{self.lesson.name}"
        self.git("mv", f"learning/inbox/{self.lesson.name}", relative)
        self.git("commit", "-qm", "improve: 1 lesson")
        self.cli("apply", proposal.name, "--yes")
        self.assertNotIn(relative, self.git("show", "--pretty=", "--name-only", "HEAD").splitlines())
        self.assertTrue((self.home / relative).is_file())

    def test_changed_missing_or_malformed_lessons_stop_the_patch(self):
        original = self.lesson.read_bytes()
        proposal = self.patch(self.header())
        head = self.git("rev-parse", "HEAD")
        self.git("rm", "-q", "--cached", f"learning/inbox/{self.lesson.name}")
        self.git("commit", "-qm", "leave the lesson untracked")
        head = self.git("rev-parse", "HEAD")
        self.lesson.write_bytes(original + b"edited")
        self.assertIn("changed after", self.cli("apply", proposal.name, "--yes", code=1).stderr)
        self.assertUntouched(proposal, head)
        self.lesson.unlink()
        self.assertIn("missing", self.cli("apply", proposal.name, "--yes", code=1).stderr)
        self.lesson.write_bytes(original)
        for header in ("X-Wayslate-Lessons:\n", "X-Wayslate-Lessons: a.md\n",
                       f"X-Wayslate-Lessons: ../inbox/a.md:{'0' * 64}\n"):
            broken = self.patch(header, "broken.patch")
            self.cli("apply", broken.name, "--yes", code=1)
            self.assertUntouched(broken, head)

    def test_candidate_lesson_is_reverified(self):
        proposal = self.patch()
        candidate = json.loads(self.cli("review", "nominate", self.lesson.name, "--origin", "HUMAN_NOMINATED",
                                        "--ownership-level", "PROJECT", "--severity", "LOW").stdout)["candidate_id"]
        self.cli("review", "decide", candidate, "KEEP_LOCAL", "--patch", proposal, "--reason", "Checked", "--yes")
        original = self.lesson.read_bytes()
        self.git("rm", "-q", "--cached", f"learning/inbox/{self.lesson.name}")
        self.git("commit", "-qm", "leave the lesson untracked")
        head = self.git("rev-parse", "HEAD")
        self.lesson.write_bytes(original.replace(b"Verified", b"Modified"))
        self.assertIn("changed after", self.cli("apply", proposal.name, "--candidate", candidate, "--yes", code=1).stderr)
        self.assertUntouched(proposal, head)
        self.lesson.write_bytes(original)
        self.cli("apply", proposal.name, "--candidate", candidate, "--yes")
        self.assertEqual((self.applied / self.lesson.name).read_bytes(), original)

    def test_staged_work_is_rejected_and_left_alone(self):
        proposal = self.patch(self.header())
        head = self.git("rev-parse", "HEAD")
        self.put(self.home / "other.txt", "staged\n")
        self.git("add", "other.txt")
        self.assertIn("staged", self.cli("apply", proposal.name, "--yes", code=4).stderr)
        self.assertEqual(self.git("diff", "--cached", "--name-only"), "other.txt")
        self.assertEqual(self.git("rev-parse", "HEAD"), head)

    def test_failed_commit_restores_everything(self):
        proposal = self.patch(self.header())
        head = self.git("rev-parse", "HEAD")
        hook = self.put(self.home / ".git/hooks/pre-commit", "#!/bin/sh\nexit 1\n")
        os.chmod(hook, 0o755)
        self.cli("apply", proposal.name, "--yes", code=1)
        self.assertUntouched(proposal, head)
        hook.unlink()
        self.cli("apply", proposal.name, "--yes")
        self.assertTrue((self.applied / self.lesson.name).is_file())

    def test_patch_cannot_edit_its_linked_lesson(self):
        relative = self.lesson.relative_to(self.home).as_posix()
        self.git("mv", relative, "learning/moved.md")
        diff = self.git("diff", "--cached", "-M") + "\n"
        self.git("reset", "-q", "--hard")
        proposal = self.put(self.home / "learning/proposals/self.patch", self.header() + diff)
        self.assertIn("cannot edit", self.cli("apply", proposal.name, "--yes", code=1).stderr)
        self.assertTrue(self.lesson.is_file())

    def test_no_sync_skips_provider_links_and_rule_copies(self):
        path = self.account / ".claude/CLAUDE.md"
        path.parent.mkdir()
        self.cli("sync", "--rules")
        before = path.read_bytes()
        for flags, updated in ((("--no-sync",), False), ((), True)):
            with (self.home / "rules/user.md").open("a", encoding="utf-8", newline="\n") as stream:
                stream.write(f"- Rule {updated}\n")
            raw_diff = subprocess.run(["git", "-C", str(self.home), "diff"], env=self.env, check=True,
                                      capture_output=True).stdout
            proposal = self.put(self.home / f"learning/proposals/{updated}.patch", raw_diff)
            self.git("checkout", "-q", "--", "rules/user.md")
            self.cli("apply", proposal.name, "--yes", *flags)
            self.assertEqual(path.read_bytes() != before, updated)

    def test_rules_add_detects_team_mode_from_context_toml(self):
        # Project with team_module in CONTEXT.toml routes to proposals.
        team_dir = self.base / "team-toml"
        team_dir.mkdir()
        (team_dir / "CONTEXT.toml").write_text(
            '[[projects]]\nid = "demo"\nteam_module = "modules/team/README.md"\n',
            encoding="utf-8",
        )
        out = self.cli("rules", "add", "Prefer explicit rollbacks", "--workspace", str(team_dir), "--yes").stdout
        self.assertIn("learning/proposals", out.replace("\\", "/"))
        self.assertFalse((team_dir / "RULES.md").exists())

        # Malformed CONTEXT.toml fails closed.
        bad_dir = self.base / "bad-toml"
        bad_dir.mkdir()
        (bad_dir / "CONTEXT.toml").write_text("bad = [\n", encoding="utf-8")
        self.assertIn("invalid", self.cli("rules", "add", "Any rule", "--workspace", str(bad_dir), "--yes", code=1).stderr)

        # Solo CONTEXT.toml writes RULES.md directly.
        solo_dir = self.base / "solo-toml"
        solo_dir.mkdir()
        (solo_dir / "CONTEXT.toml").write_text('mode = "solo"\n[[projects]]\nid = "solo"\n', encoding="utf-8")
        self.cli("rules", "add", "Keep summaries brief", "--workspace", str(solo_dir), "--yes")
        self.assertIn("Keep summaries brief", (solo_dir / "RULES.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
