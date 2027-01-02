"""0.27: one MCP server for several clients at once, evidence packs by ID, projects, the lite profile, hosts, and remote installs."""
import contextlib
import http.client
import io
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
import unittest
from http.server import ThreadingHTTPServer
from unittest import mock

from tests._env import isolated_env

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from wayslate import (ask, client_config, common, hook_clients, index, journal, mcp_http, mcp_install, mcp_policy,  # noqa: E402
                      mcp_server, replay)
from modules.knowledge import store  # noqa: E402

LITE = {"ask", "ask_check", "slice", "rules_list", "learn"}
URL = "https://notes-pc.tail1.ts.net/mcp"


def tree(root):
    return {path.relative_to(root).as_posix(): path.read_bytes() for path in root.rglob("*") if path.is_file()}


class NoStream(io.TextIOBase):
    """Standard output while tools run. Over stdio it is the protocol itself, so a single stray word breaks a client."""

    def write(self, text):
        raise AssertionError(f"a tool wrote to the standard output of the server: {text!r}")


class Fixture(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(mock.patch.dict(os.environ, isolated_env(self.base), clear=True))
        self.home = self.base / "home"
        self.state = self.home / ".wayslate-state"
        self.addCleanup(mcp_server.set_policy)
        self.addCleanup(ask._packs_by_id.clear)
        (self.base / "elsewhere").mkdir()
        self.enterContext(contextlib.chdir(self.base / "elsewhere"))

    def write(self, files):
        for name, text in files.items():
            (self.base / name).parent.mkdir(parents=True, exist_ok=True)
            (self.base / name).write_text(text, encoding="utf-8", newline="\n")

    def populate(self):
        """Two shared projects and a private one. Every root and the home say `needle`."""
        owner = json.dumps(index.login())
        self.write({
            "home/config/knowledge.toml":
                '[roots.garden]\npath = "../garden"\nvisibility = "shared"\n'
                '[roots.kitchen]\npath = "../kitchen"\nvisibility = "shared"\n'
                f'[roots.vault]\npath = "../vault"\nowner = {owner}\n',
            "home/rules/user.md": "A needle for HOMECANARY.\n",
            "home/handoffs/garden/a.md": "needle handoff of the garden\n",
            "home/handoffs/kitchen/b.md": "needle handoff of the kitchen\n",
            "garden/a.md": "The garden needle is green.\n", "kitchen/b.md": "The kitchen needle is made of steel.\n",
            "vault/v.md": "The needle of VAULTCANARY.\n",
        })
        with store.database(self.home) as db:
            store.update(db, index.sources())

    def call(self, tool, /, **arguments):
        reply = mcp_server.handle_rpc({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                       "params": {"name": "wayslate_" + tool, "arguments": arguments}})
        if "error" in reply:
            return True, reply["error"]["message"]
        return reply["result"]["isError"], reply["result"]["content"][0]["text"]

    def names(self):
        return {tool["name"].removeprefix("wayslate_") for tool in mcp_server.available_tools()}

    def cli(self, *args, code=0, **options):
        shown = subprocess.run([sys.executable, "-B", str(ROOT / "tools/bin/wayslate"), *args], capture_output=True, text=True,
                               encoding="utf-8", timeout=60, **options)
        self.assertEqual(shown.returncode, code, shown.stdout + shown.stderr)
        return shown

    @contextlib.contextmanager
    def server(self, bind="127.0.0.1:0", **options):
        """A real server in a thread. Yields a function that posts one tool call, its port and the operator's messages."""
        servers, ready, operator = [], threading.Event(), io.StringIO()

        class Recorder(ThreadingHTTPServer):
            def server_activate(self):
                super().server_activate()
                servers.append(self)
                ready.set()

        thread = threading.Thread(target=mcp_server.serve_http, args=(bind, None, False), kwargs=options, daemon=True)
        with mock.patch.object(mcp_server, "ThreadingHTTPServer", Recorder), mock.patch.object(sys, "stderr", operator):
            thread.start()
            self.assertTrue(ready.wait(10))
            while "listening" not in operator.getvalue():  # it has kept its standard error by then
                time.sleep(0.005)
        port = servers[0].server_address[1]

        def post(message, host="127.0.0.1", method="POST", path="/mcp"):
            with contextlib.closing(http.client.HTTPConnection("127.0.0.1", port, timeout=60)) as connection:
                connection.request(method, path, json.dumps(message) if message else None,
                                   {"Content-Type": "application/json", "Host": host})
                reply = connection.getresponse()
                return reply.status, json.loads(reply.read())

        try:
            yield post, port, operator
        finally:
            servers[0].shutdown()
            thread.join(10)


def tool_call(tool, **arguments):
    return {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "wayslate_" + tool, "arguments": arguments}}


class ManyClientsAtOnce(Fixture):
    def together(self, *clients):
        """Run every client in a thread of its own, all from the same moment, with as many switches as Python allows."""
        start, errors = threading.Barrier(len(clients)), []

        def run(client):
            try:
                start.wait(10)
                client()
            except BaseException as error:  # noqa: BLE001 - a failed assertion in a thread has to reach the test
                errors.append(error)

        self.addCleanup(sys.setswitchinterval, sys.getswitchinterval())
        sys.setswitchinterval(1e-5)
        threads = [threading.Thread(target=run, args=(client,)) for client in clients]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(120)
        if errors:
            raise errors[0]

    def test_four_clients_and_two_projects_never_share_a_pack_and_write_nothing(self):
        self.populate()
        before = tree(self.base)
        if os.name == "posix" and os.geteuid():
            self.state.chmod(0o500)
            self.addCleanup(self.state.chmod, 0o700)
        mcp_server.set_policy(read_only=True, shared_only=True)
        seen, lock = [], threading.Lock()
        with self.server() as (post, _, _), mock.patch.object(sys, "stdout", NoStream()):
            def client(project, other, word):
                def run():
                    for _ in range(6):
                        status, reply = post(tool_call("ask", question="needle", project=project))
                        text = reply["result"]["content"][0]["text"]
                        self.assertEqual((status, reply["result"]["isError"]), (200, False), text)
                        pack_id = re.search(r"^Pack-ID: ([0-9a-f]{16})$", text, re.M)[1]
                        reference = re.search(rf"^\[({project}:[^\]]+)\] CURRENT", text, re.M)[1]
                        self.assertNotIn(f"[{other}:", text)
                        good = post(tool_call("ask_check", draft_text=f"It is {word} [{reference}].", pack_id=pack_id))[1]["result"]
                        self.assertFalse(good["isError"], good)
                        with lock:
                            foreign = next((item for item in seen if item[0] == other), None)
                            seen.append((project, pack_id, reference))
                        if foreign:  # the pack of another client never vouches for this answer
                            wrong = post(tool_call("ask_check", draft_text=f"It is {word} [{reference}].", pack_id=foreign[1]))
                            self.assertIn("CITATION_NOT_VALID", wrong[1]["result"]["content"][0]["text"])
                        replayed = post(tool_call("replay"))[1]["result"]
                        self.assertEqual((replayed["isError"], replayed["content"][0]["text"]), (False, "OK: 8/8 replay cases passed"))
                return run

            self.together(*[client("garden", "kitchen", "green"), client("kitchen", "garden", "steel")] * 2)
        self.assertEqual(len({pack_id for _, pack_id, _ in seen}), 24)
        self.assertEqual(tree(self.base), before)
        self.assertEqual(list(self.state.glob("index.sqlite-*")), [])

    def test_a_private_warning_of_one_client_never_reaches_another(self):
        self.populate()
        mcp_server.set_policy(read_only=True, shared_only=True)
        real = index.refresh

        def refresh(*args, say, **options):
            for _ in range(20):
                say("warning: vault:/private/VAULTCANARY.md cannot be read")
            return real(*args, say=say, **options)

        answers = []
        with mock.patch.object(index, "refresh", refresh), self.server() as (post, _, operator), \
                mock.patch.object(sys, "stdout", NoStream()):
            def asks():
                answers.extend(post(tool_call("ask", question="needle", project="garden")) for _ in range(15))

            def replays():
                answers.extend(post(tool_call("replay")) for _ in range(40))

            def reads():
                answers.extend(post(tool_call("slice", path=str(self.base / "garden/a.md"), lines="1:1")) for _ in range(40))

            self.together(asks, asks, replays, reads)
        self.assertEqual(len(answers), 110)
        self.assertEqual({(status, reply["result"]["isError"]) for status, reply in answers}, {(200, False)})
        self.assertNotIn("CANARY", json.dumps(answers))
        self.assertEqual(operator.getvalue().count("VAULTCANARY"), 600)  # all of them, and only there

    def test_clients_that_write_keep_their_receipts_and_one_index(self):
        self.populate()
        packs = []
        with self.server() as (post, _, _):
            def client(number):
                def run():
                    for turn in range(3):
                        self.write({f"garden/n{number}-{turn}.md": f"zebra{number}x{turn} in the garden\n"})
                        text = post(tool_call("ask", question=f"zebra{number}x{turn}", project="garden"))[1]["result"]["content"][0]["text"]
                        self.assertIn(f"n{number}-{turn}.md", text)
                        packs.append(re.search(r"Pack-ID: (\w+)", text)[1])
                return run
            self.together(*map(client, range(4)))
        self.assertEqual(len(set(packs)), 12)
        self.assertEqual({path.stem for path in (self.state / "packs").iterdir()}, set(packs))
        with store.database(self.home, readonly=True) as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(db.execute("SELECT count(*) FROM chunks WHERE text LIKE 'zebra%'").fetchone()[0], 12)

    def test_no_tool_touches_the_standard_streams(self):
        self.populate()
        self.write({"garden/CONTEXT.toml": 'schema_version = 1\n[[projects]]\nid = "garden"\nlabel = "Garden"\n'})
        subprocess.run(["git", "init", "-q", str(self.base / "garden")], check=True)
        garden = str(self.base / "garden")
        calls = {"ask": {"question": "needle"}, "ask_check": {"draft_text": "UNKNOWN"}, "slice": {"path": garden + "/a.md"},
                 "route": {"root": garden, "query": "nothing like it"}, "check": {"repo": garden},
                 "doctor": {"repo": garden, "home": True}, "skills_list": {}, "skill_read": {"name": "diagnose"},
                 "learn": {"slug": "one", "note": "Water the roses."}, "rules_list": {"workspace": garden},
                 "rule_cards": {"query": "commit"}, "review_list": {"inbox": True}, "replay": {}, "where": {}, "fleet": {},
                 "team_status": {"repo": garden}, "journal": {"workspace": garden, "action": "add", "text": "[LOG] DONE"},
                 "reflect": {"workspace": garden}, "quota": {"action": "status", "no_probe": True}}
        self.assertEqual(set(calls), self.names())
        # Whatever these two could warn about: a journal that is on, and a context folder that is gone.
        (self.state / "journal").mkdir(parents=True)
        self.write({"home/.wayslate-state/companions.toml": f"[companions]\n{json.dumps(garden)} = {json.dumps(str(self.base / 'gone'))}\n"})
        self.addCleanup((self.state / "companions.toml").unlink)
        streams = NoStream(), NoStream(), NoStream()
        with mock.patch.multiple(sys, stdin=streams[0], stdout=streams[1], stderr=streams[2]):
            for tool, arguments in calls.items():
                with self.subTest(tool):
                    text = self.call(tool, **arguments)[1]
                    self.assertNotIn("a tool wrote", text)
                    self.assertTrue(text)
                    self.assertEqual((sys.stdin, sys.stdout, sys.stderr), streams)

    def test_a_replay_waits_for_a_module_that_another_one_is_loading(self):
        self.write({"slow.py": "import time\ntime.sleep(0.2)\nREADY = True\n"})
        self.addCleanup(sys.modules.pop, "wayslate_slow_module", None)
        ready = []
        with mock.patch.object(replay.replay_harness, "ROOT", self.base):
            self.together(*[lambda: ready.append(replay.replay_harness._load_module("wayslate_slow_module", "slow.py").READY)] * 3)
        self.assertEqual(ready, [True] * 3)

    @unittest.skipUnless(os.name == "posix", "only POSIX drops the locks of a file with any of its descriptors")
    def test_a_reader_does_not_take_the_lock_from_a_writer_of_the_same_process(self):
        self.populate()
        probe = ("import sqlite3, sys\nwith sqlite3.connect(sys.argv[1], timeout=0) as db:\n    try:\n"
                 "        db.execute('BEGIN IMMEDIATE')\n    except sqlite3.OperationalError:\n        sys.exit(7)\n")

        def locked_out():
            return subprocess.run([sys.executable, "-c", probe, str(self.state / "index.sqlite")]).returncode == 7

        with store.database(self.home) as writer:
            writer.execute("BEGIN IMMEDIATE")
            self.assertTrue(locked_out())
            for _ in range(3):
                with store.database(self.home, readonly=True), store.database(self.home):
                    pass
            self.assertTrue(locked_out())
            self.assertEqual(sum(map(len, store._waiting.values())), 1)  # one descriptor waits, however many readers came
            writer.rollback()
        self.assertFalse(locked_out())
        self.assertEqual((store._connections, store._waiting), ({}, {}))


class PacksAndProjects(Fixture):
    def setUp(self):
        super().setUp()
        self.populate()

    def ask(self, **options):
        return ask.ask_pack(**{"question": "needle", "cwd": self.base / "elsewhere", "read_only": True, **options})

    def check(self, answer, **options):
        return ask.check_answer(**{"answer_text": answer, "cwd": self.base / "elsewhere", "read_only": True, **options})

    def paths(self, pack):
        return {f"{chunk['repo']}:{chunk['path']}" for chunk in pack["chunks"]}

    def scope_of(self, **options):
        """The rows of the temporary table through which a question reads."""
        found, real = [], ask.pack

        def spy(db, *args, **named):
            found.extend(row[0] for row in db.execute("SELECT repo FROM temp.scope"))
            return real(db, *args, **named)
        with mock.patch.object(ask, "pack", spy):
            self.ask(**options)
        return found

    def test_a_private_pack_means_nothing_to_a_shared_check(self):
        private, shared = self.ask(), self.ask(shared=True)
        reference = next(c["citation"] for c in shared["chunks"] if c["repo"] == "garden")
        answer = f"It is green [{reference}]."
        self.assertEqual(self.check(answer, pack_id=shared["pack_id"], shared=True)[0], 0)
        self.assertEqual(self.check(answer, pack_id=private["pack_id"])[0], 0)
        messages = set()
        for wrong in (private["pack_id"], "0" * 16, "../../rules/user", "A" * 16, "", 5):
            with self.assertRaises(ValueError) as caught:
                self.check(answer, pack_id=wrong, shared=True)
            messages.add(str(caught.exception))
        self.assertEqual(len(messages), 1)
        mcp_server.set_policy(shared_only=True)
        error, text = self.call("ask_check", draft_text=answer, pack_id=private["pack_id"])
        self.assertEqual((error, text), (True, messages.pop()))
        # The same after both are only files, as they are for another process.
        written = self.ask(read_only=False)["pack_id"]
        ask._packs_by_id.clear()
        self.assertEqual(self.check(answer, pack_id=written)[0], 0)
        self.assertTrue(self.call("ask_check", draft_text=answer, pack_id=written)[0])

    def test_a_shared_project_is_its_root_alone_and_private_names_stay_secret(self):
        self.assertEqual(self.scope_of(shared=True, project="garden"), ["garden"])
        self.assertEqual(self.scope_of(shared=True, workspace=self.base / "garden"), ["garden"])
        mcp_server.set_policy(shared_only=True)
        error, text = self.call("ask", question="needle", project="garden", budget=9000)
        self.assertFalse(error, text)
        self.assertIn("garden needle", text)
        for kept_out in ("CANARY", "kitchen", "handoff", "home:"):
            self.assertNotIn(kept_out, text)
        refusals = {self.call("ask", question="needle", project=name) for name in ("vault", "nobody", "home", "GARDEN", "../vault")}
        self.assertEqual(refusals, {(True, ask.NO_SHARED_SCOPE)})
        self.assertEqual({self.call("ask_check", draft_text="UNKNOWN", project=name) for name in ("vault", "nobody")},
                         {(True, ask.NO_SHARED_SCOPE)})
        folders = {self.call("ask", question="needle", workspace=str(self.base / name)) for name in ("vault", "nowhere", "home")}
        self.assertEqual(folders, {(True, "workspace outside allowed workspace roots")})
        mcp_server.set_policy()  # one client of a private server asks for a shared answer
        self.assertEqual({self.call("ask", question="needle", shared=True, **{key: value}) for key, value in (
            ("project", "vault"), ("project", "nobody"), ("workspace", str(self.base / "vault")), ("workspace", str(self.home)))},
            {(True, ask.NO_SHARED_SCOPE)})

    def test_a_private_project_adds_the_home_its_sources_and_its_own_handoffs(self):
        self.assertEqual(set(self.scope_of(project="garden")), {"home", "garden"})
        self.assertEqual(self.paths(self.ask(project="garden", budget=9000)),
                         {"garden:a.md", "home:rules/user.md", "home:handoffs/garden/a.md"})
        self.assertEqual(self.paths(self.ask(workspace="../kitchen", budget=9000)),
                         {"kitchen:b.md", "home:rules/user.md", "home:handoffs/kitchen/b.md"})
        self.write({"garden/CONTEXT.toml": '[[sources]]\nid = "steel"\npath = "../kitchen"\n'})
        self.assertEqual(set(self.scope_of(project="garden")), {"home", "garden", "kitchen"})
        self.assertEqual(self.scope_of(project="garden", shared=True), ["garden"])
        with self.assertRaisesRegex(ValueError, "Known roots: garden, kitchen, vault"):
            self.ask(project="nobody")
        with self.assertRaisesRegex(ValueError, "in no knowledge root"):
            self.ask(workspace=self.base / "elsewhere")
        with self.assertRaisesRegex(ValueError, "not both"):
            self.ask(project="garden", workspace=self.base / "garden")
        self.assertIn("not both", self.call("ask", question="needle", project="garden", workspace=".")[1])

    def test_a_workspace_stands_for_its_companion(self):
        self.write({"code/main.py": "", "vault/CONTEXT.toml": "schema_version = 1\n",
                    "home/.wayslate-state/companions.toml":
                        f"[companions]\n{json.dumps(str(self.base / 'code'))} = {json.dumps(str(self.base / 'vault'))}\n"})
        self.assertIn("vault:v.md", self.paths(self.ask(workspace=self.base / "code")))
        self.assertEqual(set(self.scope_of(workspace=self.base / "code")), set(self.scope_of(cwd=self.base / "code")))
        with self.assertRaisesRegex(ValueError, ask.NO_SHARED_SCOPE):
            self.ask(workspace=self.base / "code", shared=True)

    def test_since_reaches_the_tool(self):
        old = self.base / "garden/a.md"
        os.utime(old, (10**9, 10**9))
        for since, expected in (("7d", False), ("2001-01-01", True)):
            error, text = self.call("ask", question="needle", project="garden", since=since)
            self.assertEqual((error, "garden:a.md" in text), (False, expected), since)
        error, text = self.call("ask", question="needle", since="yesterday")
        self.assertEqual((error, "is not a date" in text), (True, True))
        self.assertIn("budget must be a positive integer", self.call("ask", question="needle", budget=-1)[1])

    def test_read_only_packs_stay_in_memory_and_the_oldest_ones_go(self):
        before = tree(self.home)
        first = self.ask(shared=True)["pack_id"]
        with mock.patch.object(ask, "MAX_PACKS", 3):
            kept = [self.ask(shared=True)["pack_id"] for _ in range(2)]
            self.check("UNKNOWN", pack_id=first, shared=True)  # used again, so it is not the oldest one now
            kept.append(self.ask(shared=True)["pack_id"])
            self.assertEqual([pack_id for _, pack_id in ask._packs_by_id], [kept[1], first, kept[2]])
        with self.assertRaisesRegex(ValueError, "has that ID"):
            self.check("UNKNOWN", pack_id=kept[0], shared=True)
        self.assertEqual(tree(self.home), before)

    def test_without_an_id_the_check_uses_the_last_question_of_that_project(self):
        garden, kitchen = (self.ask(project=name, question=f"needle {name}") for name in ("garden", "kitchen"))
        self.check("UNKNOWN", pack_id=garden["pack_id"])
        for name in ("garden", "kitchen"):
            self.assertEqual(self.check("UNKNOWN", project=name)[1]["question"], f"needle {name}")
        reference = next(c["citation"] for c in kitchen["chunks"] if c["repo"] == "kitchen")
        self.assertEqual(self.check(f"It is steel [{reference}].", project="kitchen")[0], 0)
        self.assertEqual(self.check(f"It is steel [{reference}].", project="garden")[0], 1)
        self.assertEqual(self.check(f"It is steel [{reference}].", project="garden", pack_id=kitchen["pack_id"])[0], 1)

    def test_the_command_line_keeps_32_packs_and_the_last_one(self):
        packs = self.state / "packs"
        packs.mkdir()
        for number in range(40):
            (packs / f"{number:016x}.json").write_text("{}", encoding="utf-8")
            os.utime(packs / f"{number:016x}.json", (number, number))
        shown = json.loads(self.cli("ask", "needle", "--project", "garden", "--json").stdout)
        self.assertEqual({path.stem for path in packs.iterdir()}, {f"{number:016x}" for number in range(9, 40)} | {shown["pack_id"]})
        self.assertNotIn("warnings", shown)
        self.assertEqual(self.paths(shown), {"garden:a.md", "home:rules/user.md", "home:handoffs/garden/a.md"})
        self.assertEqual(len(list(self.state.glob("last-pack-*.json"))), 1)
        reference = next(c["citation"] for c in shown["chunks"] if c["repo"] == "garden")
        text = self.cli("ask", "steel").stdout  # another last pack
        self.assertRegex(text, r"(?m)^Pack-ID: [0-9a-f]{16}$")
        answer = f"It is green [{reference}]."
        self.cli("ask", "--check", "-", "--pack-id", shown["pack_id"], input=answer)
        self.cli("ask", "--check", "-", "--project", "garden", input=answer)
        self.assertIn("has that ID", self.cli("ask", "--check", "-", "--pack-id", shown["pack_id"], "--shared", input=answer, code=1).stderr)
        self.assertIn("goes with --check", self.cli("ask", "needle", "--pack-id", shown["pack_id"], code=1).stderr)

    def test_warnings_are_data_and_nothing_is_printed(self):
        self.state.joinpath("index.sqlite").unlink()
        told = []
        with mock.patch.multiple(sys, stdout=NoStream(), stderr=NoStream()):
            result = self.ask(read_only=False, notify=told.append)
        self.assertEqual(result["warnings"], ["knowledge: building the index (first use)"])
        self.assertEqual(told, result["warnings"])

    def test_a_failure_never_names_a_private_place_to_a_shared_client(self):
        operator = io.StringIO()
        cases = {PermissionError(13, "denied", "/private/VAULTCANARY"): False, ValueError("[roots.VAULTCANARY] needs a path"): False,
                 ValueError("invalid TOML in /private/VAULTCANARY"): False, ValueError("C:\\VAULTCANARY is gone"): False,
                 ValueError("resource not allowed: wayslate://home/x"): True, ValueError("Run `wayslate index build`"): True}
        with contextlib.redirect_stderr(operator):
            for error, shown in cases.items():
                self.assertEqual(mcp_policy.failure_text(error, True) == str(error), shown, error)
                self.assertNotIn("CANARY", mcp_policy.failure_text(error, True))
                self.assertEqual(mcp_policy.failure_text(error, False), str(error))
            mcp_server.set_policy(shared_only=True)
            with mock.patch.object(index, "sources", side_effect=PermissionError(13, "denied", "/private/VAULTCANARY")):
                for tool, arguments in (("ask", {"question": "x"}), ("ask_check", {"draft_text": "x"}),
                                        ("rules_list", {"project": "x"}), ("slice", {"path": str(ROOT / "README.md")})):
                    self.assertNotIn("CANARY", self.call(tool, **arguments)[1], tool)
        self.assertIn("VAULTCANARY", operator.getvalue())


class Profiles(Fixture):
    def size(self):
        return len(json.dumps(mcp_server.available_tools(), separators=(",", ":"), ensure_ascii=False).encode())

    def test_lite_offers_five_tools_and_refuses_the_others(self):
        full = self.size()
        self.assertEqual(len(self.names()), 19)
        self.assertLess(full, 9500)
        mcp_server.set_policy(profile="lite")
        self.assertEqual(self.names(), LITE)
        self.assertLess(self.size(), 2400)
        self.assertLess(self.size(), full / 2)
        self.assertEqual(self.call("where"), (True, "wayslate_where is disabled by --profile lite"))
        self.assertEqual(self.call("nothing"), (True, "unknown tool: wayslate_nothing"))
        self.assertFalse(self.call("rules_list", scope="core")[0])
        text = mcp_server.server_instructions()
        self.assertNotIn("wayslate_skill_read", text)
        self.assertLessEqual(len(text.encode()), 2000)
        mcp_server.set_policy(profile="lite", shared_only=True)
        self.assertEqual(self.names(), LITE - {"learn"})
        self.assertIn("--shared-only", self.call("learn", slug="a", note="b")[1])
        with self.assertRaisesRegex(ValueError, "unknown profile"):
            mcp_server.set_policy(profile="tiny")

    def test_the_flag_reaches_a_server_and_an_installed_entry(self):
        request = '{"jsonrpc":"2.0","id":1,"method":"tools/list"}\n'
        listed = json.loads(self.cli("mcp", "--profile", "lite", "--shared-only", input=request).stdout)["result"]["tools"]
        self.assertEqual({tool["name"].removeprefix("wayslate_") for tool in listed}, LITE - {"learn"})
        file = self.base / "client.json"
        self.cli("mcp", "--install", "cursor", "--profile", "lite", "--read-only", "--config-path", str(file))
        self.assertEqual(json.loads(file.read_text(encoding="utf-8"))["mcpServers"]["wayslate"]["args"],
                         ["mcp", "--read-only", "--profile", "lite"])


class JournalAndReflect(Fixture):
    """Both read the private home. Notes can also be written, and a proposal only from the person's own terminal."""

    def setUp(self):
        super().setUp()
        self.populate()
        (self.state / "journal").mkdir()
        self.garden = str(self.base / "garden")

    def test_show_and_add_work_on_the_notes_of_one_project(self):
        self.assertEqual(self.call("journal", action="add", workspace=self.garden, text="[LOG] IN_PROGRESS: water the roses"),
                         (False, "noted: IN_PROGRESS"))
        self.assertEqual(self.call("journal", action="add", workspace=str(self.base / "kitchen"), text="KITCHENCANARY")[0], False)
        for arguments in ({}, {"action": "show"}):
            error, text = self.call("journal", workspace=self.garden, **arguments)
            self.assertEqual((error, "water the roses" in text, "CANARY" in text), (False, True, False), text)
            self.assertTrue(text.startswith("JOURNAL != CONTEXT"))
        self.assertIn("No turns noted here.", self.call("journal", workspace=self.garden, since="2100-01-01")[1])
        self.call("journal", action="add", workspace=self.garden, text="[LOG] DONE")
        self.assertNotIn("roses", self.call("journal", workspace=self.garden, limit=1)[1])
        token = "gh" + "p_" + "A1b2" * 9
        error, text = self.call("journal", action="add", workspace=self.garden, text=f"use {token}")
        self.assertEqual((error, "REJECTED" in text, token in text), (True, True, False))
        for arguments in ({"action": "add"}, {"action": "off"}, {"action": "ADD", "text": "x"}, {"since": "soon"}, {"limit": -1}):
            self.assertTrue(self.call("journal", workspace=self.garden, **arguments)[0], arguments)

    def test_a_read_only_server_shows_notes_and_adds_none(self):
        self.call("journal", action="add", workspace=self.garden, text="water the roses")
        before = tree(self.base)
        mcp_server.set_policy(read_only=True)
        self.assertIn("journal", self.names())
        self.assertIn("water the roses", self.call("journal", workspace=self.garden)[1])
        for action in ("add", "ADD", "", None, "delete", 1, ["add"], {"a": 1}, True):
            error, text = self.call("journal", action=action, workspace=self.garden, text="CANARY")
            self.assertEqual((error, "disabled by --read-only" in text), (True, True), action)
        self.assertFalse(self.call("reflect", workspace=self.garden)[0])
        self.assertFalse(self.call("ask", question="needle", include_journal=True, workspace=self.garden)[0])
        self.assertEqual(tree(self.base), before)
        limits = mcp_policy.ServerPolicy(read_only=True)
        self.assertEqual([limits.denial("wayslate_journal", arguments) is None for arguments in
                          (None, {}, {"action": "show"}, {"action": "add"}, {"action": "x"})], [True, True, True, False, False])
        self.assertIsNone(mcp_policy.ServerPolicy().denial("wayslate_journal", {"action": "add"}))

    def test_a_shared_server_and_the_lite_profile_have_neither(self):
        self.call("journal", action="add", workspace=self.garden, text="NOTECANARY")
        mcp_server.set_policy(shared_only=True)
        self.assertEqual(len(self.names()), 7)
        self.assertFalse(self.names() & {"journal", "reflect"})
        for tool in ("journal", "reflect"):
            self.assertEqual(self.call(tool, workspace=self.garden), (True, f"wayslate_{tool} is disabled by --shared-only"))
        self.assertEqual(self.call("ask", question="needle", include_journal=True), (True, ask.NO_SHARED_JOURNAL))
        self.assertNotIn("CANARY", self.call("ask", question="NOTECANARY needle")[1].split("\n", 1)[1])
        mcp_server.set_policy(profile="lite")
        self.assertEqual(self.names(), LITE)
        self.assertEqual(self.call("journal"), (True, "wayslate_journal is disabled by --profile lite"))

    def test_an_answer_can_have_notes_unless_it_is_shared(self):
        self.call("journal", action="add", workspace=self.garden, text="[LOG] DONE: sharpened the needle")
        text = self.call("ask", question="needle", workspace=self.garden, include_journal=True)[1]
        self.assertIn("sharpened the needle", text.split("JOURNAL != CONTEXT")[1])
        self.assertNotIn("JOURNAL", self.call("ask", question="needle", workspace=self.garden)[1])
        self.assertEqual(self.call("ask", question="needle", workspace=self.garden, include_journal=True, shared=True), (True, ask.NO_SHARED_JOURNAL))
        with self.assertRaisesRegex(ValueError, "private to this computer"):
            ask.ask_pack(question="needle", cwd=self.garden, shared=True, include_journal=True)

    def test_only_folders_that_the_server_may_read(self):
        secret = self.base / "secret"
        self.write({"secret/CONTEXT.toml": '[[projects]]\nid = "s"\n', "home/handoffs/secret/a.md": "HANDOFFCANARY\n", "secret/RULES.md": "- RULECANARY\n",
                    "secret/sub/a.md": "x\n"})
        journal.append(secret, journal.OPEN, "NOTECANARY", "s")
        for folder in (secret, secret / "sub", "/", "~", "../secret", str(self.base)):
            for tool, arguments in (("journal", {}), ("journal", {"action": "add", "text": "x"}), ("reflect", {}),
                                    ("ask", {"question": "needle", "include_journal": True})):
                error, text = self.call(tool, workspace=str(folder), **arguments)
                self.assertEqual((error, "CANARY" in text), (True, False), (tool, folder, text))
        # A folder that is allowed does not open the workspace around it.
        with mock.patch.dict(os.environ, WAYSLATE_MCP_ALLOWED_ROOTS=str(secret / "sub")):
            outside = (True, "workspace outside allowed workspace roots")
            for tool, arguments in (("journal", {}), ("reflect", {}), ("ask", {"question": "needle", "include_journal": True})):
                self.assertEqual(self.call(tool, workspace=str(secret / "sub"), **arguments), outside, tool)
            # Nor does a knowledge root inside it.
            config = self.home / "config/knowledge.toml"
            self.write({"home/config/knowledge.toml": config.read_text(encoding="utf-8") + '[roots.sub]\npath = "../secret/sub"\nvisibility = "shared"\n'})
            self.assertEqual(self.call("ask", question="needle", project="sub", include_journal=True), outside)
            with contextlib.chdir(secret / "sub"):  # a server that runs there may see the workspace around it
                self.assertIn("NOTECANARY", self.call("journal")[1])
        # Without a folder, it is the server's own, unless that is the account of the person.
        with contextlib.chdir(secret):
            self.assertIn("NOTECANARY", self.call("journal")[1])
        with contextlib.chdir(self.base / "account"):
            self.assertTrue(self.call("journal")[0])
            self.assertTrue(self.call("ask", question="needle", include_journal=True)[0])
            error, text = self.call("reflect")
            self.assertEqual((error, "Workspace: none given" in text), (False, True))
            for name in ("NOTE", "HANDOFF", "RULE"):  # the person's own rules are there
                self.assertNotIn(f"{name}CANARY", text)

    def test_reflect_gives_the_packet_and_never_a_patch(self):
        self.write({"home/learning/inbox/a.md": "Water early.\n", "draft/rules/user.md": "x\n"})
        before = tree(self.base)
        error, text = self.call("reflect", workspace=self.garden, budget=2000, make_patch=True, lessons="a.md", output="x.patch",
                                from_dir=str(self.base / "draft"))
        self.assertEqual((error, "Water early." in text, len(text.encode()) <= 2000), (False, True, True), text)
        self.assertEqual(tree(self.base), before)
        schema = next(tool for tool in mcp_server.TOOLS if tool["name"] == "wayslate_reflect")["inputSchema"]
        self.assertEqual(set(schema["properties"]), {"workspace", "since", "budget"})
        self.assertFalse([tool["name"] for tool in mcp_server.TOOLS if "patch" in json.dumps(tool["inputSchema"])])
        self.assertTrue(self.call("reflect", workspace=self.garden, budget=50)[0])
        self.assertTrue(self.call("reflect", workspace=self.garden, since="soon")[0])

    def test_a_question_without_a_home_says_how_to_start(self):
        with mock.patch.dict(os.environ, WAYSLATE_HOME=str(self.base / "gone")), contextlib.chdir(self.garden):
            for arguments in ({"project": "garden"}, {"workspace": self.garden}, {}):
                reply = mcp_server.handle_rpc(tool_call("ask", question="hi", include_journal=True, **arguments))
                self.assertNotIn("error", reply, arguments)
                self.assertTrue(reply["result"]["isError"], arguments)
                self.assertIn("there is no Wayslate home on this machine yet", reply["result"]["content"][0]["text"], arguments)
        self.assertFalse((self.base / "gone").exists())

    def test_rules_list_and_shared_reads_without_a_home(self):
        self.write({"garden/RULES.md": "# Garden rules\n- Water at dawn.\n"})
        gone = self.base / "gone"
        with mock.patch.dict(os.environ, WAYSLATE_HOME=str(gone), WAYSLATE_MCP_ALLOWED_ROOTS=str(self.garden)), \
                contextlib.chdir(self.garden):
            reply = mcp_server.handle_rpc(tool_call("rules_list", project="garden"))
            self.assertNotIn("error", reply)
            self.assertTrue(reply["result"]["isError"])
            self.assertIn("there is no Wayslate home on this machine yet", reply["result"]["content"][0]["text"])

            ws_reply = mcp_server.handle_rpc(tool_call("rules_list", workspace=str(self.garden)))
            self.assertNotIn("error", ws_reply)
            self.assertFalse(ws_reply["result"]["isError"])
            data = json.loads(ws_reply["result"]["content"][0]["text"])
            self.assertEqual([r["scope"] for r in data["rules"]], ["core", "project"])
            self.assertIn("Water at dawn.", data["rules"][1]["text"])

            mcp_server.set_policy(shared_only=True)
            try:
                # Explicitly set WAYSLATE_HOME that is missing fails closed under --shared-only.
                with contextlib.redirect_stderr(io.StringIO()):
                    shared_proj = mcp_server.handle_rpc(tool_call("rules_list", project="garden"))
                    shared_missing_ws = mcp_server.handle_rpc(tool_call("rules_list", workspace=str(self.garden)))
                self.assertNotIn("error", shared_proj)
                self.assertTrue(shared_proj["result"]["isError"])
                self.assertNotIn(str(self.base), shared_proj["result"]["content"][0]["text"])

                self.assertNotIn("error", shared_missing_ws)
                self.assertTrue(shared_missing_ws["result"]["isError"])
                self.assertNotIn("Water at dawn.", shared_missing_ws["result"]["content"][0]["text"])
                self.assertNotIn(str(self.base), shared_missing_ws["result"]["content"][0]["text"])

                # Unset WAYSLATE_HOME with no default ~/.wayslate works cleanly under --shared-only.
                clean_env = {k: v for k, v in os.environ.items() if k != "WAYSLATE_HOME"}
                with mock.patch.dict(os.environ, clean_env, clear=True):
                    shared_ws = mcp_server.handle_rpc(tool_call("rules_list", workspace=str(self.garden)))
                    self.assertNotIn("error", shared_ws)
                    self.assertFalse(shared_ws["result"]["isError"])

                    shared_slice = mcp_server.handle_rpc(tool_call("slice", path=str(Path(self.garden) / "RULES.md"), outline=True))
                    self.assertNotIn("error", shared_slice)
                    self.assertFalse(shared_slice["result"]["isError"])
            finally:
                mcp_server.set_policy()
        self.assertFalse(gone.exists())

    def _assert_shared_refused(self, notes, diary, env_overrides):
        env = {k: v for k, v in os.environ.items() if k != "WAYSLATE_HOME"}
        env.update({"WAYSLATE_MCP_ALLOWED_ROOTS": str(notes), **env_overrides})
        mcp_server.set_policy(shared_only=True)
        try:
            with mock.patch.dict(os.environ, env, clear=True), contextlib.redirect_stderr(io.StringIO()):
                for call in (tool_call("rules_list", workspace=str(diary)),
                             tool_call("slice", path=str(diary / "RULES.md"), lines="1:2")):
                    reply = mcp_server.handle_rpc(call)
                    self.assertNotIn("error", reply, call)
                    self.assertTrue(reply["result"]["isError"], (env_overrides, call, reply))
                    text = reply["result"]["content"][0]["text"]
                    self.assertNotIn("SECRET_DIARY_RULE", text)
                    self.assertNotIn(str(self.base), text)
        finally:
            mcp_server.set_policy()

    def test_deeply_nested_knowledge_toml_fails_closed_without_rpc_error(self):
        notes = self.base / "notes-deep"
        diary = notes / "diary"
        diary.mkdir(parents=True)
        (diary / "RULES.md").write_text("# Private diary\n- SECRET_DIARY_RULE\n", encoding="utf-8")
        deep_home = self.base / "deep-cfg-home"
        (deep_home / "config").mkdir(parents=True)
        (deep_home / "config" / "knowledge.toml").write_text(f"a = {'[' * 5000}{']' * 5000}\n", encoding="utf-8")
        self._assert_shared_refused(notes, diary, {"WAYSLATE_HOME": str(deep_home)})
        with self.assertRaisesRegex(ValueError, "knowledge.toml"):
            common.read_toml(deep_home / "config" / "knowledge.toml")

    @unittest.skipIf(os.name != "posix", "symlink fail-closed check uses POSIX symlinks")
    def test_shared_only_fails_closed_when_home_or_config_symlink_is_dangling(self):
        notes = self.base / "notes"
        diary = notes / "diary"
        diary.mkdir(parents=True)
        (diary / "RULES.md").write_text("# Private diary\n- SECRET_DIARY_RULE\n", encoding="utf-8")

        # 1. Default ~/.wayslate is a dangling symlink (WAYSLATE_HOME unset).
        account = self.base / "acct-dangling"
        account.mkdir()
        (account / ".wayslate").symlink_to(self.base / "unmounted-target")
        self._assert_shared_refused(notes, diary, {"HOME": str(account)})

        # 2. WAYSLATE_HOME sits below a dangling ancestor symlink.
        dangling_parent = self.base / "link-parent"
        dangling_parent.symlink_to(self.base / "unmounted-parent")
        self._assert_shared_refused(notes, diary, {"WAYSLATE_HOME": str(dangling_parent / "wl")})

        # 3. config/knowledge.toml inside an existing home is a dangling symlink.
        broken_cfg_home = self.base / "broken-cfg-home"
        (broken_cfg_home / "config").mkdir(parents=True)
        (broken_cfg_home / "config" / "knowledge.toml").symlink_to(self.base / "missing-knowledge.toml")
        self._assert_shared_refused(notes, diary, {"WAYSLATE_HOME": str(broken_cfg_home)})

    def test_a_number_has_to_be_a_positive_one(self):
        for tool, name in (("journal", "limit"), ("reflect", "budget"), ("ask", "budget")):
            arguments = {"workspace": self.garden, **({"question": "needle"} if tool == "ask" else {})}
            for value in (0, False, True, -1, "0", "many", [], {}):
                self.assertEqual(self.call(tool, **arguments, **{name: value}), (True, f"{name} must be a positive integer"), (tool, value))
            for value in (None, 4000, "4000"):
                self.assertFalse(self.call(tool, **arguments, **{name: value})[0], (tool, value))

    @unittest.skipIf(os.name != "posix" or os.geteuid() == 0, "needs a file that this account cannot read")
    def test_a_session_that_nobody_can_read_hides_no_other(self):
        self.call("journal", action="add", workspace=self.garden, text="water the roses")
        self.write({"home/.wayslate-state/journal/locked.jsonl": "NOTECANARY\n", "home/learning/inbox/locked.md": "LESSONCANARY\n"})
        for name in (".wayslate-state/journal/locked.jsonl", "learning/inbox/locked.md"):
            (self.home / name).chmod(0)
        error, text = self.call("journal", workspace=self.garden)
        self.assertEqual((error, "water the roses" in text, "1 session of the journal cannot be read" in text), (False, True, True), text)
        self.assertNotIn(str(self.base), text)
        error, text = self.call("reflect", workspace=self.garden)
        self.assertEqual((error, "water the roses" in text, "cannot be read: 2 texts." in text), (False, True, True), text)
        self.assertFalse(self.call("ask", question="needle", include_journal=True, workspace=self.garden)[0])

    def test_a_journal_that_is_off_says_so(self):
        (self.state / "journal").rmdir()
        self.assertEqual(self.call("journal", workspace=self.garden), (False, journal.OFF))
        self.assertEqual(self.call("journal", workspace=self.garden, action="add", text="x"), (True, journal.OFF))
        self.assertFalse((self.state / "journal").exists())  # only a person turns it on


class Hosts(Fixture):
    PING = {"jsonrpc": "2.0", "id": 1, "method": "ping"}

    def test_a_wildcard_needs_a_domain_and_a_name_below_it(self):
        rules = mcp_http.HostRules("127.0.0.1", ["*.TS.net", "*.home.arpa", "notes.example:9000"])
        for raw in ("notes-pc.tail1.ts.net", "a.ts.net", "A.TS.NET:8443", "nas.home.arpa", "notes.example", "localhost:1", "[::1]:80"):
            self.assertTrue(rules.accepts(mcp_http.normalize_host_header(raw)), raw)
        for raw in ("ts.net", ".ts.net", "evil-ts.net", "evilts.net", "a..ts.net", "-a.ts.net", "a.ts.net.", "a.ts.net.evil.example",
                    "home.arpa", "x.notes.example", "", "bad host", "*.ts.net", "a_b.ts.net", "a" * 64 + ".ts.net"):
            self.assertFalse(rules.accepts(mcp_http.normalize_host_header(raw)), raw)
        for pattern in ("*", "*.", "*.com", "*.local", "*.*.net", "a.*.net", "*ts.net", "*.ts.net.", "*..net", "*.10.0.0.1", "*.0.1",
                        "*.[::1]", "*.ts.net:443", "*.-a.net", "*.ts net", "*.\u212aiosk.net", "*.a_b.net", "**.ts.net"):
            with self.assertRaisesRegex(ValueError, "allow-host", msg=pattern):
                mcp_http.HostRules("127.0.0.1", [pattern])
        with self.assertRaisesRegex(ValueError, "allow-host"):
            mcp_server.serve_http("127.0.0.1:0", None, False, allow_hosts=["*.com"])

    def test_only_the_operator_reads_why_a_host_was_refused(self):
        with self.server(allow_hosts=["*.ts.net"]) as (post, port, operator):
            late = io.StringIO()  # the standard error of the process while the request runs, which is not the saved one
            with mock.patch.object(sys, "stderr", late):
                self.assertEqual(post(self.PING, "notes.tail1.ts.net")[0], 200)
                before = operator.getvalue()
                self.assertEqual(post(self.PING, "Nas.example:8765"), (403, {"error": "forbidden host"}))
                self.assertEqual(operator.getvalue()[len(before):], 'mcp: rejected Host=nas.example; pass --allow-host nas.example '
                                                                    'or --allow-host "*.ts.net"\n')
                self.assertEqual(post(None, "ts.net", "GET", "/health"), (403, {"error": "forbidden host"}))
                before = operator.getvalue()
                self.assertEqual(post(self.PING, "a\x1b[2Jb")[0], 403)
                self.assertEqual(operator.getvalue()[len(before):], "mcp: rejected Host='a\\x1b[2Jb': missing, repeated or malformed\n")
            self.assertEqual(late.getvalue(), "")

    def test_a_real_server_reports_on_its_own_standard_error(self):
        with subprocess.Popen([sys.executable, "-B", str(ROOT / "tools/bin/wayslate"), "mcp", "--http", "127.0.0.1:0", "--allow-host",
                               "*.home.arpa"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8") as server:
            try:
                port = int(re.search(r":(\d+)/mcp", server.stderr.readline())[1])
                for host, status in (("nas.home.arpa", 200), ("nas.example", 403)):
                    with contextlib.closing(http.client.HTTPConnection("127.0.0.1", port, timeout=20)) as connection:
                        connection.request("GET", "/health", headers={"Host": host})
                        reply = connection.getresponse()
                        body = reply.read().decode("utf-8")
                        self.assertEqual((reply.status, "allow-host" in body), (status, False))
                self.assertIn("--allow-host nas.example", server.stderr.readline())
            finally:
                server.terminate()
                server.wait(10)


class RemoteInstall(Fixture):
    # The form that the documentation of each client gives, with a token and without one. None: it cannot take it.
    HTTP = {"type": "http", "url": URL}
    ENTRIES = {
        "claude-desktop": (None, None),
        "claude-code": (HTTP, {**HTTP, "headers": {"Authorization": "Bearer ${NOTES_TOKEN}"}}),
        "codex": ({"url": URL}, {"url": URL, "bearer_token_env_var": "NOTES_TOKEN"}),
        "gemini-cli": ({"httpUrl": URL}, {"httpUrl": URL, "headers": {"Authorization": "Bearer $NOTES_TOKEN"}}),
        "antigravity": ({"serverUrl": URL}, None),
        "cursor": (HTTP, {**HTTP, "headers": {"Authorization": "Bearer ${env:NOTES_TOKEN}"}}),
        "windsurf": ({"serverUrl": URL}, {"serverUrl": URL, "headers": {"Authorization": "Bearer ${env:NOTES_TOKEN}"}}),
        "vscode": (HTTP, {**HTTP, "headers": {"Authorization": "Bearer ${env:NOTES_TOKEN}"}}),
        "copilot": (HTTP, {**HTTP, "headers": {"Authorization": "Bearer ${env:NOTES_TOKEN}"}}),
        "opencode": ({"type": "remote", "url": URL},
                     {"type": "remote", "url": URL, "headers": {"Authorization": "Bearer {env:NOTES_TOKEN}"}}),
        "zed": ({"url": URL}, None),
    }

    def install(self, client, file, **options):
        """Install into a file, and return the entry and what was printed."""
        shown = io.StringIO()
        with contextlib.redirect_stdout(shown), contextlib.redirect_stderr(shown):
            mcp_server.install_mcp_client(client, config_path=file, **options)
        text = file.read_text(encoding="utf-8") if file.exists() else ""
        data = (tomllib.loads(text) if client == "codex" else json.loads(text)) if text else {}
        return data.get(hook_clients.mcp_target(client)["key"], {}).get("wayslate"), shown.getvalue()

    def test_every_client_gets_its_own_form_and_no_other_keys_on_the_way_back(self):
        self.assertEqual(set(self.ENTRIES), set(mcp_server.MCP_CLIENTS))
        for client, (plain, with_token) in self.ENTRIES.items():
            for number, (token, expected) in enumerate(((None, plain), ("NOTES_TOKEN", with_token))):
                file = self.base / f"{client}-{number}.cfg"
                with self.subTest(client, token=token):
                    local = self.install(client, file, command="wayslate")[0]
                    before = file.read_bytes()
                    if expected is None:
                        with self.assertRaisesRegex(ValueError, f"^{client}: this client"):
                            self.install(client, file, url=URL, token_env=token)
                        self.assertEqual(file.read_bytes(), before)
                        continue
                    self.assertEqual(self.install(client, file, url=URL, token_env=token)[0], expected)
                    self.assertEqual(self.install(client, file, command="wayslate")[0], local)

    def test_a_change_of_transport_drops_the_old_connection_and_keeps_the_settings(self):
        file = self.base / "claude.json"
        old = {"type": "stdio", "command": "old", "args": ["mcp"], "env": {"KEY": "x"}, "cwd": "/tmp", "timeout": 9}
        file.write_text(json.dumps({"mcpServers": {"wayslate": old, "other": {"command": "x"}}, "keep": 1}), encoding="utf-8")
        self.assertEqual(self.install("claude-code", file, url=URL, token_env="NOTES_TOKEN")[0],
                         {"timeout": 9, **self.ENTRIES["claude-code"][1]})
        # Another address never gets the header that was meant for the first one.
        self.assertEqual(self.install("claude-code", file, url="https://other.example/mcp")[0],
                         {"timeout": 9, "type": "http", "url": "https://other.example/mcp"})
        self.assertEqual(self.install("claude-code", file, command="w")[0], {"timeout": 9, "command": "w", "args": ["mcp"]})
        data = json.loads(file.read_text(encoding="utf-8"))
        self.assertEqual((data["keep"], data["mcpServers"]["other"]), (1, {"command": "x"}))

    def test_toml_drops_values_dotted_keys_and_tables_of_the_other_transport(self):
        raw = ('# mine\n[mcp_servers.other]\ncommand = "x"\n\n[mcp_servers.wayslate] # here\ncommand = "a"\nargs = [\n  "x", # note\n]\n'
               'startup_timeout_sec = 9 # slow\n"cwd" = "/tmp"\nenv_vars = ["A"]\n\n[mcp_servers.wayslate.env]\nKEY = "x"\n\n'
               '[mcp_servers.wayslate.tools.ask]\napproval_mode = "approve"\n\n[last]\nz = 1\n')
        entry = self.ENTRIES["codex"][1]
        remote = client_config.edit_toml(raw, "", False, entry=entry)
        servers = tomllib.loads(remote)["mcp_servers"]
        self.assertEqual(servers["wayslate"], {**entry, "startup_timeout_sec": 9, "tools": {"ask": {"approval_mode": "approve"}}})
        self.assertEqual((servers["other"], tomllib.loads(remote)["last"]), ({"command": "x"}, {"z": 1}))
        for kept in ("# mine", "# here", "# slow"):
            self.assertIn(kept, remote)
        self.assertEqual(client_config.edit_toml(remote, "", False, entry=entry), remote)
        dotted = remote.replace("bearer_token_env_var = \"NOTES_TOKEN\"\n", 'http_headers.Authorization = "Bearer x"\n'
                                'env_http_headers = { "X-Key" = "K" }\n')
        local = tomllib.loads(client_config.edit_toml(dotted, "b", False, ["mcp"]))["mcp_servers"]["wayslate"]
        self.assertEqual(local, {"command": "b", "args": ["mcp"], "startup_timeout_sec": 9, "tools": {"ask": {"approval_mode": "approve"}}})
        self.assertNotIn("wayslate", client_config.edit_toml(remote, "", True))

    def test_an_address_with_a_credential_or_a_token_instead_of_a_name_is_refused(self):
        file = self.base / "x.json"
        token = "ghp_" + "a1B2" * 9
        for url in ("notes-pc", "ftp://a.example/mcp", "https://", "https:///mcp", "https://sam:" + "CANARY@a.example/mcp",
                    "https://CANARY@a.example/mcp", "https://a.example/mcp?token=CANARY", "https://a.example/mcp#CANARY",
                    "https://a.example/mcp?", "https://a.example:99999/mcp", "https://a.exa\nmple/mcp", "https://a b/mcp",
                    "https://${HOST}/mcp", ""):
            with self.subTest(url), self.assertRaises(ValueError) as caught:
                self.install("cursor", file, url=url)
            self.assertNotIn("CANARY", str(caught.exception))
        for name in ("", "1ABC", "A-B", "A B", "$A", "\u00c1RBOL", token, "aB3" * 14):
            with self.subTest(name), self.assertRaisesRegex(ValueError, "never the token itself") as caught:
                self.install("cursor", file, url=URL, token_env=name)
            self.assertNotIn(token, str(caught.exception))
        self.assertFalse(file.exists())
        for url in (URL, "http://127.0.0.1:8765/mcp", "http://[::1]:8765", "HTTPS://Nas.home.arpa/mcp"):
            self.assertEqual(mcp_install.check_remote(f" {url} "), url)

    def test_an_address_with_a_secret_in_its_path_is_refused(self):
        """The path would stand in the client's file, and on the screen."""
        self.clients(".cursor")
        token = "gh" + "p_" + "A1b2" * 9
        for place in (f"/{token}/mcp", f"/mcp/{token}", "/" + token.replace("_", "%5F") + "/mcp", "/s" + "k-" + "a1B2" * 6 + "/mcp",
                      "/mcp;tok" + "en=" + "a1B2c3"):
            url = f"https://h.example{place}"
            with self.subTest(place[:6]):
                for words in (["mcp", "--install", "cursor", "--url", url], ["connect", "--client", "cursor", "--url", url, "--dry-run"]):
                    code, out, err = self.main(words)
                    self.assertEqual((code, "--url must not hold a token" in err), (2, True), err)
                    self.assertNotIn("1b2", (out + err).lower())
        self.assertEqual(tree(self.base / "account"), {})
        for url in ("https://token:8443/mcp", "https://my-secret:8443/a/mcp", "http://192.168.100.200:8765/v1/mcp"):  # names of hosts
            self.assertEqual(mcp_install.check_remote(url), url)

    def test_the_preview_shows_the_address_and_the_variable_and_no_secret(self):
        for client, (_, entry) in self.ENTRIES.items():
            if entry:
                file = self.base / f"{client}.cfg"
                shown = self.install(client, file, url=URL, token_env="NOTES_TOKEN", dry_run=True)[1]
                self.assertFalse(file.exists())
                self.assertIn(URL, shown, client)
                reference = entry.get("bearer_token_env_var") or entry["headers"]["Authorization"]
                self.assertIn(json.dumps(reference), shown, client)
        secrets = {"url": "https://sam:" + "CANARY@a.example/mcp?key=CANARY",
                   "headers": {"Authorization": "Bearer CANARY", "X": "${env:OK_NAME}"},
                   "env": {"KEY": "CANARY", "REF": "$OTHER_NAME"}, "bearer_token_env_var": "ghp_" + "CANARY" * 6, "extra": "CANARY",
                   "http_headers": "CANARY", "httpUrl": 5}
        view = client_config.entry_view(json.dumps({"s": {"wayslate": secrets}}), "s", fmt="json")
        self.assertNotIn("CANARY", view)
        for shown in ("https://a.example/mcp (the rest is not shown)", "${env:OK_NAME}", "$OTHER_NAME", '"bearer_token_env_var"'):
            self.assertIn(shown, view)

    def test_flags_that_belong_to_the_other_server_are_refused(self):
        remote = ["mcp", "--install", "cursor", "--url", URL]
        for flags in (["--command", "x"], ["--command", "x", "--command-arg", "y"], ["--read-only"], ["--shared-only"],
                      ["--no-auto-update"], ["--profile", "lite"], ["--profile", "full"], ["--http", "127.0.0.1:1"], ["--allow-host", "x"],
                      ["--allow-origin", "x"], ["--allow-unauthenticated"], ["--token-env", "not a name"]):
            self.refused([*remote, *flags])
        for words in (["mcp", "--url", URL], ["mcp", "--uninstall", "cursor", "--url", URL], ["mcp", "--http", "127.0.0.1:1", "--url", URL],
                      ["mcp", "--install", "cursor", "--token-env", "X"], ["mcp", "--uninstall", "cursor", "--profile", "lite"],
                      ["mcp", "--install", "all", "--config-path", "x"], ["mcp", "--uninstall", "all"],
                      ["mcp", "--install", "cursor", "--url", "https://sam:pw@a.example/mcp"]):
            self.refused(words)
        self.assertEqual(tree(self.base / "account"), {})

    def refused(self, words):
        """The parser says no, with the usage and exit code 2. In this process, because each start of Python takes a while."""
        code, _, shown = self.main(words)
        self.assertEqual((code, "usage:" in shown), (2, True), (words, shown))

    def main(self, words):
        from wayslate import __main__ as entry
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(sys, "argv", ["wayslate", *words]), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = entry.main()
            except SystemExit as stop:
                code = stop.code
        return code, out.getvalue(), err.getvalue()

    def clients(self, *folders):
        for folder in folders:
            (self.base / "account" / folder).mkdir(parents=True, exist_ok=True)
        self.enterContext(mock.patch.object(sys, "platform", "linux"))
        # The isolated environment turns three clients off, so that no other test reaches them.
        (self.home / "config/providers.toml").write_text("[providers.gemini]\nenabled = false\n", encoding="utf-8")

    def test_all_installs_what_is_there_and_names_what_it_skips(self):
        self.assertIn("no MCP client was found", self.main(["mcp", "--install", "all"])[2])
        self.clients(".claude", "codex", ".cursor", ".copilot", ".gemini/tmp", ".config/zed")
        account, before = self.base / "account", tree(self.base)
        code, out, _ = self.main(["mcp", "--install", "all", "--dry-run"])
        self.assertEqual((code, out.count("[dry-run]"), tree(self.base)), (0, 4, before), out)
        code, out, err = self.main(["mcp", "--install", "all", "--read-only"])
        self.assertEqual((code, "4 of 5 clients have the entry" in out), (0, True), out + err)
        self.assertIn("skipped gemini-cli: turned off in config/providers.toml", out)
        for file in (".claude.json", ".cursor/mcp.json", "codex/config.toml", ".config/zed/settings.json"):
            self.assertIn("--read-only", (account / file).read_text(encoding="utf-8"))
        self.assertFalse((self.base / "elsewhere/.vscode").exists())  # ~/.copilot belongs to a program of its own

    @unittest.skipIf(os.name == "nt", "Claude Desktop keeps its folder somewhere else there")
    def test_all_with_an_address_skips_the_clients_that_cannot_take_it(self):
        self.clients(".claude", ".cursor", ".config/Claude", ".config/zed")
        account = self.base / "account"
        self.write({"account/.cursor/mcp.json": "{ broken"})
        code, out, err = self.main(["mcp", "--install", "all", "--url", "http://10.147.17.5:8765/mcp", "--token-env", "NOTES_TOKEN"])
        self.assertEqual(code, 1)  # one file could not be changed, and the others still were
        self.assertIn("cursor was not changed", err)
        self.assertIn("http:// is not encrypted", err)
        self.assertIn("skipped claude-desktop: this client only starts local servers", out)
        self.assertIn("skipped zed: this client does not read environment variables", out)
        self.assertEqual((account / ".cursor/mcp.json").read_text(encoding="utf-8"), "{ broken")
        self.assertEqual(json.loads((account / ".claude.json").read_text(encoding="utf-8"))["mcpServers"]["wayslate"]["headers"],
                         {"Authorization": "Bearer ${NOTES_TOKEN}"})
        self.assertFalse((account / ".config/zed/settings.json").exists())
        code, _, err = self.main(["mcp", "--install", "claude-desktop", "--url", URL])
        self.assertEqual((code, "claude-desktop: this client only starts local servers" in err), (1, True), err)
        self.assertFalse((account / ".config/Claude/claude_desktop_config.json").exists())
        for url, warned in ((URL, False), ("http://localhost:1/mcp", False), ("http://127.0.0.2/mcp", False), ("http://nas.lan/mcp", True)):
            self.assertEqual(mcp_install.is_plain_text(url), warned, url)


if __name__ == "__main__":
    unittest.main()
