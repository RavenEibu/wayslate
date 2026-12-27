"""One test for each fix that came out of the 0.25.0 architecture audit."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock
from urllib.request import Request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import context_lint  # noqa: E402
import route_context  # noqa: E402
import wayslate_http  # noqa: E402
from tools.wayslate import agent_guard, commit_format, hooks, outputscan, standing_rules, write_gate  # noqa: E402
from tools.wayslate.__main__ import main  # noqa: E402

TOKEN = "gh" + "p_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"


class Base(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.env = {"PATH": os.environ["PATH"], "HOME": str(self.base), "USERPROFILE": str(self.base),
                    "WAYSLATE_HOME": str(self.base / "home"), "GIT_CONFIG_GLOBAL": os.devnull,
                    "SYSTEMROOT": os.environ.get("SYSTEMROOT", "")}
        self.enterContext(mock.patch.dict(os.environ, self.env, clear=True))
        self.repo = self.base / "repo"
        self.git("init", "-q", "-b", "main", str(self.repo), at=self.base)

    def git(self, *args, at=None):
        return subprocess.run(["git", "-C", str(at or self.repo), "-c", "user.name=T", "-c", "user.email=t@example.invalid",
                               *args], check=True, capture_output=True, text=True).stdout

    def cli(self, *argv):
        shown = io.StringIO()
        with mock.patch.object(sys, "argv", ["wayslate", *argv]), contextlib.redirect_stdout(shown), \
                contextlib.redirect_stderr(shown):
            return main(), shown.getvalue()


class OutputScan(Base):
    def scan(self, *argv):
        return self.cli("rules", "scan-output", "--repo", str(self.repo), *(argv or ("--staged",)))[0]

    def test_a_line_that_git_does_not_show_is_still_scanned(self):
        plain = TOKEN.encode()
        tab_secret = "pass" + "word\t=\t" + "Abcdef12"
        for attributes, body in (("", plain), ("*.txt -diff\n", plain), ("*.txt binary\n", plain), ("", b"\0" + plain),
                                 ("", f"key\n{TOKEN}\n".encode("utf-16")),
                                 ("", f"key\n{tab_secret}\n".encode("utf-16")),
                                 ("", b"\xef\xf0\xe8\xe2\xe5\xf2" * 4 + b" " + tab_secret.encode() + b"\n")):
            (self.repo / ".gitattributes").write_text(attributes, encoding="utf-8")
            (self.repo / "a.txt").write_bytes(body)
            self.git("add", "-A")
            self.assertEqual(self.scan(), 1, (attributes, body[:1]))

    def test_an_ordinary_binary_file_can_be_committed(self):
        (self.base / "home/rules").mkdir(parents=True)
        (self.base / "home/rules/controls.toml").write_text('[controls]\ndeny_terms = ["moonlight project"]\n', encoding="utf-8")
        (self.repo / "a.bin").write_bytes(bytes(outputscan.drafts.MAX_DRAFT + 9))
        self.git("add", "-A")
        self.assertEqual(self.scan(), 0)

    def test_a_commit_that_removes_a_file_with_a_forbidden_name_passes(self):
        (self.base / "home/rules").mkdir(parents=True)
        (self.base / "home/rules/controls.toml").write_text('[controls]\ndeny_terms = ["moonlight"]\n', encoding="utf-8")
        (self.repo / "moonlight.md").write_text("x\n", encoding="utf-8")
        self.git("add", "-A")
        self.assertEqual(self.scan(), 1)
        self.git("commit", "-qm", "x")
        self.git("rm", "-q", "moonlight.md")
        self.assertEqual(self.scan(), 0)


class HookRecord(Base):
    def setUp(self):
        super().setUp()
        (self.base / "state").mkdir()
        self.client = self.base / ".claude/settings.json"
        self.record = self.base / "home/config/hooks-installed.json"
        self.install = ("hooks", "install", "--client", "claude", "--root", str(self.repo), "--state", str(self.base / "state"),
                        "--yes")
        self.assertEqual(self.cli(*self.install)[0], 0)

    def guard(self, path, tool="Write"):
        event = json.dumps({"tool_name": tool, "tool_input": {"file_path": str(path)}, "cwd": str(self.repo)})
        with mock.patch.object(sys, "stdin", io.StringIO(event)):
            return self.cli("hooks", "run", "tool-guard", "--root", str(self.repo), "--state", str(self.base / "state"))

    def test_the_client_file_stays_protected_without_the_record(self):
        self.record.unlink()
        self.assertEqual(self.guard(self.client)[0], 2)
        self.assertEqual(self.guard(self.repo / "a.md")[0], 0)

    def test_a_damaged_record_stops_writes_says_why_and_can_be_repaired(self):
        for damage in ("{", "[]", '{"entries": 5}'):
            self.record.write_text(damage, encoding="utf-8")
            code, shown = self.guard(self.repo / "a.md")
            self.assertEqual(code, 2, damage)
            self.assertIn("is damaged", shown)
            self.assertEqual(self.guard(self.client, "Read")[0], 0)
            self.assertEqual(self.cli(*self.install)[0], 0)  # the hooks are there already, and the record is written again
            self.assertEqual(self.guard(self.repo / "a.md")[0], 0)

    def test_install_names_a_home_that_is_not_the_usual_one(self):
        self.assertIn(f"each hook names your Wayslate home, {self.base / 'home'}", self.cli(*self.install, "--dry-run")[1])
        os.environ["WAYSLATE_HOME"] = str(self.base / ".wayslate")
        self.assertNotIn("names your Wayslate home", self.cli(*self.install, "--dry-run")[1])


class CommitFormat(Base):
    def policy(self, commit, branch="", fields=None):
        text = f'[commit_format]\ncommit = "{commit}"\n' + (f'branch = "{branch}"\n' if branch else "")
        for name, kind in (fields or {}).items():
            text += f"[commit_format.fields.{name}]\n" + (f"one_of = {json.dumps(kind)}\n" if isinstance(kind, list)
                                                          else f'kind = "{kind}"\n')
        (self.repo / "CONTEXT.toml").write_text(text, encoding="utf-8")
        return commit_format.load(self.repo / "CONTEXT.toml")

    def test_fields_that_run_into_each_other_are_refused_and_the_rest_ends_soon(self):
        words = dict.fromkeys("abcdefg", "word")
        for bad in ("{a}{b}{c}{d}{e}{f}{g}", "{a}-{b}-{c}-{d}-{e}-{f}-{g}", "[{a}][-{b}][-{c}][-{d}]"):
            with self.assertRaisesRegex(ValueError, "follow each other", msg=bad):
                self.policy(bad, fields=words)
        for good in ("{a}-{b}-{c}", "{a}/{b}/{c}/{d}: {e}", "{t}-{a}-{b}: {c}"):
            started = time.monotonic()
            with self.assertRaises(ValueError):
                commit_format.check_subject(self.policy(good, fields={**words, "t": "ticket"}), "a-" * 199 + "a!")
            self.assertLess(time.monotonic() - started, 3, good)

    def test_a_field_that_appears_twice_is_a_format_error(self):
        with self.assertRaisesRegex(ValueError, "appears twice"):
            self.policy("{t}: {t} {s}", fields={"t": ["feat", "fix"], "s": "text"})

    def test_git_branch_commands_that_create_nothing_pass(self):
        policy = self.policy("{t}: {s}", "{t}/{s}", {"t": ["feat", "fix"], "s": "text"})

        def ask(command):
            return agent_guard.decide({"tool_name": "Bash", "tool_input": {"command": command}}, self.repo, self.base / "state",
                                      (), policy)
        for command in ("git branch --list main", "git branch --merged main", "git branch --contains abc1234", "git branch -vr",
                        "git branch -r --no-merged origin/main", "git branch -u origin/main", "git branch --points-at=HEAD x",
                        "git branch --set-upstream-to=origin/main main", "git branch --sort refname",
                        "git branch --format '%(refname)'", "git branch -d old", "git branch feat/add-retry"):
            self.assertIsNone(ask(command), command)
        for command in ("git branch Add-Retry", "git branch -v Add-Retry", "git branch -f Add-Retry", "git branch --track Add main"):
            self.assertIn("rejected", ask(command) or "", command)

    def test_backslashes_in_quoted_commit_or_heredoc_stay_allowed(self):
        policy = self.policy("{t}: {s}", "{t}/{s}", {"t": ["feat", "fix"], "s": "text"})

        def ask(command, pol=policy):
            return agent_guard.decide({"tool_name": "Bash", "tool_input": {"command": command}}, self.repo, self.base / "state",
                                      (), pol)

        for command in (r"git commit -m 'fix: handle \n in file names'",
                        "git checkout -b \\\nfix/names",
                        r"""git commit -m 'fix: print a line' -m 'Use printf "\n" and not echo -n here'""",
                        "cat > notes.md <<'END'\nC:\\temp\ngit commit -n\nEND",
                        r"gh pr create --title 'fix: names' --body 'Escapes \n; see git commit -n docs'"):
            self.assertIsNone(ask(command), command)
        if os.name != "nt":
            self.assertIsNone(ask(r"sed -i 's|a\.b|c|; s|rm -rf /|x|' notes.md", pol=None))


class Routing(Base):
    def test_a_year_is_not_a_task(self):
        for name in ("alpha", "beta"):
            (self.repo / name).mkdir()
        (self.repo / "alpha/2026-12-01-notes.md").write_text("notes\n", encoding="utf-8")
        (self.repo / "beta/4821-2026-12-01-fix.md").write_text("fix\n", encoding="utf-8")
        registry = {"projects": {name: {"label": name, "task_glob": f"{name}/*.md"} for name in ("alpha", "beta")}}
        for query in ("release plan for beta in 2026", "continue 4821"):
            self.assertEqual(route_context.resolve_project(registry, query, root=self.repo)[0], "beta", query)

    def test_route_names_a_routing_file_only_when_there_is_one(self):
        meta = {"label": "alpha"}
        for registry, expected in (({"projects": {"alpha": meta}}, 0), ({"routing": "r.md", "projects": {"alpha": meta}}, 1)):
            shown = io.StringIO()
            with contextlib.redirect_stdout(shown):
                route_context.print_human(route_context.result_for(registry, "alpha", meta, [], "alpha", root=self.repo))
            self.assertEqual(shown.getvalue().count("ROUTING_CONTRACT="), expected)


class Lint(Base):
    def test_a_well_known_token_is_reported(self):
        (self.repo / "context.md").write_text(f"see {TOKEN}\nuse gh" + "p_example\n", encoding="utf-8")
        found = context_lint.check_secrets(self.repo)
        self.assertEqual([(item["level"], item["code"]) for item in found], [("WARN", "SECRET_LIKE_TOKEN")])
        self.assertNotIn(TOKEN, json.dumps(found))


class Proxy(Base):
    def test_a_request_for_this_computer_never_reaches_the_proxy(self):
        seen = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                seen.append((self.server.role, self.path))
                self.rfile.read(int(self.headers["Content-Length"]))
                self.send_response(200)
                self.end_headers()

            def log_message(self, *_):
                pass

        servers = {}
        for role in ("proxy", "local"):
            server = servers[role] = HTTPServer(("127.0.0.1", 0), Handler)
            server.role = role
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
        proxy = f"http://127.0.0.1:{servers['proxy'].server_port}"
        with mock.patch.dict(os.environ, {"http_proxy": proxy}):
            for url in (f"http://127.0.0.1:{servers['local'].server_port}/v1", "http://model.example.invalid/v1"):
                wayslate_http.open_direct(Request(url, data=b"private", method="POST"), timeout=5).close()
        self.assertEqual(seen, [("local", "/v1"), ("proxy", "http://model.example.invalid/v1")])


class Repository(Base):
    def test_the_team_example_is_a_team_workspace(self):
        copy = shutil.copytree(ROOT / "examples/team", self.base / "team")
        self.assertEqual(standing_rules.declared_mode(copy), "team")

    def test_the_genx_checksums_match(self):
        folder = ROOT / "clients/genx"
        listed = dict(reversed(line.split("  ", 1)) for line in (folder / "SHA256SUMS").read_text(encoding="utf-8").splitlines())
        actual = {name: hashlib.sha256((folder / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest() for name in listed}
        self.assertEqual(actual, listed)

    @unittest.skipIf(shutil.which("sh") is None or os.name == "nt", "needs a POSIX shell")
    def test_a_push_with_nothing_to_send_passes_and_another_one_still_needs_a_receipt(self):
        (self.base / "state").mkdir()
        self.git("commit", "-q", "--allow-empty", "-m", "x")
        self.git("init", "-q", "--bare", str(self.base / "remote.git"), at=self.base)
        self.git("remote", "add", "origin", str(self.base / "remote.git"))
        self.git("push", "-q", "origin", "main")
        shutil.copy(ROOT / "modules/product-guard/hooks/pre-push", self.repo / ".git/hooks/pre-push")
        os.environ.update(WAYSLATE=f"{sys.executable} {ROOT / 'tools/bin/wayslate'}", WAYSLATE_GATE_STATE=str(self.base / "state"))
        self.git("push", "origin", "main")
        self.git("commit", "-q", "--allow-empty", "-m", "y")
        with self.assertRaises(subprocess.CalledProcessError):
            self.git("push", "origin", "main")
        with self.assertRaisesRegex(ValueError, "Missing"):  # a person still approves something
            write_gate.run(mock.Mock(action="approve", operation="push", root=self.repo, state=self.base / "state",
                                     destination="x", updates=Path(os.devnull)))


if __name__ == "__main__":
    unittest.main()
