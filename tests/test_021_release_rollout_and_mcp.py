"""Release blockers fixed before 0.21.0: rollout previews, the shared-only boundary and MCP transport rules."""
import contextlib
import hashlib
import http.client
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from tests._env import isolated_env

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import rollout_upgrade
from wayslate import mcp_server

KIT_VERSION = rollout_upgrade.resolve_target_release(ROOT)["version"]
OLD_COMMIT, NEW_COMMIT = "a" * 40, "b" * 40


def snapshot(root):
    """Every path with its content, mode and modification time, so that a rewrite of equal bytes shows too."""
    found = {}
    for path in sorted(root.rglob("*")):
        info = path.lstat()
        if path.is_symlink():
            content = os.readlink(path)
        else:
            content = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else "directory"
        found[path.relative_to(root).as_posix()] = (content, info.st_mode, info.st_mtime_ns)
    return found


class Fixture(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.env = isolated_env(self.base)
        self.enterContext(patch.dict(os.environ, self.env, clear=True))
        self.home = self.base / "home"
        self.addCleanup(mcp_server.set_policy)

    def write(self, files):
        for name, text in files.items():
            path = self.base / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8", newline="\n")


class RolloutCheckoutTests(Fixture):
    LOCK = {"version": 1, "framework": "wayslate", "framework_version": "0.12.0",
            "upstream_ref": OLD_COMMIT[:7], "upstream_commit": OLD_COMMIT}

    def git(self, *args, repo=None, check=True):
        result = subprocess.run(
            ["git", "-c", "gc.auto=0", "-c", "maintenance.auto=false", "-C", str(repo or self.repo), *args],
            capture_output=True,
        )
        if check and result.returncode:
            self.fail(result.stderr.decode("utf-8", "replace"))
        return os.fsdecode(result.stdout.strip())

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)

    def consumer(self):
        """A repository whose feature branch ignores two local files that main tracks."""
        self.repo = self.base / "consumer"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.write({"consumer/framework/upstream.lock.json": json.dumps(self.LOCK, indent=2) + "\n",
                    "consumer/context.md": "# Context\n"})
        self.commit("first")
        self.git("checkout", "-q", "-b", "feat/local")
        self.write({"consumer/.gitignore": "local.env\ncache/\n"})
        self.commit("ignore local files")
        self.git("checkout", "-q", "main")
        self.write({"consumer/local.env": "tracked on main\n", "consumer/cache/data.bin": "tracked on main\n"})
        self.commit("track them on main")
        self.git("checkout", "-q", "feat/local")
        self.write({"consumer/local.env": "MY ONLY COPY\n", "consumer/cache/data.bin": "MY ONLY CACHE\n"})
        self.assertEqual(self.git("status", "--porcelain"), "")

    def rollout(self, **options):
        registry = self.base / "adoptions.json"
        registry.write_text(json.dumps({
            "version": 1, "framework": "wayslate", "updated_at": "2026-01-01",
            "upstream": {"repository": "example/wayslate", "branch": "main", "latest_version": KIT_VERSION,
                         "latest_commit": NEW_COMMIT, "published_tag": "v" + KIT_VERSION,
                         "published_at": "2025-01-01T00:00:00Z"},
            "policy": {}, "adoptions": [{
                "repository_id": "consumer", "repository": "example/consumer", "local_path": str(self.repo),
                "default_branch": "main", "status": "active", "scope": "personal", "excluded": False,
                "merge_policy": "pr_only", "adopted_version": "0.12.0"}]}), encoding="utf-8")
        with patch.object(rollout_upgrade, "verify_release_checkout"):
            report = rollout_upgrade.run_rollout(registry, kit_root=ROOT, target_commit=NEW_COMMIT, no_push=True, **options)
        json.dumps(report, ensure_ascii=False).encode("utf-8")  # every report must be printable
        rollout_upgrade.format_markdown_report(report).encode("utf-8")
        return report["results"][0]

    def test_preview_leaves_the_checkout_and_git_directory_byte_identical(self):
        self.consumer()
        os.utime(self.repo / "context.md", (1, 1))  # a plain `git status` would refresh the index for this
        before = snapshot(self.repo)
        temporary = self.base / "tmp"
        temporary.mkdir()
        with patch.object(tempfile, "tempdir", str(temporary)):
            row = self.rollout(dry_run=True)
        self.assertEqual((row["status"], row["previous_version"]), ("WOULD_OPEN_PR", "0.12.0"), row)
        self.assertEqual(snapshot(self.repo), before)
        self.assertEqual(list(temporary.iterdir()), [])  # the copy it read is gone

    def test_preview_reads_the_default_branch_and_not_the_checkout(self):
        self.consumer()
        self.write({"consumer/framework/upstream.lock.json": json.dumps({**self.LOCK, "framework_version": "0.13.0"})})
        self.commit("the feature branch claims another version")
        self.git("checkout", "-q", "--detach")
        before = snapshot(self.repo)
        self.assertEqual(self.rollout(dry_run=True)["previous_version"], "0.12.0")
        self.assertEqual(snapshot(self.repo), before)

    def test_preview_works_from_a_linked_worktree_with_a_split_index(self):
        self.consumer()
        self.git("config", "core.splitIndex", "true")
        main, self.repo = self.repo, self.base / "linked"
        self.git("worktree", "add", "-q", "-b", "feat/linked", str(self.repo), "feat/local", repo=main)

        def state():
            # Git itself renews the time of a shared index whenever anything reads it.
            return [{path: item[:2] if "sharedindex" in path else item for path, item in snapshot(root).items()}
                    for root in (self.repo, main)]

        before = state()
        self.assertEqual(self.rollout(dry_run=True)["status"], "WOULD_OPEN_PR")
        self.assertEqual(state(), before)

    def test_real_run_refuses_to_replace_ignored_local_files(self):
        self.consumer()
        row = self.rollout()
        self.assertEqual(row["status"], "PENDING_BRANCH_ERROR", row)
        self.assertIn("local.env", row["reason"])
        self.assertEqual((self.repo / "local.env").read_text(encoding="utf-8"), "MY ONLY COPY\n")
        self.assertEqual((self.repo / "cache/data.bin").read_text(encoding="utf-8"), "MY ONLY CACHE\n")
        self.assertEqual(self.git("symbolic-ref", "--short", "HEAD"), "feat/local")
        self.assertEqual(self.git("branch", "--list", "wayslate/*"), "")

    def test_real_run_still_commits_when_nothing_is_in_the_way(self):
        self.consumer()
        (self.repo / "local.env").unlink()
        (self.repo / "cache/data.bin").unlink()
        self.assertEqual(self.rollout()["status"], "COMMITTED_LOCAL")

    def test_non_ascii_branch_is_restored(self):
        self.consumer()
        (self.repo / "local.env").unlink()
        (self.repo / "cache/data.bin").unlink()
        names = ["feat/señal-計画"]
        if sys.platform == "linux":  # macOS and Windows cannot store a name that is not UTF-8
            names.append(os.fsdecode(b"feat/caf\xe9"))
        hook = self.repo / ".git/hooks/pre-commit"
        hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8", newline="\n")
        hook.chmod(0o755)
        for name in names:
            self.git("checkout", "-q", "-b", name)
            for options in ({"dry_run": True}, {}):
                row = self.rollout(**options)
                self.assertEqual(row["status"], "WOULD_OPEN_PR" if options else "PENDING_COMMIT_ERROR", row)
                self.assertEqual(self.git("symbolic-ref", "--short", "HEAD"), name)

    def test_git_output_is_decoded_as_utf_8_whatever_the_code_page(self):
        with patch.object(rollout_upgrade.subprocess, "run") as run:
            rollout_upgrade.git_cmd(self.base, "status")
        options = run.call_args.kwargs
        self.assertEqual((options["encoding"], options["errors"]), ("utf-8", "surrogateescape"))
        self.assertNotIn("text", options)


class McpCase(Fixture):
    def call(self, name, /, **arguments):
        reply = mcp_server.handle_rpc({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                       "params": {"name": "wayslate_" + name, "arguments": arguments}})
        if "error" in reply:
            return True, reply["error"]["message"]
        return reply["result"]["isError"], reply["result"]["content"][0]["text"]


class SharedBoundaryTests(McpCase):
    WITHHELD = {"learn", "review_list", "where", "fleet", "doctor", "check", "team_status", "route", "rule_cards",
                "journal", "reflect", "quota"}

    def test_no_tool_reveals_what_a_shared_root_excludes(self):
        """The canary sits in names, broken links, routes and branches that the repository tools report, and in the notes, the
        lessons and the handoffs of the person."""
        repo = self.base / "shared"
        self.write({
            "home/config/knowledge.toml":
                '[roots.shared]\npath = "../shared"\nvisibility = "shared"\nexclude = ["omit*"]\n',
            "shared/a.md": "Public needle.\n",
            "shared/omit-CANARY.md": "[plan](missing-CANARY.md)\nSee CANARY.\n",
            "shared/CONTEXT.toml": '[[projects]]\nid = "canary-CANARY"\nlabel = "needle"\nreadme = "omit-CANARY.md"\n',
            "home/.wayslate-state/journal/s.jsonl": json.dumps({
                "t": "2026-12-20T10:00:00Z", "s": "DONE", "at": "main@1", "ws": str(repo), "text": "needle note of CANARY"}) + "\n",
            "home/learning/inbox/a.md": "A lesson about CANARY.\n", "home/handoffs/shared/a.md": "needle handoff of CANARY\n",
        })
        for args in (["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-q", "-m", "first"],
                     ["branch", "user/canary-CANARY"]):
            subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)
        requests = {
            "ask": [{"question": "needle CANARY", "budget": 9000}, {"question": "needle", "include_journal": True},
                    {"question": "needle", "include_journal": True, "workspace": str(repo)}], "ask_check": [{"draft_text": "CANARY? [x]."}],
            "slice": [{"path": str(repo / "omit-CANARY.md"), "outline": True},
                      {"path": str(repo / "CONTEXT.toml"), "lines": "1:9"}],
            "route": [{"root": str(repo), "query": "needle"}, {"root": str(repo), "check": True}],
            "check": [{"repo": str(repo)}], "doctor": [{"repo": str(repo)}, {"repo": str(repo), "home": True}],
            "team_status": [{"repo": str(repo)}], "rules_list": [{"workspace": str(repo)}, {"project": "shared"}],
            "skills_list": [{}], "skill_read": [{"name": "plan-change"}], "learn": [{"slug": "a", "note": "b"}],
            "review_list": [{"inbox": True}], "replay": [{}], "where": [{}], "fleet": [{}],
            "rule_cards": [{"query": "commit"}],
            "journal": [{"workspace": str(repo)}, {"action": "add", "text": "b", "workspace": str(repo)}],
            "reflect": [{"workspace": str(repo)}, {}],
            "quota": [{"action": "status"}],
        }
        self.assertEqual({"wayslate_" + name for name in requests}, {tool["name"] for tool in mcp_server.TOOLS})
        # Without the restriction these tools do show it, so the canary is a real one.
        for name in ("route", "check", "doctor", "team_status", "journal", "reflect"):
            self.assertIn("CANARY", self.call(name, **requests[name][0])[1], name)
        self.assertIn("note of CANARY", self.call("ask", **requests["ask"][2])[1])
        mcp_server.set_policy(shared_only=True)
        for name, calls in requests.items():
            for arguments in calls:
                # An answer may repeat the question. It must not show anything the caller did not send.
                error, text = self.call(name, **arguments)
                for value in (item for item in arguments.values() if "CANARY" in str(item)):
                    text = text.replace(value, "")
                self.assertNotIn("CANARY", text, (name, arguments))
                if name in self.WITHHELD:
                    self.assertTrue(error, name)
                    self.assertIn("disabled by --shared-only", text)
        listed = mcp_server.handle_rpc({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})["result"]["tools"]
        self.assertEqual({tool["name"].removeprefix("wayslate_") for tool in listed}, set(requests) - self.WITHHELD)
        self.assertIn("Public needle", self.call("ask", question="needle", budget=9000)[1])

    def test_home_or_its_parents_are_never_an_implicit_root(self):
        account = Path(os.environ["HOME"]).resolve()
        project = account / "projects/demo"
        self.write({f"{project.relative_to(self.base).as_posix()}/note.md": "# Note\n", "account/private.md": "CANARY\n"})
        root = Path(account.anchor)
        for directory in (account, account.parent, root):
            with self.subTest(directory), contextlib.chdir(directory):
                self.assertNotIn(directory, mcp_server._allowed_path_roots())
                error, text = self.call("slice", path=str(account / "private.md"))
                self.assertTrue(error)
                self.assertIn("outside allowed", text)
                self.assertTrue(self.call("doctor")[0])
        with contextlib.chdir(project):
            self.assertIn(project, mcp_server._allowed_path_roots())
            self.assertFalse(self.call("slice", path="note.md", lines="1:1")[0])
        # The operator can still open the folder on purpose.
        with contextlib.chdir(root), patch.dict(os.environ, {"WAYSLATE_MCP_ALLOWED_ROOTS": str(account)}):
            self.assertFalse(self.call("slice", path=str(account / "private.md"), lines="1:1")[0])

    def test_budget_is_described_in_bytes(self):
        ask = next(tool for tool in mcp_server.TOOLS if tool["name"] == "wayslate_ask")
        description = ask["inputSchema"]["properties"]["budget"]["description"]
        self.assertIn("UTF-8 bytes of serialized evidence", description)
        self.assertNotIn("character budget", description)


class TransportTests(McpCase):
    PING = {"jsonrpc": "2.0", "method": "ping"}

    def stdio(self, *lines):
        result = subprocess.run([sys.executable, str(ROOT / "tools/bin/wayslate"), "mcp"], env=self.env, cwd=self.base,
                                input="".join(f"{json.dumps(line)}\n" for line in lines), capture_output=True,
                                text=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)
        return [json.loads(line) for line in result.stdout.splitlines()]

    def test_batches_follow_json_rpc(self):
        notification = {"jsonrpc": "2.0", "method": "notifications/initialized"}
        replies = self.stdio(
            [{**self.PING, "id": 1}, notification, {**self.PING, "id": 2, "method": "nope"}, 5],
            [notification, notification], [], {**self.PING, "id": 3})
        self.assertEqual(len(replies), 3)  # nothing answers a batch of notifications
        batch, empty, single = replies
        self.assertEqual([reply["id"] for reply in batch], [1, 2, None])
        self.assertEqual(batch[0]["result"], {})
        self.assertEqual([reply["error"]["code"] for reply in batch[1:]], [-32601, -32600])
        self.assertEqual((empty["id"], empty["error"]["code"]), (None, -32600))
        self.assertEqual(single, {"jsonrpc": "2.0", "id": 3, "result": {}})

    def test_oversized_batch_is_rejected(self):
        over = [{**self.PING, "id": n} for n in range(mcp_server.MAX_BATCH_SIZE + 1)]
        reply = mcp_server.handle_message(over)
        self.assertEqual(reply["id"], None)
        self.assertEqual(reply["error"]["code"], -32600)
        self.assertIn(str(mcp_server.MAX_BATCH_SIZE), reply["error"]["message"])

    def test_shared_ask_during_build_keeps_private_warnings_out(self):
        secret_folder = self.base / "vault"
        shared_folder = self.base / "shared"
        (secret_folder / "locked").mkdir(parents=True)
        shared_folder.mkdir()
        (secret_folder / "RULES.md").write_text("- Use https://alice:topsecretpass@private.invalid\n", encoding="utf-8")
        (secret_folder / "locked" / "note.md").write_text("hidden vault note\n", encoding="utf-8")
        (shared_folder / "guide.md").write_text("# Guide\nShared sunbeam facts live here.\n", encoding="utf-8")
        (self.home / "config").mkdir(parents=True, exist_ok=True)
        (self.home / "config" / "knowledge.toml").write_text(
            '[roots.shared_docs]\n'
            f'path = {json.dumps(str(shared_folder))}\n'
            'visibility = "shared"\n'
            'include = ["*.md"]\n\n'
            '[roots.vault_docs]\n'
            f'path = {json.dumps(str(secret_folder))}\n'
            'visibility = "private"\n'
            f'owner = {json.dumps(self.env.get("USER") or "user")}\n'
            'include = ["*.md"]\n',
            encoding="utf-8",
        )
        locked = secret_folder / "locked"
        locked_closed = False
        if os.name != "nt" and getattr(os, "geteuid", lambda: 1)() != 0:
            locked.chmod(0)
            locked_closed = True
            self.addCleanup(locked.chmod, 0o700)
        with patch.dict(os.environ, self.env, clear=True):
            mcp_server.set_policy()
            with contextlib.redirect_stderr(io.StringIO()):
                result = mcp_server.call_tool("wayslate_ask", {"question": "sunbeam", "shared": True})
        text = result["content"][0]["text"]
        self.assertFalse(result.get("isError"), text)
        self.assertIn("sunbeam", text)
        self.assertNotIn("vault_docs", text)
        self.assertNotIn("locked", text)
        self.assertNotIn("RULES.md", text)
        if locked_closed:
            self.assertNotIn("Index: STALE", text)

    def test_http_batches_and_missing_event_stream(self):
        servers = []

        class Recorder(mcp_server.ThreadingHTTPServer):
            def server_activate(self):
                super().server_activate()
                servers.append(self)
                ready.set()

        ready = threading.Event()
        with patch.object(mcp_server, "ThreadingHTTPServer", Recorder), contextlib.redirect_stderr(io.StringIO()):
            thread = threading.Thread(target=mcp_server.serve_http, args=("127.0.0.1:0", None, False), daemon=True)
            thread.start()
            self.assertTrue(ready.wait(10))
        self.addCleanup(thread.join, 10)
        self.addCleanup(servers[0].shutdown)
        port = servers[0].server_address[1]

        def request(method, path, body=None, **headers):
            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            self.addCleanup(connection.close)
            connection.request(method, path, body, headers)
            response = connection.getresponse()
            return response.status, response.headers, response.read()

        kind = {"Content-Type": "application/json"}
        status, _, body = request("POST", "/mcp", json.dumps([{**self.PING, "id": 1}, {**self.PING, "id": 2}]), **kind)
        self.assertEqual((status, [reply["id"] for reply in json.loads(body)]), (200, [1, 2]))
        self.assertEqual(request("POST", "/mcp", json.dumps([self.PING]), **kind)[0], 202)
        status, headers, _ = request("GET", "/mcp", Accept="text/event-stream")
        self.assertEqual((status, headers["Allow"]), (405, "POST"))
        self.assertEqual(request("GET", "/mcp", Origin="https://example.invalid")[0], 403)
        self.assertEqual(request("GET", "/health")[0], 200)
        self.assertEqual(request("GET", "/other")[0], 404)


if __name__ == "__main__":
    unittest.main()
