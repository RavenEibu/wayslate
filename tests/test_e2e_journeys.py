"""Eleven complete user journeys, each run through the real command line in a temporary profile."""
import contextlib
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from tests import test_storage_approvals as dav  # a module import, so its own tests do not run twice
from tests._env import isolated_env

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "tools/bin/wayslate"
BEGIN = "<!-- wayslate:rules:begin -->"
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "examples/storage-connector")]

import build_zipapp
import storage_connector_drivers as sc
from wayslate import index, sync
from wayslate._version import __version__


def tree(root, skip=()):
    """Every file and link below root, by content."""
    found = {}
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root).as_posix()
        if any(relative == name or relative.startswith(name + "/") for name in skip):
            continue
        if path.is_symlink():
            found[relative] = os.readlink(path)
        elif path.is_file():
            found[relative] = path.read_bytes()
    return found


class Journey(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.env = isolated_env(self.base)
        self.home = Path(self.env["WAYSLATE_HOME"])
        self.account = Path(self.env["HOME"])
        self.codex = Path(self.env["CODEX_HOME"])

    def run_python(self, *args, code=0, data="", cwd=None):
        result = subprocess.run([sys.executable, *map(str, args)], input=data, cwd=cwd or self.base, env=self.env,
                                capture_output=True, text=True, encoding="utf-8", timeout=300)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result

    def cli(self, *args, **options):
        """Each call is a new process, so nothing survives except what is on disk."""
        return self.run_python(CLI, *args, **options)

    def start(self, folder, *args, **options):
        folder.mkdir(parents=True, exist_ok=True)
        return self.cli("start", folder, "--yes", *args, **options)

    def ask(self, question, *args, **options):
        reply = self.cli("ask", question, "--json", "--budget", "20000", *args, **options)
        return json.loads(reply.stdout)["chunks"]

    def paths(self, chunks, repo):
        return {chunk["path"] for chunk in chunks if chunk["repo"] == repo}

    def put(self, path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
        return path

    def append(self, path, text):
        with path.open("a", encoding="utf-8", newline="\n") as stream:
            stream.write(text)

    def providers(self, text):
        self.put(self.home / "config/providers.toml", text)

    def git(self, *args, root=None):
        return subprocess.run(["git", "-C", str(root or self.home), *args], env=self.env, check=True,
                              capture_output=True, text=True, encoding="utf-8").stdout

    def proposal(self, name, edit):
        """Turn an edit of the home into a patch under learning/proposals and undo the edit."""
        edit()
        diff = subprocess.run(["git", "-C", str(self.home), "diff"], env=self.env, check=True,
                              capture_output=True).stdout
        self.git("checkout", "-q", "--", ".")
        self.assertTrue(diff)
        return self.put(self.home / "learning/proposals" / name, diff)

    def rpc(self, *requests, flags=(), launcher=(CLI,)):
        """Send several requests to one MCP server process and return the replies in order."""
        lines = "".join(json.dumps({"jsonrpc": "2.0", "id": number, "method": method, "params": params}) + "\n"
                        for number, (method, params) in enumerate(requests))
        reply = self.run_python(*launcher, "mcp", *flags, data=lines)
        replies = [json.loads(line) for line in reply.stdout.splitlines()]
        self.assertEqual([item["id"] for item in replies], list(range(len(requests))))
        return replies

    def outcome(self, reply):
        """Return (failed, text) for a tools/call reply."""
        if "error" in reply:
            return True, reply["error"]["message"]
        return reply["result"].get("isError", False), reply["result"]["content"][0]["text"]


def tool(name, **arguments):
    return "tools/call", {"name": "wayslate_" + name, "arguments": arguments}


class SoloJourneys(Journey):
    def test_01_start_add_a_rule_and_apply_a_proposal(self):
        (self.account / ".claude").mkdir()
        self.providers("[providers.claude]\nenabled = true\n")
        project = self.base / "garden"
        started = self.start(project, "--name", "Garden", "--owner", "Sam")
        self.assertIn("WAYSLATE_CHECK=PASS", started.stdout)
        self.assertTrue((self.account / ".claude/skills/learn/SKILL.md").is_file())

        self.cli("rules", "add", "Always cite the source document for every figure.", "--global", "--yes")
        self.assertIn("- Always cite the source document for every figure.", self.cli("rules", "list").stdout)
        first = self.ask("How should I cite a source document?")[0]
        self.assertEqual((first["path"], first["evidence_class"]), ("rules/user.md", "standing rule"))
        self.assertIn("Always cite the source document", first["text"])

        proposal = self.proposal("bed-notes.patch", lambda: self.append(
            self.home / "library.md", "\nKeep the turmeric log beside the harvest sheet.\n"))
        self.cli("apply", proposal.name, "--yes")
        self.assertIn("library.md", self.paths(self.ask("turmeric log"), "home"))
        self.assertFalse(proposal.exists())
        self.assertTrue((self.home / "learning/applied/bed-notes.patch").is_file())
        self.assertEqual(self.git("status", "--porcelain", "--untracked-files=no"), "")
        findings = json.loads(self.cli("doctor", project, "--home", "--json").stdout)["findings"]
        self.assertEqual([item for item in findings if item["severity"] in ("ERROR", "WARN")], [])

    def test_02_lesson_becomes_a_live_rule(self):
        self.start(self.base / "garden", "--name", "Garden", "--no-sync")
        read, write = os.pipe()
        self.addCleanup(os.close, write)  # stays open: a client may never close the input it hands over
        with os.fdopen(read, "rb") as stdin:
            learned = subprocess.run([sys.executable, str(CLI), "learn", "rainwater", "-m", "Log rainwater in litres."],
                                     stdin=stdin, env=self.env, cwd=self.base, capture_output=True, text=True,
                                     encoding="utf-8", timeout=60)
        self.assertEqual(learned.returncode, 0, learned.stderr)
        lesson = Path(learned.stdout.strip())
        original = lesson.read_bytes()

        pending, = json.loads(self.cli("review", "list", "--inbox").stdout)["pending"]
        digest = hashlib.sha256(b"Log rainwater in litres.\n").hexdigest()
        self.assertEqual((pending["lesson"], pending["sha256"], pending["verified"]), (lesson.name, digest, True))
        fields = json.loads((ROOT / "contracts/learning-candidate.schema.json").read_text(encoding="utf-8"))["properties"]
        shown = self.cli("review", "nominate", "--help").stdout
        for name in ("origin", "ownership_level", "severity"):  # the help names exactly what is accepted
            option = shown.rpartition(f"--{name.replace('_', '-')} ")[2]
            values = option[option.index("(") + 1:option.index(")")].replace(",", " ").split()
            self.assertEqual(set(values), set(fields[name]["enum"]))
        self.cli("review", "nominate", lesson.name, "--origin", "HUMAN_NOMINATED",
                 "--ownership-level", "PROJECT", "--severity", "LOW")
        inbox = json.loads(self.cli("review", "list", "--inbox").stdout)
        self.assertEqual((len(inbox["candidates"]), inbox["pending"]), (1, []))

        rules = self.home / "rules/user.md"
        proposal = self.proposal("rainwater.patch", lambda: self.append(rules, "\n- Log rainwater in litres.\n"))
        self.cli("review", "decide", digest, "KEEP_LOCAL", "--patch", proposal, "--reason", "Checked twice", "--yes")
        apply = ("apply", proposal.name, "--candidate", digest, "--yes", "--no-sync")

        # A lesson edited after the decision stops the patch, and nothing moves.
        lesson.write_bytes(original.replace(b"litres", b"gallons"))
        self.git("commit", "-qam", "edit the lesson")
        self.assertIn("changed after it was reviewed", self.cli(*apply, code=1).stderr)
        self.assertTrue(lesson.is_file() and proposal.is_file())
        self.assertNotIn("rainwater", rules.read_text(encoding="utf-8"))
        self.git("reset", "-q", "--hard", "HEAD~1")

        self.assertEqual(self.ask("rainwater litres"), [])
        self.cli(*apply)
        self.assertEqual(set(self.git("show", "--pretty=", "--name-only", "--no-renames", "HEAD").split()), {
            "rules/user.md", "learning/applied/rainwater.patch",
            f"learning/inbox/{lesson.name}", f"learning/applied/{lesson.name}"})
        self.assertEqual((self.home / "learning/applied" / lesson.name).read_bytes(), original)
        self.assertFalse(lesson.exists())
        first = self.ask("How do I log rainwater?")[0]
        self.assertEqual((first["path"], first["evidence_class"]), ("rules/user.md", "standing rule"))

    def test_03_punctuation_in_rules_never_hides_them(self):
        code = self.base / "app"
        self.put(code / "pyproject.toml", '[project]\nname = "app"\n')
        self.start(code, "--name", "App", "--no-sync")
        context = self.base / "app-context"
        self.assertTrue((context / "CONTEXT.toml").is_file())
        self.assertEqual({p.name for p in code.iterdir()}, {"pyproject.toml"})
        phrases = {
            "harvester": "The harvester backup runs at 17:00.",
            "bakery": "The bakery image is python:3.12 only.",
            "lantern": "Regla:siempre lantern checks come first.",
            "orchard": "The orchard exports live in C:/Users on the shared machine.",
            "beekeeper": "Send beekeeper reports to mailto:sam@example.invalid only.",
            "compass": "The compass dependency is pinned in ../app/pyproject.toml.",
        }
        # One file per phrase, so one hidden phrase cannot lean on a visible neighbour.
        for word, text in phrases.items():
            self.put(context / f"docs/{word}.md", f"# {word.title()}\n\n{text}\n")
        self.cli("index", "update")
        for word, text in phrases.items():
            with self.subTest(note=word):
                found = [c for c in self.ask(word, cwd=code) if c["path"] == f"docs/{word}.md"]
                self.assertTrue(found and text in found[0]["text"], found)
        for word, text in phrases.items():
            where = ("--workspace", context) if "../app" in text else ("--global",)
            self.cli("rules", "add", text, *where, "--yes")
        self.cli("index", "update")
        for word, text in phrases.items():
            with self.subTest(rule=word):
                name = "RULES.md" if "../app" in text else "rules/user.md"
                found = [c for c in self.ask(word, cwd=code) if c["path"] == name]
                self.assertTrue(any(text in c["text"] for c in found), found)

    def adopt_drive_example(self, mode, *flags):
        folder = self.base / "budget"
        shutil.copytree(ROOT / "examples/personal-gdrive", folder)
        self.append(folder / "CONTEXT.md", "\nThe saffron envelope is the current state.\n")
        self.put(folder / "decisions/001-envelope.md", "# Envelope\n\nStatus: ACTIVE\n\nThe saffron envelope was accepted.\n")
        self.append(folder / "PROPOSALS.md", "\nThe saffron envelope might double.\n")
        self.put(folder / "Proposals/QUEUE.md", "# Queue\n\nThe saffron envelope waits here.\n")
        self.put(folder / "Proposals/envelope.patch", "+The saffron envelope draft.\n")
        self.put(folder / "envelope.patch", "+The saffron envelope draft.\n")
        self.start(folder, "--name", "Budget", "--mode", mode, "--no-sync")
        self.assertIn("WAYSLATE_CHECK=PASS", self.cli("check", folder).stdout)
        self.assertEqual([p.name for p in folder.iterdir() if p.name.casefold() == "context.md"], ["CONTEXT.md"])

        expected = {"CONTEXT.md", "decisions/001-envelope.md"}
        self.assertEqual(self.paths(self.ask("saffron envelope", *flags), "budget"), expected)
        # Drafts stay out even when the owner widens the root to every file.
        config = self.home / "config/knowledge.toml"
        text = config.read_text(encoding="utf-8")
        wide = text.replace('include = ["*.md", "templates/*.md", "decisions/*.md", "docs/*.md"]', 'include = ["*"]')
        self.assertNotEqual(wide, text)
        self.put(config, wide)
        self.cli("index", "build")
        self.assertEqual(self.paths(self.ask("saffron envelope", *flags), "budget"), expected)

    def test_04_drive_example_adopted_solo(self):
        self.adopt_drive_example("solo")
        self.assertEqual(self.ask("saffron envelope", "--shared"), [])

    def test_04_drive_example_adopted_by_a_team(self):
        self.adopt_drive_example("team", "--shared")

    def test_05_language_and_private_answers_follow_the_owner(self):
        project = self.base / "huerta"
        self.start(project, "--name", "Huerta", "--owner", "Ana López", "--language", "es", "--no-sync")
        self.assertEqual(self.cli("lang", "--human", "Ana López").stdout.strip(), "es")
        self.append(project / "context.md", "\nThe paprika seedlings move outside in May.\n")
        self.cli("index", "update")
        chunk, = [c for c in self.ask("paprika seedlings") if c["repo"] == "huerta"]
        self.assertEqual((chunk["path"], chunk["visibility"]), ("context.md", "private"))
        self.assertEqual(self.ask("paprika seedlings", "--shared"), [])


class ProviderJourneys(Journey):
    def setUp(self):
        super().setUp()
        self.providers("")
        self.cli("init-home", "--no-seed")
        self.cli("rules", "add", "Prefer short answers", "--global", "--yes")

    def test_06_linked_rules_files_are_left_alone(self):
        source = self.put(self.base / "dotfiles/CLAUDE.md", "# Dotfiles\n")
        target = self.account / ".claude/CLAUDE.md"
        target.parent.mkdir()
        try:
            target.symlink_to(source)
        except (OSError, NotImplementedError) as error:
            self.skipTest(f"symlinks unavailable: {error}")
        self.codex.mkdir()
        self.assertIn("symbolic link", self.cli("sync", "--rules").stderr)
        self.assertTrue(target.is_symlink())
        self.assertEqual(source.read_bytes(), b"# Dotfiles\n")
        # The link does not stop the other client from getting its copy.
        self.assertIn(BEGIN, (self.codex / "AGENTS.md").read_text(encoding="utf-8"))

    def test_06_shared_gemini_file_counts_its_owners(self):
        self.put(self.account / ".gemini/settings.json", "{}")
        (self.account / ".gemini/config").mkdir()
        shared = self.put(self.account / ".gemini/GEMINI.md", "# Mine\n")
        self.providers("[providers.gemini]\nenabled = false\n")
        before = tree(self.account)
        self.assertIn("No installed AI clients", self.cli("sync", "--rules").stdout)
        self.assertEqual(tree(self.account), before)

        self.providers("")
        self.cli("sync", "--rules")
        block = shared.read_bytes()
        self.assertEqual(block.decode("utf-8").count(BEGIN), 1)
        self.cli("sync", "--only", "gemini-cli", "--rules", "--unsync")
        self.assertEqual(shared.read_bytes(), block)
        self.cli("sync", "--only", "antigravity", "--rules", "--unsync")
        self.assertEqual(shared.read_bytes(), b"# Mine\n")


class UpgradeJourney(Journey):
    """The fixture was written by the released 0.18.0 kit, so no Git tag or network is needed."""

    def setUp(self):
        super().setUp()
        self.old = json.loads((ROOT / "tests/fixtures/workspace_0_18_0.json").read_text(encoding="utf-8"))
        self.project = self.base / "garden notes"
        for name, folder in (("home", self.home), ("project", self.project)):
            for relative, lines in self.old[name].items():
                self.put(folder / relative, "".join(lines).replace("{PROJECT}", json.dumps(str(self.project))))
        self.put(self.account / ".gemini/antigravity/installed", "")
        self.legacy = self.account / ".gemini/antigravity-cli/skills"
        self.legacy.mkdir(parents=True)
        for name in self.old["legacy_links"]:
            sync._install_skill(self.home / "skills" / name, self.legacy / name)
        self.put(self.legacy / "own-skill/SKILL.md", "Not from Wayslate.\n")
        self.git("init", "-q")
        self.git("add", "-A")
        self.git("commit", "-qm", "0.18.0 home")
        self.restore_index()

    def restore_index(self):
        """Rebuild the 0.18.0 database from its rows. Only the paths and login are specific to this machine."""
        saved = self.old["index"]
        with patch.dict(os.environ, self.env, clear=True):
            login = next(source.owner for source in index.sources() if source.name == "home")
        for root in saved["signature"]["roots"]:
            root["path"] = {"{HOME}": str(self.home), "{PROJECT}": str(self.project)}[root["path"]]
            root["owner"] = root["owner"].replace("{LOGIN}", login)
        self.database = self.home / ".wayslate-state/index.sqlite"
        self.database.parent.mkdir()
        with contextlib.closing(sqlite3.connect(self.database)) as db, db:
            for statement in saved["schema"]:
                db.execute(statement)
            db.execute("INSERT INTO settings VALUES (?,?)",
                       (json.dumps(saved["signature"], sort_keys=True), saved["backend"]))
            marks = ",".join("?" * len(saved["columns"]))
            db.executemany(f"INSERT INTO chunks VALUES ({marks})", saved["rows"])
            db.execute("INSERT INTO lexical(rowid,text) SELECT id,text FROM chunks")

    def indexed(self):
        with contextlib.closing(sqlite3.connect(self.database)) as db:
            policy = json.loads(db.execute("SELECT signature FROM settings").fetchone()[0])["index_policy"]
            return policy, {row[0] for row in db.execute("SELECT DISTINCT path FROM chunks")}

    def test_07_upgrade_from_0_18_0_loses_nothing(self):
        self.assertNotEqual(self.old["version"], __version__)
        project = tree(self.project)
        owned = {name: (self.home / name).read_bytes() for name in self.old["home"]
                 if name.startswith(("config/", "learning/", "skills/seed-swap/", "skills/handoff/"))
                 or name == "rules/user.md"}
        self.assertEqual(len(owned), 8)
        policy, paths = self.indexed()
        self.assertEqual(policy, 2)
        self.assertIn("PROPOSALS.md", paths)

        # The first question after installing the new version rebuilds the old index, once.
        first = self.cli("ask", "tomato rotation", "--json")
        self.assertIn("rebuilt", first.stderr)
        self.assertIn("context.md", self.paths(json.loads(first.stdout)["chunks"], "garden-notes"))
        self.assertNotIn("rebuilt", self.cli("ask", "tomato rotation").stderr)
        policy, paths = self.indexed()
        self.assertGreater(policy, 2)
        self.assertIn("rules/user.md", paths)
        self.assertFalse({p for p in paths if p.endswith(".patch")} | ({"PROPOSALS.md"} & paths))
        self.assertEqual(self.ask("marigold"), [])

        report = self.cli("upgrade").stdout
        self.assertIn("kept modified: skills/handoff", report)
        self.assertEqual({name: (self.home / name).read_bytes() for name in owned}, owned)
        kit = ROOT / "modules/skills-learning/skills/grill/SKILL.md"
        self.assertNotEqual("".join(self.old["home"]["skills/grill/SKILL.md"]).encode("utf-8"), kit.read_bytes())
        self.assertEqual((self.home / "skills/grill/SKILL.md").read_bytes(), kit.read_bytes())
        self.assertEqual((self.home / "rules/core.md").read_bytes(), (ROOT / "core/CORE_RULES.md").read_bytes())
        self.assertTrue((self.home / "skills/audit/SKILL.md").is_file())
        manifest = json.loads((self.home / ".wayslate-kit-manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["kit_version"], __version__)
        self.assertEqual(self.git("status", "--porcelain"), "")

        # Skill links move to the directory the client reads now. Foreign entries stay where they are.
        self.assertEqual([p.name for p in self.legacy.iterdir()], ["own-skill"])
        current = self.account / ".gemini/config/skills"
        for name in (*self.old["legacy_links"], "seed-swap"):
            self.assertTrue((current / name / "SKILL.md").is_file(), name)

        # The project keeps its 0.18.0 bootstrap and the owner keeps the entry named after a slug.
        self.assertIn("WAYSLATE_CHECK=PASS", self.cli("check", self.project).stdout)
        self.start(self.project, "--name", "Garden Notes", "--owner", "Ana López", "--language", "es", "--no-sync")
        after = tree(self.project)
        self.assertEqual({name: after.get(name) for name in project}, project)
        self.assertIn(b"MODE = AUDIT", after["AI_BOOTSTRAP.md"])
        self.assertEqual({name: (self.home / name).read_bytes() for name in owned}, owned)
        self.assertEqual(self.cli("lang", "--human", "Ana López").stdout.strip(), "es")
        self.assertIn("rules/user.md", self.paths(self.ask("watering amounts in litres"), "home"))

    def test_07_pinned_project_is_offered_the_new_release(self):
        lock = (ROOT / "tests/framework/fixtures/consumer_0_18_0_upstream.lock.json").read_bytes()
        self.put(self.project / "framework/upstream.lock.json", lock)
        info = json.loads(self.cli("rollout", "--check-update", self.project, "--json").stdout)
        self.assertEqual((info["status"], info["installed_version"], info["latest_version"]),
                         ("UPDATE_AVAILABLE", "0.18.0", __version__))
        self.assertEqual((self.project / "framework/upstream.lock.json").read_bytes(), lock)


class StorageJourney(Journey):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.dict(os.environ, self.env, clear=True))
        os.environ.pop("CODEX_HOME")  # the CODEX_ prefix marks an agent session, which may not approve
        server = ThreadingHTTPServer(("127.0.0.1", 0), dav.DavHandler)
        self.remote = server.dav = {"files": {"doc.md": b"one", "a/b/deep.md": b"deep"}, "folders": {"", "a", "a/b"},
                                    "log": [], "drop_reply_for": []}
        threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_port}/dav"

    def connect(self, *, offline_cache=True, **limits):
        manifest = {
            "schema_version": "wayslate-storage-connector/v1", "connector_id": "journey",
            "backend_type": "nextcloud_webdav", "root_locator": self.url,
            "approval_mode": "proposal_folder", "write_policy": "approved_apply",
            "capabilities": dict(versioning=False, atomic_cas=True, offline_cache=offline_cache,
                                 branch_review=False, binary_attachments=True),
            "auth": {"mode": "none"}}
        return sc.WebDavConnector(manifest, approval_state=self.base / "approvals", limits=limits)

    def test_08_only_an_operator_receipt_lets_a_proposal_through(self):
        connector = self.connect()
        revision = connector.read("doc.md")[1]
        connector.stage_proposal("edit", "two")

        def commit():
            return connector.commit_approved("edit", "doc.md", expected_revision=revision)

        with self.assertRaisesRegex(sc.StorageConnectorError, "APPROVAL_REQUIRED: no operator receipt"):
            commit()
        # A forged receipt sits at the right address but was not written for this exact request.
        request = sc._approval_request(connector, "doc.md", revision, b"two")
        receipt = connector.approvals.path() / f"{connector.approvals._key(request)}.json"
        soon = time.time() + 60
        for forged in ("not json", "[]", json.dumps({"request": {}, "expires": soon}),
                       json.dumps({"request": {**request, "decision": "REJECT"}, "expires": soon}),
                       json.dumps({"request": request, "expires": soon * 2}), json.dumps({"request": request})):
            receipt.write_text(forged, encoding="utf-8")
            with self.assertRaisesRegex(sc.StorageConnectorError, "APPROVAL_REQUIRED"):
                commit()
        receipt.unlink(missing_ok=True)

        sc.issue_approval_receipt(connector, "edit", "doc.md", expected_revision=revision, confirm=lambda *_: True)
        self.remote["files"]["proposals/edit"] = b"tampered"
        with self.assertRaisesRegex(sc.StorageConnectorError, "APPROVAL_REQUIRED"):
            commit()
        self.assertEqual(self.remote["files"]["doc.md"], b"one")
        self.remote["files"]["proposals/edit"] = b"two"
        self.assertTrue(commit()["proposal_removed"])
        self.assertEqual({name: data for name, data in self.remote["files"].items() if not name.startswith("a/")},
                         {"doc.md": b"two", "applied/edit": b"two"})
        with self.assertRaises(sc.StorageConnectorError):
            commit()

    def test_08_listing_is_bounded_and_the_cache_follows_deletions(self):
        self.assertEqual([item["path"] for item in self.connect().list()], ["a/b/deep.md", "doc.md"])
        self.assertEqual({depth for method, _, depth in self.remote["log"] if method == "PROPFIND"}, {"1"})
        for limits in ({"depth": 1}, {"collections": 1}):
            with self.assertRaises(sc.StorageConnectorError):
                self.connect(**limits).list()
        cache = self.base / "cache"
        with self.assertRaisesRegex(sc.StorageConnectorError, "offline_cache is false"):
            self.connect(offline_cache=False).sync_cache(cache)
        self.assertFalse(cache.exists())
        self.connect().sync_cache(cache)
        self.assertEqual((cache / "a/b/deep.md").read_bytes(), b"deep")
        del self.remote["files"]["a/b/deep.md"]
        self.assertEqual(self.connect().sync_cache(cache)["pruned_files"], 1)
        self.assertFalse((cache / "a").exists())
        self.assertTrue((cache / "doc.md").is_file())


class ServerJourneys(Journey):
    def test_09_read_only_server_leaves_an_empty_home_empty(self):
        before = tree(self.base)
        replies = self.rpc(("tools/list", {}), tool("ask", question="anything"), tool("learn", slug="x", note="y"),
                           tool("rules_list"), ("resources/list", {}), flags=["--read-only"])
        self.assertNotIn("wayslate_learn", {item["name"] for item in replies[0]["result"]["tools"]})
        failed, text = self.outcome(replies[1])
        self.assertTrue(failed and "Run `wayslate start .`" in text, text)
        failed, text = self.outcome(replies[2])
        self.assertTrue(failed and "--read-only" in text, text)
        self.assertEqual(tree(self.base), before)
        self.assertFalse((self.home / ".wayslate-state").exists())
        self.put(self.home / "rules/core.md", "# Core\n")  # a home that only lacks its index
        failed, text = self.outcome(self.rpc(tool("ask", question="anything"), flags=["--read-only"])[0])
        self.assertTrue(failed and "index build" in text, text)
        self.assertFalse((self.home / ".wayslate-state").exists())

    def test_09_restricted_servers_answer_without_writing_or_leaking(self):
        self.start(self.base / "diary", "--name", "Diary", "--no-sync")
        self.start(self.base / "club", "--name", "Club", "--mode", "team", "--no-sync")
        self.append(self.base / "diary/context.md", "\nThe cinnamon plan is PRIVATEDIARY.\n")
        self.append(self.base / "club/context.md", "\nThe cinnamon plan is PUBLICCLUB.\n")
        self.cli("rules", "add", "Never mention the cinnamon PRIVATERULE", "--global", "--yes")
        self.cli("index", "update")

        before = tree(self.base)
        failed, text = self.outcome(self.rpc(tool("ask", question="cinnamon plan"), flags=["--read-only"])[0])
        self.assertFalse(failed, text)
        for word in ("PRIVATEDIARY", "PUBLICCLUB", "PRIVATERULE"):  # positive control for the next server
            self.assertIn(word, text)
        self.assertEqual(tree(self.base), before)

        uri = "wayslate://home/rules/user.md"
        shared = self.rpc(
            tool("ask", question="cinnamon plan"), tool("rules_list"), ("resources/list", {}),
            ("resources/read", {"uri": uri}), tool("slice", path=str(self.home / "rules/user.md"), outline=True),
            tool("slice", path=str(self.base / "diary/context.md"), outline=True),
            tool("check", repo=str(self.base / "diary")), tool("learn", slug="x", note="y"), flags=["--shared-only"])
        failed, text = self.outcome(shared[0])
        self.assertFalse(failed, text)
        self.assertIn("PUBLICCLUB", text)
        self.assertEqual([rule["scope"] for rule in json.loads(self.outcome(shared[1])[1])["rules"]], ["core"])
        self.assertNotIn(uri, {item["uri"] for item in shared[2]["result"]["resources"]})
        self.assertIn("error", shared[3])
        for reply in shared[4:]:
            self.assertTrue(self.outcome(reply)[0], reply)
        self.assertNotIn("PRIVATE", json.dumps(shared))
        open_server = self.rpc(("resources/list", {}), ("resources/read", {"uri": uri}))
        self.assertIn(uri, {item["uri"] for item in open_server[0]["result"]["resources"]})
        self.assertIn("PRIVATERULE", json.dumps(open_server[1]))

    def test_09_single_file_install_preview_is_redacted(self):
        pyz = build_zipapp.build_zipapp(self.base / "wayslate.pyz").resolve()
        servers = {"other": {"command": "x", "env": {"KEY": "CANARY1"}},
                   "wayslate": {"command": "old-launcher", "args": ["mcp"], "env": {"KEY": "CANARY2"}}}
        settings = json.dumps({"apiKey": "CANARY3", "mcpServers": servers})
        configs = {
            "claude-code": (self.account / ".claude.json", settings),
            "codex": (self.codex / "config.toml", 'key = "CANARY"\n[mcp_servers.other]\ncommand = "x"\n'
                                                  'env = {K = "CANARY"}\n'),
            "gemini-cli": (self.account / ".gemini/settings.json", settings),
            "antigravity": (self.account / ".gemini/config/mcp_config.json", settings),
        }
        for path, text in configs.values():
            self.put(path, text)
        before = tree(self.account, skip=[".cache"])
        for client, (path, _) in configs.items():
            with self.subTest(client):
                shown = self.run_python(pyz, "mcp", "--install", client, "--dry-run")
                self.assertIn(str(path), shown.stdout)
                added = "".join(line[1:] for line in shown.stdout.splitlines() if line.startswith("+"))
                self.assertIn(json.dumps(str(pyz)), added)
                self.assertNotIn("CANARY", shown.stdout + shown.stderr)
                if client != "codex":
                    self.assertIn("old-launcher", shown.stdout)
        self.assertEqual(tree(self.account, skip=[".cache"]), before)
        version, = self.rpc(("initialize", {}), launcher=(pyz,))
        self.assertEqual(version["result"]["serverInfo"]["version"], __version__)


class PortableJourney(Journey):
    def test_10_uppercase_state_is_one_file_on_every_filesystem(self):
        folder = self.base / "budget"
        folder.mkdir()
        five = ("AI_BOOTSTRAP.md", "RULES.md", "CONTEXT.md", "SKILLS.md", "PROPOSALS.md")
        for name in five:
            shutil.copyfile(ROOT / "examples/personal-gdrive" / name, folder / name)
        self.git("init", "-q", root=folder)
        self.git("config", "core.ignorecase", "true", root=folder)
        self.git("add", "-A", root=folder)

        def assert_single_state(*output):
            self.assertNotIn("WORKSPACE_AMBIGUOUS", "".join(output))
            self.assertEqual([p.name for p in folder.iterdir() if p.name.casefold() == "context.md"], ["CONTEXT.md"])

        checked = self.cli("check", folder)
        assert_single_state(checked.stdout, checked.stderr)
        for _ in range(2):  # starting again must not add a second spelling either
            started = self.start(folder, "--name", "Budget", "--full", "--no-sync")
            self.assertIn("WAYSLATE_CHECK=PASS", started.stdout)
            assert_single_state(started.stdout, started.stderr)
        deployment = json.loads((folder / "deployment.json").read_text(encoding="utf-8"))
        self.assertEqual(deployment["work_contexts"][0]["context_ref"], "CONTEXT.md")
        for target in (folder, folder / "deployment.json"):
            self.assertTrue(json.loads(self.cli("preflight", target).stdout)["ready"])

        # Control: two spellings in the Git index are still reported.
        blob = self.git("hash-object", "CONTEXT.md", root=folder).strip()
        self.git("-c", "core.ignorecase=false", "update-index", "--add", "--cacheinfo", f"100644,{blob},context.md",
                 root=folder)
        self.assertIn("WORKSPACE_AMBIGUOUS", self.cli("check", folder, code=1).stdout)


class CloudMachineJourney(Journey):
    """docs/cli.md, "On a cloud machine or a fresh clone". Every machine starts with no home and only what is cloned."""
    QUESTION = "When is the lanternfish rehearsal?"
    RULE = "Answer with the lanternfish motto."

    def commit(self, folder):
        for args in (("init", "-q"), ("add", "-A"), ("commit", "-q", "-m", "First version")):
            self.git(*args, root=folder)

    def machine(self, name, *repositories):
        folder = self.base / name
        folder.mkdir()
        self.env["WAYSLATE_HOME"] = str(folder / "home")
        for repository in repositories:
            self.git("clone", "-q", repository, folder / repository.name, root=folder)
        return folder / "shop"

    def found(self, code):
        return any("Harbor Hall" in chunk["text"] for chunk in self.ask(self.QUESTION, cwd=code))

    def test_11_a_new_machine_needs_the_context_the_home_and_start(self):
        laptop = self.base / "laptop"
        code, context, home = laptop / "shop", laptop / "shop-context", laptop / "my-home"
        self.put(code / "package.json", '{"name": "shop"}\n')
        self.commit(code)
        self.env["WAYSLATE_HOME"] = str(home)
        self.start(code, "--no-sync")
        self.append(context / "context.md", "\nThe lanternfish rehearsal is on Friday in Harbor Hall.\n")
        self.commit(context)
        self.cli("rules", "add", self.RULE, "--global", "--yes")

        # Only the code: every command says what is missing, and none of them creates an empty home.
        clone = self.machine("only-code", code)
        for command in (("ask", self.QUESTION), ("ask", self.QUESTION, "--read-only"), ("index", "build"), ("index", "stats")):
            refused = self.cli(*command, cwd=clone, code=1).stderr
            self.assertIn("there is no Wayslate home on this machine yet", refused)
            self.assertIn("Run `wayslate start .` in your project first", refused)
            self.assertNotIn("Errno", refused)
        checked = self.cli("check", cwd=clone).stdout
        self.assertIn("WAYSLATE_CHECK=NO_CONTEXT", checked)
        self.assertIn("clone that one first, next to this folder, as shop-context", checked)
        self.assertFalse((clone.parent / "home").exists())
        # These two keep something in the home folder, and that does not make it one.
        self.cli("hooks", "install", "--client", "claude", "--config", clone.parent / "client.json", "--yes", cwd=clone)
        self.cli("journal", "on", "--yes", cwd=clone)
        self.assertTrue((clone.parent / "home").is_dir())
        self.assertIn("there is no Wayslate home on this machine yet", self.cli("ask", self.QUESTION, cwd=clone, code=1).stderr)
        started = self.start(clone, "--no-sync")
        self.assertIn("WAYSLATE_CHECK=PASS", started.stdout)
        self.assertIn(f"this creates a new, empty context in {clone.parent / context.name}", started.stderr)
        self.assertIn("WAYSLATE_CHECK=PASS", self.cli("check", cwd=clone).stdout)
        self.assertFalse(self.found(clone))
        with self.assertRaises(subprocess.CalledProcessError):
            self.git("clone", "-q", context, clone.parent / context.name, root=clone.parent)

        # Code and context side by side: `init-home` does not add the project, and `start` does.
        clone = self.machine("side-by-side", code, context)
        self.assertIn("shop-context is next to it: run `wayslate start .`", self.cli("check", cwd=clone).stdout)
        self.cli("init-home", cwd=clone)
        self.assertFalse(self.found(clone))
        self.assertNotIn("new, empty context", self.start(clone, "--no-sync").stderr)
        self.assertTrue(self.found(clone))
        for repository in (clone, clone.parent / context.name):
            self.assertEqual(self.git("status", "--short", root=repository), "")
        self.assertNotIn(self.RULE, self.cli("rules", "list", cwd=clone).stdout)

        # With a clone of the home, the personal rules are there too.
        clone = self.machine("with-home", code, context, home)
        self.env["WAYSLATE_HOME"] = str(clone.parent / home.name)
        self.start(clone, "--no-sync")
        self.assertTrue(self.found(clone))
        self.assertIn(self.RULE, self.cli("rules", "list", cwd=clone).stdout)


if __name__ == "__main__":
    unittest.main()
