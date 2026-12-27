"""Regressions fixed in 0.20.1: rule authority, secret screening, server limits and the agent guard."""
import contextlib
import http.client
import importlib.util
import io
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from tests._env import isolated_env

ROOT = Path(__file__).resolve().parents[1]
BIN = ROOT / "tools/bin/wayslate"
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "examples/storage-connector")]

import context_doctor
import storage_connector as sc
import storage_connector_drivers as drivers
from modules.knowledge import query, secrets, store
from tools.wayslate.agent_guard import decide
from wayslate import index, mcp_server

LOGIN = json.dumps(index.login())
# Assembled so that no scanner mistakes this file for a leak.
KEY_BEGIN, KEY_END = "-----BEGIN RSA " + "PRIVATE KEY-----", "-----END RSA " + "PRIVATE KEY-----"


class Fixture(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.env = isolated_env(self.base)
        self.enterContext(patch.dict(os.environ, self.env, clear=True))
        self.home = self.base / "home"
        self.addCleanup(mcp_server.set_policy)

    def write(self, files):
        for name, text in files.items():
            (self.base / name).parent.mkdir(parents=True, exist_ok=True)
            (self.base / name).write_text(text, encoding="utf-8")

    def cli(self, *args, code=0, **options):
        result = subprocess.run([sys.executable, str(BIN), *args], env=self.env, cwd=options.pop("cwd", self.base),
                                capture_output=True, text=True, encoding="utf-8", **options)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result

    def ask(self, *args):
        return json.loads(self.cli("ask", "--json", *args).stdout)

    def call(self, name, /, **arguments):
        reply = mcp_server.handle_rpc({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                       "params": {"name": "wayslate_" + name, "arguments": arguments}})
        if "error" in reply:
            return True, reply["error"]["message"]
        return reply["result"]["isError"], reply["result"]["content"][0]["text"]

    def config(self, text):
        self.write({"home/config/knowledge.toml": text})


SOLO = f'[roots.garden]\npath="../garden"\nowner={LOGIN}\n'
SHARED = '[roots.garden]\npath="../garden"\nvisibility="shared"\n'


class RuleAuthority(Fixture):
    REFERENCES = ("~/notes/style.md", "/srv/docs/style.md", "../../shared/style.md", "notes:style.md",
                  "drive:Budget.xlsx")

    def test_an_outside_reference_never_hides_your_own_rules(self):
        self.config(SOLO)
        for reference in self.REFERENCES:
            self.write({"home/rules/user.md": f"- Water seedlings at dawn.\n- Follow {reference} for labels.\n",
                        "garden/RULES.md": f"- Prune seedlings in March.\n- Follow {reference} for beds.\n",
                        "garden/notes.md": f"Seedlings are listed in {reference}.\n"})
            self.cli("index", "update")
            paths = [c["path"] for c in self.ask("seedlings", "--budget", "9000")["chunks"]]
            self.assertEqual(paths, ["RULES.md", "rules/user.md"], reference)

    def test_shared_exports_keep_the_strict_filter(self):
        self.config(SHARED + '[roots.vault]\npath="../vault"\nowner="someone-else"\n')
        self.write({"garden/RULES.md": "- Water seedlings, see ~/notes/style.md.\n", "vault/a.md": "Hidden.\n"})
        self.cli("index", "build")
        self.assertEqual(self.ask("seedlings", "--shared")["chunks"], [])
        self.assertEqual(self.ask("seedlings")["chunks"][0]["path"], "RULES.md")
        # A root that belongs to someone else stays hidden, even from a rule you may read.
        for reference in ("vault:a.md", "../vault/a.md", "garden:../vault/a.md"):
            self.write({"garden/RULES.md": f"- Water seedlings, see {reference}.\n"})
            self.cli("index", "update")
            self.assertEqual(self.ask("seedlings")["chunks"], [], reference)

    def test_project_rules_are_standing_rules_and_come_first(self):
        self.assertEqual(store.evidence("RULES.md"), "standing rule")
        self.assertEqual(store.evidence("rules.md"), "standing rule")
        for path in ("docs/RULES.md", "rules/user.md", "history/RULES.md"):
            self.assertNotEqual(store.evidence(path), "standing rule", path)
        self.config(SOLO)
        self.write({"home/rules/user.md": "- Always write commit subjects in the imperative mood.\n",
                    "garden/RULES.md": "- Commit subjects start with a ticket number.\n",
                    "garden/notes.md": "Commit subjects, commit subjects: the old style is past tense.\n"})
        self.cli("index", "build")
        chunks = self.ask("How should I write commit subjects?")["chunks"]
        self.assertEqual([(c["path"], c["evidence_class"]) for c in chunks[:2]],
                         [("RULES.md", "standing rule"), ("rules/user.md", "standing rule")])
        # A note that repeats the question may lead, but the personal rule still follows the project rule.
        self.write({"garden/notes.md": "How should I write commit subjects? Commit subjects, commit subjects.\n"})
        self.cli("index", "update")
        paths = [c["path"] for c in self.ask("How should I write commit subjects?")["chunks"]]
        self.assertLess(paths.index("RULES.md"), paths.index("rules/user.md"))

    def test_ranking_cutoffs_and_word_forms_never_hide_a_rule(self):
        self.config(SOLO)
        self.write({"home/rules/user.md": "- Every commit needs a ticket.\n",
                    **{f"garden/n{n}.md": "Commits commits commits." for n in range(60)}})
        self.cli("index", "build")
        self.assertEqual(self.ask("commits")["chunks"][0]["path"], "rules/user.md")

        class Embedder:
            def embed(self, texts):
                return [[0.0, 1.0] if "ticket" in text else [1.0, 0.0] for text in texts]

        with store.database(self.home, readonly=True) as db:
            found = query.pack(db, index.sources(), index.login(), "commits", 4096, embedder=Embedder())
        self.assertEqual(found["chunks"][0]["path"], "rules/user.md")

    def test_cjk_rules_compete_by_character_pairs(self):
        self.config(SOLO)
        self.write({"home/rules/user.md": "- 設定ファイルは必ず検証してください。\n",
                    "garden/a.md": "設定ファイルの場所。設定ファイル、設定ファイル。\n"})
        self.cli("index", "build")
        self.assertEqual(self.ask("設定ファイルを検証")["chunks"][0]["path"], "rules/user.md")


class Budget(Fixture):
    def setUp(self):
        super().setUp()
        self.config(SOLO)
        self.write({"home/rules/user.md": "- Water seedlings at dawn.\n",
                    "garden/notes.md": "Seedlings grow in trays.\n"})
        self.cli("index", "build")

    def test_every_omission_is_reported(self):
        pack = self.ask("seedlings", "--budget", "100")
        self.assertEqual((pack["chunks"], pack["omitted_total"]), ([], 2))
        rule, note = pack["omitted"]
        self.assertEqual((rule["path"], rule["lines"], rule["reason"]), ("rules/user.md", "1-1", "budget"))
        self.assertGreater(rule["bytes"], 100)
        self.assertEqual(note["path"], "notes.md")
        self.assertIn("home:rules/user.md", pack["rules_floor"])
        self.assertIn("left out 1 matching rule", pack["rules_floor"])
        text = self.cli("ask", "seedlings", "--budget", "100").stdout
        self.assertIn("OMITTED: 2 matching sections did not fit the budget of 100 bytes", text)
        self.assertIn("- home:rules/user.md lines 1-1", text)
        self.assertIn(pack["rules_floor"], text)

    def test_a_normal_budget_omits_nothing(self):
        pack = self.ask("seedlings")
        self.assertEqual((len(pack["chunks"]), pack["omitted"], pack["omitted_total"]), (2, [], 0))
        self.assertNotIn("left out", pack["rules_floor"])
        self.assertNotIn("OMITTED", self.cli("ask", "seedlings").stdout)

    def test_the_floor_of_a_shared_pack_names_no_private_file(self):
        pack = self.ask("seedlings", "--shared", "--budget", "100")
        self.assertEqual((pack["omitted"], pack["rules_floor"]), ([], "Standing rules: none in this scope."))


class Secrets(Fixture):
    def test_prefixed_names_are_caught_and_counters_are_not(self):
        value = "abcd" + "1234efgh"
        for name in ("DB_PASSWORD", "AWS_SECRET_ACCESS_KEY", "OPENAI_API_KEY", "SLACK_TOKEN", "client_secret",
                     "password", "access_token", "max_token"):
            for text in (f"{name}={value}", f"{name}: {value}", f'"{name}": "{value}"', f"export {name}={value}"):
                self.assertTrue(secrets.has_secret(text), text)
        self.assertTrue(secrets.has_secret("SLACK_TOKEN=12345678"))
        self.assertTrue(secrets.has_secret("max_token=123456:" + value))
        for text in ("max_token=4096", "max_tokens=8192", '"max_token": 4096,', "min-token: 1024", "context_token = 128_000",
                     "tokenizer: fast", "the secretary: Robin", "mypassword policy"):
            self.assertFalse(secrets.has_secret(text), text)
        for text in ("sk-" + "proj-" + "a" * 20, "x_sk-" + "ant-" + "a" * 20, "github_" + "pat_" + "a" * 20,
                     "glpat-" + "a" * 20):
            self.assertTrue(secrets.has_secret(text), text)

    def test_every_chunk_of_a_private_key_stays_out(self):
        self.config(SOLO)
        body = "\n\n".join("QUJD" * 12 + f"{n:04d}" for n in range(3))
        self.write({"garden/key.md": f"Before zebra.\n\n{KEY_BEGIN}\nProc-Type: 4,ENCRYPTED\n\n{body}\n{KEY_END}\n\n"
                                     "After zebra.\n",
                    "garden/cut.md": f"Start zebra.\n\n{KEY_BEGIN}\n\n{body}\n\nPlain zebra words again.\n",
                    "home/library.md": f"{KEY_BEGIN}\n\n{body}\n\n{KEY_END}\n"})
        self.cli("index", "build")
        with store.database(self.home, readonly=True) as db:
            texts = {row[0] for row in db.execute("SELECT text FROM chunks")}
        self.assertEqual(texts, {"Before zebra.", "After zebra.", "Start zebra.", "Plain zebra words again."})
        # The doctor uses the same chunks, so it does not ask for an index that already matches.
        self.assertNotIn("STALE_INDEX", {f["id"] for f in context_doctor.diagnose_home(self.home)})

    def test_older_indexes_rebuild_once(self):
        self.config(SOLO)
        self.write({"garden/RULES.md": "- Water seedlings.\n"})
        with patch.object(store, "INDEX_POLICY", 3), store.database(self.home) as db:
            store.update(db, index.sources())
            db.execute("UPDATE chunks SET class='canonical doc'")
        first = self.cli("ask", "seedlings", "--json")
        self.assertIn("rebuilt", first.stderr)
        self.assertEqual(json.loads(first.stdout)["chunks"][0]["evidence_class"], "standing rule")
        self.assertNotIn("rebuilt", self.cli("ask", "seedlings").stderr)

    def test_a_skipped_rule_is_announced_without_its_value(self):
        self.config(SOLO)
        value = "hunter" + "2222"
        self.write({"home/rules/user.md": f"- Log in with DB_PASSWORD={value}.\n",
                    "garden/a.md": f"DB_PASSWORD={value}\n"})
        shown = self.cli("index", "build").stderr
        self.assertIn("warning: home:rules/user.md lines 1-1", shown)
        self.assertNotIn("garden:a.md", shown)
        self.assertNotIn(value, shown)

    def test_read_only_connections_keep_temporary_text_in_memory(self):
        self.config(SOLO)
        self.write({"garden/a.md": "Seedlings."})
        self.cli("index", "build")
        with store.database(self.home, readonly=True) as db:
            self.assertEqual(db.execute("PRAGMA temp_store").fetchone()[0], 2)


class SharedServer(Fixture):
    def setUp(self):
        super().setUp()
        self.config(f'{SHARED}exclude=["omit*"]\n[roots.vault]\npath="../vault"\nowner={LOGIN}\n')
        self.write({"garden/a.md": "# Beds\n\nPublic beds.\n\n# Links\n\nSee vault:plan.md for more.\n",
                    "garden/data.csv": "SECRETDATA", "vault/plan.md": "SECRETPLAN"})
        self.cli("index", "build")
        mcp_server.set_policy(shared_only=True)

    def test_companion_context_is_checked_before_it_is_read(self):
        self.write({"vault/CONTEXT.toml": 'schema_version = 1\n[projects.SECRETPROJECT]\naliases = ["beds"]\n',
                    "home/.wayslate-state/companions.toml":
                        f"[companions]\n{json.dumps(str(self.base / 'garden'))} = {json.dumps(str(self.base / 'vault'))}\n"})
        repo = str(self.base / "garden")
        for name, arguments, reason in (
                ("route", {"root": repo, "query": "beds"}, "disabled by --shared-only"),
                ("route", {"root": repo, "check": True}, "disabled by --shared-only"),
                ("doctor", {"repo": repo}, "disabled by --shared-only"),
                ("check", {"repo": repo}, "disabled by --shared-only"),
                ("rules_list", {"workspace": repo}, "outside allowed")):
            error, text = self.call(name, **arguments)
            self.assertTrue(error, name)
            self.assertIn(reason, text)
            self.assertNotIn("SECRET", text)
            self.assertNotIn("vault", text)
        self.write({"home/.wayslate-state/companions.toml": "broken ["})
        error, text = self.call("rules_list", workspace=repo)
        self.assertTrue(error)
        self.assertNotIn(str(self.home), text)
        self.write({"home/.wayslate-state/companions.toml": ""})
        self.assertIn("a.md", self.call("slice", path=str(self.base / "garden/a.md"))[1])
        self.assertNotIn("outside allowed", self.call("rules_list", workspace=repo)[1])

    def test_slices_follow_the_include_globs(self):
        error, text = self.call("slice", path=str(self.base / "garden/data.csv"), lines="1:1")
        self.assertTrue(error)
        self.assertNotIn("SECRETDATA", text)

    def test_slices_with_secrets_or_restricted_references_are_withheld(self):
        page = str(self.base / "garden/a.md")
        self.assertIn("Public beds", self.call("slice", path=page, section="beds")[1])
        for arguments in ({"section": "links"}, {"lines": "7:7"}):
            error, text = self.call("slice", path=page, **arguments)
            self.assertTrue(error)
            self.assertIn("withheld", text)
            self.assertNotIn("vault", text)
        self.write({"garden/key.md": f"# Open\n\nFine.\n\n# Key\n\n{KEY_BEGIN}\n\n{'QUJD' * 12}\n\n{KEY_END}\n",
                    "garden/env.md": "# DB_PASSWORD=" + "hunter2222\n\nBody.\n"})
        key = str(self.base / "garden/key.md")
        self.assertFalse(self.call("slice", path=key, section="open")[0])
        self.assertTrue(self.call("slice", path=key, lines="9:9")[0])
        self.assertTrue(self.call("slice", path=str(self.base / "garden/env.md"), outline=True)[0])
        # Without the restriction the owner still reads everything.
        mcp_server.set_policy()
        self.assertIn("vault:plan.md", self.call("slice", path=page, section="links")[1])

    def test_index_warnings_stay_with_the_operator(self):
        self.write({"home/rules/user.md": "- DB_PASSWORD=" + "hunter2222\n"})
        with store.database(self.home) as db:
            data = json.loads(db.execute("SELECT signature FROM settings").fetchone()[0])
            db.execute("UPDATE settings SET signature=?", (json.dumps({**data, "index_policy": 3}),))
        operator = io.StringIO()
        with contextlib.redirect_stderr(operator):
            error, text = self.call("ask", question="beds")
        self.assertFalse(error, text)
        self.assertNotIn("user.md", text)
        self.assertIn("user.md", operator.getvalue())


class Server(Fixture):
    def test_lone_surrogates_do_not_stop_the_stdio_server(self):
        lines = ('{"jsonrpc":"2.0","id":"\\ud83d","method":"\\ud83d"}\n'
                 '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"wayslate_skill_read",'
                 '"arguments":{"name":"\\ud83d"}}}\n{"jsonrpc":"2.0","id":3,"method":"ping"}\n')
        replies = [json.loads(line) for line in self.cli("mcp", input=lines).stdout.splitlines()]
        self.assertEqual([reply["id"] for reply in replies], ["\ud83d", 2, 3])

    def test_initialize_carries_the_rules_floor(self):
        def instructions():
            return mcp_server.handle_rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize"})["result"]["instructions"]

        for needed in ("AI_BOOTSTRAP.md", "wayslate_rules_list", "explicit approval", "wayslate_learn"):
            self.assertIn(needed, instructions())
        self.assertLess(len(instructions()), 2000)
        mcp_server.set_policy(read_only=True)
        self.assertNotIn("wayslate_learn", instructions())

    def test_rules_list_returns_project_rules(self):
        self.config(SOLO)
        self.write({"garden/RULES.md": "- Prune in March.\n", "home/rules/user.md": "- Mine.\n", "empty/a.md": "x",
                    "home/.wayslate-state/companions.toml": ""})
        garden = str(self.base / "garden")
        for arguments in ({"workspace": garden}, {"project": "garden"}):
            error, text = self.call("rules_list", **arguments)
            self.assertFalse(error, text)
            rules = {rule["scope"]: rule for rule in json.loads(text)["rules"]}
            self.assertEqual(list(rules), ["core", "user", "project"])
            self.assertEqual((rules["project"]["text"], rules["project"]["visibility"], rules["project"]["workspace"]),
                             ("- Prune in March.\n", "private", garden))
        only = json.loads(self.call("rules_list", project="garden", scope="project")[1])["rules"]
        self.assertEqual([rule["scope"] for rule in only], ["project"])
        with contextlib.chdir(garden):
            self.assertEqual(len(json.loads(self.call("rules_list")[1])["rules"]), 3)
        with contextlib.chdir(self.base / "empty"):
            self.assertIn("no RULES.md", json.loads(self.call("rules_list")[1])["note"])
        for arguments in ({"workspace": "/"}, {"project": "missing"}, {"project": "home"},
                          {"workspace": garden, "project": "garden"}):
            self.assertTrue(self.call("rules_list", **arguments)[0], arguments)
        mcp_server.set_policy(shared_only=True)
        for arguments in ({"workspace": garden}, {"project": "garden"}):
            error, text = self.call("rules_list", **arguments)
            self.assertTrue(error)
            self.assertNotIn("Prune", text)

    def test_rules_list_follows_a_registered_companion(self):
        self.config(SOLO)
        (self.base / "code").mkdir()
        self.write({"garden/RULES.md": "- Prune.\n", "garden/CONTEXT.toml": "schema_version = 1\n",
                    "home/.wayslate-state/companions.toml":
                        f"[companions]\n{json.dumps(str(self.base / 'code'))} = {json.dumps(str(self.base / 'garden'))}\n"})
        with contextlib.chdir(self.base / "code"):
            self.assertEqual(json.loads(self.call("rules_list", scope="project")[1])["rules"][0]["text"], "- Prune.\n")

    def test_slice_offers_the_option_its_error_suggests(self):
        self.write({"garden/a.md": "# A\n\nShort.\n\n## B\n\n" + "Long text. " * 50 + "\n"})
        page = str(self.base / "garden/a.md")
        self.config(SOLO)
        error, text = self.call("slice", path=page, section="A", max_bytes=100)
        self.assertTrue(error)
        self.assertIn("set shallow to true", text)
        self.assertNotIn("--", text)
        error, text = self.call("slice", path=page, section="A", max_bytes=100, shallow=True)
        self.assertFalse(error, text)
        self.assertNotIn("Long text", text)
        schema = next(tool for tool in mcp_server.TOOLS if tool["name"] == "wayslate_slice")["inputSchema"]
        self.assertEqual(schema["properties"]["shallow"]["type"], "boolean")

    def test_drafts_are_checked_without_touching_the_disk(self):
        self.config(SOLO)
        self.write({"garden/a.md": "Seedlings."})
        self.cli("index", "build")
        ref = self.ask("seedlings")["chunks"][0]["citation"]
        with patch.object(tempfile, "NamedTemporaryFile", side_effect=AssertionError("wrote a file")):
            self.assertFalse(self.call("ask_check", draft_text=f"Seedlings [{ref}].")[0])
            self.assertTrue(self.call("ask_check", draft_text="Seedlings \ud83d [other].")[0])
        self.cli("ask", "--check", "-", input=f"Seedlings [{ref}].")


class Http(Fixture):
    @contextlib.contextmanager
    def server(self, bind, **options):
        started, servers = threading.Event(), []
        real = ThreadingHTTPServer.serve_forever

        def serve(server, *args):
            servers.append(server)
            started.set()
            real(server, 0.01)

        errors = []

        def main():
            try:
                mcp_server.serve_http(bind, None, options.pop("allow_unauthenticated", False), **options)
            except Exception as exc:
                errors.append(exc)
                started.set()

        with patch.object(ThreadingHTTPServer, "serve_forever", serve), contextlib.redirect_stderr(io.StringIO()):
            thread = threading.Thread(target=main, daemon=True)
            thread.start()
            self.assertTrue(started.wait(10))
            if errors:
                raise errors[0]
            try:
                yield servers[0].server_address
            finally:
                servers[0].shutdown()
                thread.join(10)

    def post(self, address, body, host=None):
        connection = http.client.HTTPConnection(*address[:2], timeout=10)
        self.addCleanup(connection.close)
        headers = {"Content-Type": "application/json", **({"Host": host} if host else {})}
        connection.request("POST", "/mcp", body, headers)
        reply = connection.getresponse()
        return reply.status, reply.read()

    def test_lone_surrogates_and_silent_clients(self):
        with patch.object(mcp_server, "HTTP_TIMEOUT", 0.3), self.server("127.0.0.1:0") as address:
            status, body = self.post(address, b'{"jsonrpc":"2.0","id":"\\ud83d","method":"ping"}')
            self.assertEqual((status, json.loads(body)["id"]), (200, "\ud83d"))
            body.decode("ascii")
            with socket.create_connection(address[:2], timeout=10) as silent:
                silent.sendall(b"POST /mcp HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: application/json\r\n"
                               b"Content-Length: 50\r\n\r\n{")
                self.assertEqual(silent.recv(100), b"")
        self.assertEqual(mcp_server.HTTP_TIMEOUT, 30)

    def test_allow_host(self):
        ping = b'{"jsonrpc":"2.0","id":1,"method":"ping"}'
        with self.server("127.0.0.1:0", allow_hosts=["Notes.example:9000"]) as address:
            self.assertEqual(self.post(address, ping, "notes.example:8765")[0], 200)
            self.assertEqual(self.post(address, ping, "other.example")[0], 403)
            self.assertEqual(self.post(address, ping, "bad host")[0], 403)
        with self.assertRaisesRegex(ValueError, "allow-host"):
            mcp_server.serve_http("127.0.0.1:0", None, False, allow_hosts=["bad host"])
        self.assertIn("--allow-host requires --http", self.cli("mcp", "--allow-host", "x", code=2).stderr)

    def test_ipv6_bind(self):
        for bind, expected in {"[::1]:8765": ("::1", 8765), "[0:0:0:0:0:0:0:1]:80": ("::1", 80),
                               "127.0.0.1:1": ("127.0.0.1", 1), "8765": ("127.0.0.1", 8765)}.items():
            self.assertEqual(mcp_server._parse_bind(bind), expected)
        for bind in ("::1:8765", "[::1]", "[x]:1", "host:99999", "host"):
            with self.assertRaises(ValueError, msg=bind):
                mcp_server._parse_bind(bind)
        with self.assertRaisesRegex(ValueError, "non-loopback"):
            mcp_server.serve_http("[::]:0", None, False)
        try:
            with self.server("[::1]:0") as address:
                self.assertEqual(self.post(address, b'{"jsonrpc":"2.0","id":1,"method":"ping"}')[0], 200)
        except OSError:
            self.skipTest("IPv6 loopback unavailable")


class Install(Fixture):
    @unittest.skipIf(os.name == "nt", "POSIX links and modes")
    def test_links_and_modes_survive(self):
        real = self.base / "dotfiles/claude.json"
        self.write({"dotfiles/claude.json": "{}"})
        real.chmod(0o640)
        link = self.base / "account/.claude.json"
        link.symlink_to(real)
        for action in ("--install", "--uninstall"):
            self.cli("mcp", action, "claude-code")
            self.assertTrue(link.is_symlink())
            self.assertEqual(real.stat().st_mode & 0o777, 0o640)
            self.assertEqual("wayslate" in real.read_text(), action == "--install")


class Storage(Fixture):
    def setUp(self):
        super().setUp()
        self.root = self.base / "vault"
        self.root.mkdir()

    def manifest(self, **changes):
        return {
            "schema_version": "wayslate-storage-connector/v1", "connector_id": "demo", "backend_type": "local_fs",
            "root_locator": str(self.root), "approval_mode": "proposal_folder", "write_policy": "approved_apply",
            "capabilities": dict(versioning=False, atomic_cas=True, offline_cache=True,
                                 branch_review=False, binary_attachments=True),
            "auth": {"mode": "none"}, **changes}

    def test_shared_detector_screens_proposals_and_manifests(self):
        connector = drivers.open_connector(self.manifest())
        samples = ("sk-" + "proj-" + "a1" * 12, "sk-" + "ant-" + "a1" * 12, "github_" + "pat_" + "a1" * 12,
                   "glpat-" + "a1" * 12, "DB_PASSWORD=" + "hunter2222", "https://sam:" + "hunter22@example.invalid/x")
        for sample in samples:
            with self.assertRaisesRegex(drivers.StorageConnectorError, "inline secret"):
                connector.stage_proposal("p", f"Use {sample} here.")
            self.assertTrue(sc.detect_inline_secrets(self.manifest(display_name=sample)), sample)
        self.assertFalse((self.root / "proposals").exists())
        connector.stage_proposal("p", "Set max_tokens=8192.")

    def test_the_detector_loads_when_the_file_runs_as_a_script(self):
        code = (f"import sys; sys.path[0] = {str(ROOT / 'tools')!r}; import storage_connector as sc; "
                "found = sc.shared_detector(); print(found('DB_PASSWORD=' + 'a' * 20), found('plain'))")
        result = subprocess.run([sys.executable, "-c", code], env=self.env, cwd=self.base, capture_output=True, text=True)
        self.assertEqual(result.stdout.split(), ["True", "False"], result.stderr)

    def test_a_partial_kit_validates_manifests_but_never_stages_unscreened(self):
        connector = drivers.open_connector(self.manifest())
        with patch.object(sc, "shared_detector", return_value=None):
            self.assertEqual(sc.detect_inline_secrets(self.manifest()), [])
            self.assertTrue(sc.detect_inline_secrets(self.manifest(display_name="glpat-" + "a1" * 12)))
            with self.assertRaisesRegex(drivers.StorageConnectorError, "cannot screen"):
                connector.stage_proposal("p", "plain")

    def test_mount_paths_have_one_spelling(self):
        def errors(path):
            return sc.validate_schema(self.manifest(mounts=[{"surface": "rules", "path": path, "read_only": True}]))

        for path in ("./locked", "locked/.", "x/../locked", "x//locked", "..", "locked\\x", "//"):
            self.assertTrue(any("normalized" in error for error in errors(path)), path)
        for path in ("locked", "locked/", "/locked", "a/b.md", ".", "/", ".hidden", "..notes"):
            self.assertEqual(errors(path), [], path)
        connector = drivers.open_connector(self.manifest(
            mounts=[{"surface": "rules", "path": "caf\u00e9", "read_only": True}]))
        with self.assertRaisesRegex(drivers.StorageConnectorError, "read-only mount"):
            drivers._check_write(connector.manifest, "CAFE\u0301/a.md", commit=True)

    def test_sync_reports_local_files_instead_of_replacing_them(self):
        for name in ("own.md", "edited.md", "same.md", "clean.md"):
            (self.root / name).write_text("one")
        connector, cache = drivers.open_connector(self.manifest()), self.base / "cache"
        self.write({"cache/own.md": "mine", "cache/same.md": "one"})
        report = connector.sync_cache(cache)
        self.assertEqual((report["synced_files"], report["kept_unmanaged"], report["kept_modified"]), (3, ["own.md"], []))
        (cache / "edited.md").write_text("local change")
        for name in ("own.md", "edited.md", "same.md", "clean.md"):
            (self.root / name).write_text("two")
        report = connector.sync_cache(cache)
        self.assertEqual((report["synced_files"], report["kept_unmanaged"], report["kept_modified"]),
                         (2, ["own.md"], ["edited.md"]))
        self.assertEqual({p.name: p.read_text() for p in cache.glob("*.md")},
                         {"own.md": "mine", "edited.md": "local change", "same.md": "two", "clean.md": "two"})
        # Dropping the local change brings the file back under the connector's care.
        (cache / "edited.md").unlink()
        self.assertEqual(connector.sync_cache(cache)["kept_modified"], [])
        self.assertEqual(sorted(p.name for p in cache.iterdir() if p.name.startswith(".")), [".wayslate-cache.json"])

    def test_a_slow_server_cannot_outlast_the_listing_limit(self):
        stop = threading.Event()

        class Drip(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_PROPFIND(self):
                self.send_response(207)
                self.send_header("Content-Length", "100000")
                self.end_headers()
                with contextlib.suppress(OSError):
                    while not stop.wait(0.05):
                        self.wfile.write(b" ")

        server = ThreadingHTTPServer(("127.0.0.1", 0), Drip)
        threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.addCleanup(stop.set)
        connector = drivers.WebDavConnector(
            self.manifest(backend_type="nextcloud_webdav", root_locator=f"http://127.0.0.1:{server.server_port}/dav"),
            limits={"seconds": 0.5})
        started = time.monotonic()
        with self.assertRaisesRegex(drivers.StorageConnectorError, "time limit"):
            connector.list()
        self.assertLess(time.monotonic() - started, 5)


class Guard(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root, self.state = self.base / "product", self.base / "state"
        for folder in (self.root / "notes", self.root / ".git", self.state):
            folder.mkdir(parents=True)
        self.enterContext(patch.dict(os.environ, HOME=str(self.base), USERPROFILE=str(self.base)))

    def check(self, tool, cwd=None, **tool_input):
        return decide({"tool_name": tool, "tool_input": tool_input, "cwd": cwd}, self.root, self.state)

    def assertCommands(self, denied, commands):
        for command in commands:
            self.assertEqual(bool(self.check("Bash", command=command)), denied, command)

    def test_commit_cannot_skip_hooks_with_a_short_flag(self):
        self.assertCommands(True, (
            "git commit -n -m x", "git commit -nm x", "git commit -anm x", "git commit -m x -n", "git commit -m x '-n'",
            "git -C notes commit -qn", "cd notes && git commit -nm x", "sudo git commit -n", "bash -c 'git commit -n -m x'",
            "git commit \\\n -n", "git commit >/dev/null -n", "echo $(git commit -nm x)", "/usr/bin/git commit -an",
            "git commit --no-verif -m x", "git commit -m it's -n"))
        self.assertCommands(False, (
            "git commit -m 'explain the -n flag'", "git commit -m -n", "git commit -mn", "git commit -am new",
            "git commit -F notes/n", "git commit -uno -m x", "git log -n 3", "git commit -m x && head -n 3 a",
            "git commit -m x\nls -n", "git commit -m \"$(cat <<'EOF'\nDon't use git commit -n\nEOF\n)\"",
            "git commit -m x -- -n"))
        self.assertTrue(self.check("shell", command=["git", "commit", "-nm", "x"]))
        self.assertTrue(self.check("shell", command=["bash", "-lc", "git commit -n -m x"]))
        self.assertTrue(self.check("shell", command="git", args=["commit", "-n"]))
        self.assertFalse(self.check("shell", command=["git", "commit", "-m", "-n"]))

    def test_home_shorthand_is_expanded(self):
        for path in ("~/state/receipt.json", "$HOME/state/receipt.json", "${HOME}/state/receipt.json"):
            self.assertTrue(self.check("Write", file_path=path), path)
            self.assertTrue(self.check("Bash", command=f"echo x > {path}"), path)
        self.assertIsNone(self.check("Write", file_path="~/elsewhere/a.md"))
        self.assertCommands(False, ("git show HEAD~1", "ls ~/elsewhere"))

    def test_the_directory_of_a_shell_call_counts(self):
        for key in ("cwd", "workdir", "working_directory"):
            self.assertTrue(self.check("Bash", command="rm receipt.json", **{key: str(self.state)}), key)
        self.assertTrue(self.check("Bash", command="rm receipt.json", cwd="~/state"))
        self.assertTrue(decide({"tool_name": "Bash", "cwd": str(self.state), "tool_input": {"command": "rm a"}},
                               self.root, self.state))
        self.assertCommands(True, ("cat ../state/receipt.json", "cd .. && rm state/receipt.json",
                                   "tool --out=../state/receipt.json"))
        self.assertIsNone(self.check("Bash", command="rm receipt.json", cwd=str(self.root / "notes")))

    def test_patches_and_unknown_fields_are_inspected(self):
        for line in ("Add File: .git/hooks/x", "Update File: .claude/settings.json", "Delete File: ../state/r",
                     "Update File: notes/a.md\n*** Move to: .mcp.json"):
            text = f"*** Begin Patch\n*** {line}\n@@\n+x\n*** End Patch"
            for field in ("input", "patch", "patchText"):
                self.assertTrue(self.check("apply_patch", **{field: text}), (field, line))
            self.assertTrue(decide({"tool_name": "apply_patch", "tool_input": text}, self.root, self.state), line)
        self.assertTrue(self.check("apply_patch", patch="--- a/.git/config\n+++ b/.git/config\n@@\n+x\n"))
        fine = "*** Begin Patch\n*** Update File: notes/a.md\n@@\n+About .git/config\n*** End Patch"
        self.assertIsNone(self.check("apply_patch", input=fine))
        self.assertIsNone(decide({"tool_name": "apply_patch", "tool_input": fine}, self.root, self.state))
        self.assertTrue(self.check("custom_tool", where=".git/config"))
        self.assertIsNone(self.check("Write", file_path="notes/a.md", content=".git/config"))

    def test_letter_case_does_not_hide_a_path(self):
        self.assertTrue(self.check("Write", file_path=".GIT/config"))
        self.assertTrue(self.check("Write", file_path=str(self.base / "STATE" / "receipt.json")))
        self.assertCommands(True, ("cat .Claude/settings.json", f"rm {str(self.state).upper()}/r"))

    def test_a_parent_cannot_be_destroyed(self):
        self.assertCommands(True, (
            "rm -rf .", "rm -rf ../product", f"rm -rf {self.root}", "rm -rf ~", "rm -rf $PWD", "sudo -u sam rm -rf .",
            "cd .. && rm -rf product", "cd notes && rm -rf ..", "(cd notes); rm -rf .", "cd missing; rm -rf .",
            "mv ../product ../gone", "mv -t ../gone ../product", "find . -delete", "find . -type f -exec rm {} +",
            "chmod -R 000 .", "if true; then rm -rf .; fi", "rm -rf ../*", "rm -rf .*", "bash <<EOF\nrm -rf .\nEOF",
            "Remove-Item -Recurse ."))
        self.assertCommands(False, (
            "rm -rf notes", "cd notes && rm -rf .", "mv notes/a.md .", "find . -name '*.pyc' -delete", "rm -rf build/*",
            "chmod +x notes/run", "ls .", "cat > notes/a.md <<'EOF'\nDon't run rm -rf .\nEOF", "echo rm -rf ."))
        self.assertTrue(self.check("delete_directory", path="."))
        self.assertTrue(self.check("move_file", source=str(self.root), destination="/elsewhere"))
        self.assertIsNone(self.check("move_file", source="notes/a.md", destination="."))
        self.assertIsNone(self.check("delete_file", path="notes/a.md"))


class Reconcile(unittest.TestCase):
    def test_a_history_gap_is_a_conflict(self):
        spec = importlib.util.spec_from_file_location("reconcile_0201", ROOT / "modules/private-state/reconcile.py")
        module = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {spec.name: module}):
            spec.loader.exec_module(module)

        def propose(state, base, path):
            return state.apply(module.DeltaProposal("sam", base, (module.SemanticOperation("set", path, 1),)))

        state = module.OptimisticReconciler({"a": 0}, version=5)
        reply = propose(state, 3, "b")
        self.assertEqual((reply["ok"], reply["status"], reply["state_mutated"]), (False, "CONFLICT", False))
        self.assertEqual(reply["conflicts"], [{"path": "b", "missing_versions": 2, "reason": "INCOMPLETE_HISTORY"}])
        self.assertTrue(propose(state, 5, "a")["ok"])
        self.assertTrue(propose(state, 6, "b")["ok"])
        self.assertEqual(propose(state, 5, "c")["status"], "RECONCILED")
        del state.state.history[1]
        self.assertEqual(propose(state, 5, "d")["status"], "CONFLICT")
        self.assertNotIn("d", state.state.data)


if __name__ == "__main__":
    unittest.main()
