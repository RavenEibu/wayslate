"""The index follows the files on its own: automatic refresh, its opt-outs, and what it must never do."""
import contextlib
import http.server
import io
import json
import os
import sqlite3
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from tests import test_mcp_hardening as hardening  # module imports, so their own tests do not run twice
from tests import test_retrieval_authority as authority

from modules.knowledge import embeddings, query, store
from wayslate import floor, index, mcp_server

ROOT = Path(__file__).resolve().parents[1]
BIN = ROOT / "tools/bin/wayslate"
SHARED = '[roots.project]\npath="../project"\nvisibility="shared"\n'
SECRET = "password=" + "hunter2222"


class Fixture(authority.Fixture):
    def setUp(self):
        super().setUp()
        self.db = self.home / ".wayslate-state/index.sqlite"
        self.addCleanup(mcp_server.set_policy)
        self.configure()
        self.write(self.project, {"a.md": "needle one [b](b.md)", "b.md": "other"})

    def write(self, base, files):
        for name, text in files.items():
            (base / name).parent.mkdir(parents=True, exist_ok=True)
            (base / name).write_text(text, encoding="utf-8", newline="\n")

    def git(self, *args):
        return subprocess.run(["git", "-c", "core.autocrlf=false", "-C", str(self.project), *args], env=self.env,
                              check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, message="Change"):
        self.git("add", "-A")
        self.git("commit", "-qm", message)

    def pack(self, question, *args):
        return json.loads(self.cli("ask", "--json", question, *args).stdout)

    def first(self, question, *args):
        """Path and status of the best hit, or an empty list."""
        return [(c["path"], c["status"]) for c in self.pack(question, *args)["chunks"]][:1]

    def rows(self, sql, *values):
        with contextlib.closing(sqlite3.connect(self.db)) as db:
            return db.execute(sql, values).fetchall()

    def tool(self, question):
        reply = mcp_server.call_tool("wayslate_ask", {"question": question})
        return reply["isError"], reply["content"][0]["text"]


class Refresh(Fixture):
    def test_first_question_builds_and_later_ones_follow_every_change(self):
        self.assertFalse(self.db.exists())
        self.assertEqual(self.first("needle"), [("a.md", "CURRENT")])
        self.write(self.project, {"n.md": "zebra", "a.md": "quokka"})
        self.assertEqual(self.first("zebra"), [("n.md", "CURRENT")])
        self.assertEqual(self.first("quokka"), [("a.md", "CURRENT")])
        self.assertEqual(self.first("needle"), [])
        (self.project / "n.md").unlink()
        self.assertEqual(self.first("zebra"), [])

    @unittest.skipIf(os.name == "nt", "Windows keeps the creation time in st_ctime")
    def test_an_edit_that_keeps_size_and_modification_time_is_seen(self):
        self.first("needle")
        file = self.project / "b.md"
        before = file.stat()
        file.write_text("okapi", encoding="utf-8")
        os.utime(file, ns=(before.st_atime_ns, before.st_mtime_ns))
        self.assertEqual(self.first("okapi"), [("b.md", "CURRENT")])

    def test_commits_and_branches_keep_citations_of_unchanged_files(self):
        self.git("init", "-q")
        self.commit("One")
        citation = self.pack("needle")["chunks"][0]["citation"]
        self.git("checkout", "-qb", "other")
        self.write(self.project, {"b.md": "xylophone"})
        self.commit("Two")
        self.assertEqual(self.first("xylophone"), [("b.md", "CURRENT")])
        self.assertEqual(self.pack("needle")["chunks"][0]["citation"], citation)
        self.git("checkout", "-q", "-")
        self.assertEqual(self.first("xylophone"), [])
        self.assertEqual(self.first("other"), [("b.md", "CURRENT")])

    def test_committing_a_draft_moves_its_citation_to_the_commit(self):
        self.git("init", "-q")
        self.commit("One")
        self.write(self.project, {"b.md": "xylophone"})
        self.assertIn("@worktree-", self.pack("xylophone")["chunks"][0]["citation"])
        self.commit("Two")
        self.assertTrue(self.pack("xylophone")["chunks"][0]["citation"].endswith("@" + self.git("rev-parse", "HEAD")))

    def test_rewritten_history_is_followed(self):
        self.git("init", "-q")
        self.commit("One")
        self.first("needle")
        self.git("commit", "-q", "--amend", "-m", "Rewritten")
        chunk = self.pack("needle")["chunks"][0]
        self.assertEqual((chunk["status"], chunk["commit"]), ("CURRENT", self.git("rev-parse", "HEAD")))

    def test_links_follow_an_edited_target_and_a_new_one(self):
        def linked():
            return [c["text"] for c in self.pack("needle")["chunks"] if "via" in c]

        self.assertEqual(linked(), ["other"])
        self.write(self.project, {"b.md": "changed"})
        self.assertEqual(linked(), ["changed"])
        (self.project / "b.md").unlink()
        self.assertEqual(linked(), [])
        self.write(self.project, {"b.md": "back"})
        self.assertEqual(linked(), ["back"])

    def test_nothing_is_written_when_nothing_changed(self):
        self.write(self.project, {"empty.md": "", "s.md": SECRET})
        (self.project / "binary.md").write_bytes(b"\0\xff")
        self.first("needle")
        self.assertLessEqual({("empty.md",), ("s.md",), ("binary.md",)}, set(self.rows("SELECT path FROM files")))
        before = self.db.read_bytes(), self.db.stat().st_mtime_ns
        with patch.object(index, "update", side_effect=AssertionError("rebuilt")):
            self.assertFalse(index.refresh(index.sources()))
        self.first("needle")
        self.assertEqual((self.db.read_bytes(), self.db.stat().st_mtime_ns), before)

    def test_only_changed_files_are_read_again(self):
        self.first("needle")
        self.write(self.project, {"b.md": "zebra"})
        with patch.object(store, "_read", wraps=store._read) as read:
            index.refresh(index.sources())
        self.assertEqual([call.args[1] for call in read.call_args_list], ["b.md"])

    def test_screening_still_applies(self):
        self.first("needle")
        self.write(self.project, {"proposals/p.md": "zebra", "candidates/c.md": "zebra", "k.md": "zebra " + SECRET,
                                  ".h.md": "zebra", "x.patch": "zebra"})
        with contextlib.suppress(OSError):  # Windows may not allow links
            (self.project / "l.md").symlink_to(self.project / "k.md")
        self.assertEqual(self.first("zebra"), [])
        self.write(self.project, {"a.md": "needle " + SECRET})
        self.assertEqual(self.first("needle"), [])
        for table in ("chunks", "lexical"):
            self.assertEqual(self.rows(f"SELECT 1 FROM {table} WHERE text LIKE '%hunter2%'"), [])

    def test_a_missing_source_is_reported_and_does_not_block_the_others(self):
        self.first("needle")
        self.project.rename(self.base / "away")
        self.write(self.home, {"library.md": "walrus"})
        reply = self.pack("walrus")
        self.assertEqual((reply["index"], reply["chunks"][0]["path"], reply["chunks"][0]["status"]),
                         ("STALE", "library.md", "CURRENT"))
        self.assertEqual(self.first("needle"), [("a.md", "STALE")])
        (self.base / "away").rename(self.project)
        self.assertEqual(self.pack("needle")["index"], "CURRENT")
        # The explicit command stays strict.
        self.project.rename(self.base / "away")
        self.cli("index", "update", code=1)

    @unittest.skipIf(not hasattr(os, "geteuid") or os.geteuid() == 0, "needs enforced POSIX permissions")
    def test_an_unreadable_file_is_announced_once_and_read_when_fixed(self):
        self.first("needle")
        file = self.project / "p.md"
        file.write_text("okapi", encoding="utf-8")
        file.chmod(0)
        self.assertIn("project:p.md cannot be read", self.cli("ask", "needle").stderr)
        self.assertNotIn("cannot be read", self.cli("ask", "needle").stderr)
        file.chmod(0o600)
        self.assertEqual(self.first("okapi"), [("p.md", "CURRENT")])

    def test_a_new_root_still_waits_for_its_owner(self):
        self.first("needle")
        self.write(self.base / "vault", {"v.md": "zebra"})
        self.configure(SHARED + '[roots.vault]\npath="../vault"\nvisibility="shared"\n')
        before = self.db.read_bytes()
        self.assertIn("source configuration changed", self.cli("ask", "zebra", code=1).stderr)
        self.assertEqual(self.db.read_bytes(), before)
        self.cli("index", "update")
        self.assertEqual(self.first("zebra"), [("v.md", "CURRENT")])

    def test_an_index_from_an_older_kit_is_rebuilt(self):
        self.first("needle")
        with contextlib.closing(sqlite3.connect(self.db)) as db, db:
            for table in ("files", "heads", "refs", "vectors"):
                db.execute(f"DROP TABLE {table}")
            data = json.loads(db.execute("SELECT signature FROM settings").fetchone()[0])
            del data["secrets"]
            db.execute("UPDATE settings SET signature=?", (json.dumps({**data, "index_policy": 4}),))
        shown = self.cli("ask", "needle", "--json")
        self.assertIn("rebuilt for the current retrieval policy", shown.stderr)
        self.assertEqual(json.loads(shown.stdout)["chunks"][0]["path"], "a.md")
        self.assertTrue(self.rows("SELECT 1 FROM files"))

    def test_a_question_from_a_git_hook_reads_each_root_own_history(self):
        self.git("init", "-q")
        self.commit("One")
        other = self.base / "hooked"
        subprocess.run(["git", "init", "-q", str(other)], env=self.env, check=True)
        self.env["GIT_DIR"] = str(other / ".git")
        chunk = self.pack("needle")["chunks"][0]
        del self.env["GIT_DIR"]
        self.assertEqual((chunk["commit"], chunk["status"]), (self.git("rev-parse", "HEAD"), "CURRENT"))


class Journal(Fixture):
    def test_the_index_never_uses_a_write_ahead_log(self):
        self.first("needle")
        self.assertEqual(self.rows("PRAGMA journal_mode"), [("delete",)])
        self.assertEqual([p.name for p in self.db.parent.iterdir() if p.name.endswith(("-wal", "-shm"))], [])

    def test_a_reader_does_not_block_a_writer(self):
        self.first("needle")
        self.write(self.project, {"n.md": "zebra"})
        with store.database(self.home, readonly=True) as reader:
            query.projection(reader, index.sources(), None)
            with store.database(self.home, timeout=0) as writer:
                store.update(writer, index.sources())
            self.assertFalse(reader.execute("SELECT 1 FROM chunks WHERE path='n.md'").fetchone())
        self.assertTrue(self.rows("SELECT 1 FROM chunks WHERE path='n.md'"))

    def test_a_held_lock_serves_the_last_index_and_says_so(self):
        self.first("needle")
        self.write(self.project, {"n.md": "zebra needle"})
        with contextlib.closing(sqlite3.connect(self.db, isolation_level=None)) as holder:
            holder.execute("BEGIN IMMEDIATE")
            reply = self.cli("ask", "needle", "--json")
            self.assertIn("not refreshed (OperationalError)", reply.stderr)
            pack = json.loads(reply.stdout)
            self.assertEqual((pack["index"], pack["chunks"][0]["path"]), ("STALE", "a.md"))
            self.assertIn("Index: STALE", self.cli("ask", "needle").stdout)
            holder.execute("ROLLBACK")
        self.assertEqual(self.pack("needle")["index"], "CURRENT")

    def test_parallel_questions_agree(self):
        def burst(question):
            running = [subprocess.Popen([sys.executable, str(BIN), "ask", "--json", question], cwd=self.base,
                                        env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                       for _ in range(6)]
            replies = [process.communicate() for process in running]
            self.assertEqual([process.returncode for process in running], [0] * 6, replies)
            return {(pack["index"], pack["chunks"][0]["path"]) for pack in (json.loads(out) for out, _ in replies)}

        self.assertEqual(burst("needle"), {("CURRENT", "a.md")})
        self.write(self.project, {"n.md": "zebra"})
        self.assertEqual(burst("zebra"), {("CURRENT", "n.md")})
        self.assertEqual(self.rows("PRAGMA integrity_check"), [("ok",)])


class OptOut(Fixture):
    def test_command_line_and_configuration(self):
        self.assertIn("index build", self.cli("ask", "needle", "--no-auto-update", code=1).stderr)
        self.assertFalse(self.db.exists())
        self.first("needle")
        self.write(self.project, {"n.md": "zebra"})
        before = self.db.read_bytes()
        self.assertEqual(self.pack("zebra", "--no-auto-update")["index"], "STALE")
        self.assertIn("Index: STALE", self.cli("ask", "zebra", "--no-auto-update").stdout)
        self.configure("auto_update = false\n" + SHARED)
        self.assertEqual(self.first("zebra"), [])
        self.assertEqual(self.db.read_bytes(), before)
        self.configure("auto_update = true\n" + SHARED)
        self.assertEqual(self.first("zebra"), [("n.md", "CURRENT")])

    def test_a_misplaced_or_invalid_setting_is_explained(self):
        self.configure(SHARED + "auto_update = false\n")
        self.assertIn("above the first", self.cli("ask", "needle", code=1).stderr)
        self.configure('auto_update = "no"\n' + SHARED)
        self.assertIn("must be true or false", self.cli("ask", "needle", code=1).stderr)

    def test_read_only_reports_and_leaves_every_byte_alone(self):
        self.first("needle")
        self.write(self.project, {"n.md": "zebra"})
        before = hardening.tree(self.home)
        self.assertEqual(self.pack("zebra", "--read-only")["index"], "STALE")
        self.assertEqual(hardening.tree(self.home), before)


class Embeddings(Fixture):
    def test_only_new_text_is_sent_and_a_silent_server_costs_five_seconds(self):
        seen, silent, done = [], threading.Event(), threading.Event()

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                texts = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["input"]
                seen.append(texts)
                if silent.is_set():
                    done.wait(30)
                body = json.dumps({"data": [{"index": n, "embedding": [1.0, 0.5]} for n in range(len(texts))]}).encode()
                with contextlib.suppress(OSError):
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.addCleanup(done.set)
        self.env["WAYSLATE_EMBED_URL"] = f"http://127.0.0.1:{server.server_port}"
        self.first("needle")
        # The question travels alone, so that slow passages cannot take the ranking of the stored ones with them.
        self.assertEqual(seen.pop(0), ["needle"])
        self.assertGreater(len(sum(seen, [])), 1)
        seen.clear()
        self.first("needle")
        self.assertEqual(seen, [["needle"]])
        seen.clear()
        self.write(self.project, {"b.md": "zebra"})
        self.first("needle")
        self.assertEqual(seen, [["needle"], ["zebra"]])
        texts, = self.rows("SELECT count(DISTINCT substr(text,1,1000)) FROM chunks")
        self.assertEqual(self.rows("SELECT count(*) FROM vectors"), [texts])
        self.assertNotIn("127.0.0.1", str(self.rows("SELECT DISTINCT space FROM vectors")))
        silent.set()
        started = time.monotonic()
        reply = self.cli("ask", "needle", "--json")
        self.assertLess(time.monotonic() - started, 15)
        self.assertIn("used word search only", reply.stderr)
        self.assertEqual(json.loads(reply.stdout)["chunks"][0]["path"], "a.md")

    def test_the_deadline_covers_all_batches_and_keeps_the_finished_ones(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE vectors(key TEXT, space TEXT, vector BLOB)")
        release = threading.Event()
        self.addCleanup(release.set)

        class Slow:
            calls = 0

            def embed(self, texts):
                self.calls += 1
                if self.calls > 1:
                    release.wait(30)
                return [[1.0] for _ in texts]

        cache = embeddings.CachedEmbeddings(Slow(), db, deadline=0.3, batch=2)
        started = time.monotonic()
        with self.assertRaises(TimeoutError):
            cache.embed(["question", *"abcdef"])
        self.assertLess(time.monotonic() - started, 5)
        self.assertEqual(set(cache.new), {embeddings.text_key("a"), embeddings.text_key("b")})
        self.assertTrue(cache.failed)


class Server(Fixture):
    def setUp(self):
        super().setUp()
        self.configure(SHARED + f'[roots.vault]\npath="../vault"\nowner={json.dumps(index.login())}\n')
        self.write(self.base / "vault", {"v.md": "needle vault"})
        self.enterContext(contextlib.chdir(self.base))

    def test_tools_refresh_unless_the_operator_said_no(self):
        for limits in ({"read_only": True}, {"auto_update": False}):
            mcp_server.set_policy(**limits)
            self.assertTrue(self.tool("needle")[0], limits)
            self.assertFalse(self.db.exists(), limits)
        mcp_server.set_policy()
        self.assertIn("a.md", self.tool("needle")[1])
        self.write(self.base / "vault", {"w.md": "okapi"})
        self.write(self.project, {"n.md": "zebra"})
        mcp_server.set_policy(shared_only=True)
        self.assertIn("n.md", self.tool("zebra")[1])
        self.assertEqual(self.rows("SELECT 1 FROM chunks WHERE path='w.md'"), [], "a shared question read a private root")
        mcp_server.set_policy(auto_update=False)
        self.write(self.project, {"m.md": "walrus"})
        text = self.tool("walrus")[1]
        self.assertIn("Index: STALE", text)
        self.assertNotIn("m.md", text)

    def test_failures_never_show_a_private_path_to_a_shared_client(self):
        private = str(self.base / "vault")
        mcp_server.set_policy(shared_only=True)
        for built in (False, True):
            if built:
                self.cli("index", "build")
                self.write(self.project, {"n.md": "zebra"})
            operator = io.StringIO()
            with patch.object(index, "update", side_effect=PermissionError(13, "denied", private)), \
                    contextlib.redirect_stderr(operator):
                error, text = self.tool("needle")
            self.assertEqual(error, not built)
            self.assertNotIn("vault", text)
            self.assertNotIn(private, operator.getvalue())
            if built:
                self.assertIn("Index: STALE", text)
                self.assertIn("not refreshed (PermissionError)", operator.getvalue())
            else:
                self.assertIn("wayslate index build", text)

    def test_the_flag_reaches_installed_entries(self):
        config = self.base / "client.json"
        self.cli("mcp", "--install", "claude-code", "--no-auto-update", "--config-path", str(config))
        self.assertEqual(json.loads(config.read_text(encoding="utf-8"))["mcpServers"]["wayslate"]["args"][-1],
                         "--no-auto-update")
        self.assertIn("--no-auto-update requires",
                      self.cli("mcp", "--uninstall", "claude-code", "--no-auto-update", code=2).stderr)

    def test_instructions_repeat_the_floor_and_nothing_else_does(self):
        text = mcp_server.server_instructions()
        self.assertTrue(text.endswith(floor.render(root=self.home).rstrip("\n")))
        guide = "\n".join(mcp_server.INSTRUCTIONS)
        for rule in (*floor.CORE_RULES, floor.BOUNDARY):
            self.assertNotIn(rule, guide)
        # Every combination of opt-outs stays under the limit, because the floor has its own.
        self.assertLess(len(text.encode()) - len(floor.render(root=self.home).encode()) + floor.MAX_BYTES, 2000)
        self.write(self.home, {floor.CONFIG_FILE: '[autonomy]\ndisabled_triggers = ["audit"]\n'})
        self.assertIn("off, run only on request: audit", mcp_server.server_instructions())
        mcp_server.set_policy(shared_only=True)
        self.assertNotIn("off, run only", mcp_server.server_instructions(), "a shared server read the private home")
        self.assertNotIn("wayslate_learn", mcp_server.server_instructions())


if __name__ == "__main__":
    unittest.main()
