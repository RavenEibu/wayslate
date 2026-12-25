"""Index, retrieval and secret screening fixes before 0.21.0. Every case runs in a disposable home."""
import contextlib
import io
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests._env import isolated_env

ROOT = Path(__file__).resolve().parents[1]
BIN = ROOT / "tools/bin/wayslate"
sys.path.insert(0, str(ROOT / "tools"))

import context_lint
from modules.knowledge import query, secrets, store
from wayslate import common, index, mcp_server, start

LOGIN = json.dumps(index.login())
ENFORCED = hasattr(os, "geteuid") and os.geteuid() != 0
SECRET = "DB_PASSWORD=" + "hunter2222"


class Fixture(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.env = isolated_env(self.base)
        self.enterContext(patch.dict(os.environ, self.env, clear=True))
        self.home, self.account = self.base / "home", self.base / "account"
        self.db = self.home / ".wayslate-state/index.sqlite"
        self.addCleanup(mcp_server.set_policy)

    def write(self, files):
        for name, text in files.items():
            path = self.base / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))

    def roots(self, *names, visibility="shared", extra=""):
        self.write({"home/config/knowledge.toml": "".join(
            f'[roots.{name}]\npath = "../{name}"\nvisibility = "{visibility}"\nowner = {LOGIN}\n{extra}\n'
            for name in names)})

    def cli(self, *args, code=0, cwd=None, **options):
        result = subprocess.run([sys.executable, str(BIN), *map(str, args)], env=self.env, cwd=cwd or self.base,
                                capture_output=True, text=True, encoding="utf-8", **options)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result

    def ask(self, question, *args, cwd=None):
        return json.loads(self.cli("ask", question, "--json", *args, cwd=cwd).stdout)

    def paths(self, pack):
        return {chunk["path"]: chunk["status"] for chunk in pack["chunks"]}

    def closed(self, folder, mode):
        """Take permissions away, and give them back before the temporary directory is removed."""
        folder.chmod(mode)
        self.addCleanup(lambda: folder.exists() and folder.chmod(0o700))


class MissingRoots(Fixture):
    def setUp(self):
        super().setUp()
        self.write({"old/a.md": "Old needle.\n", "home/rules/user.md": "# Mine\n"})
        self.roots("old")
        self.cli("index", "build")
        shutil.move(self.base / "old", self.base / "away")

    def test_start_skips_a_missing_root_and_names_it(self):
        shown = self.cli("start", self.base / "fresh", "--name", "Fresh", "--yes", "--no-sync")
        self.assertIn("Ready.", shown.stdout)
        self.assertIn("[roots.old]", shown.stderr)
        self.assertIn(str(self.base / "old"), shown.stderr)
        self.assertIn("fresh", {chunk["repo"] for chunk in self.ask("Fresh project")["chunks"]})

    def test_a_home_change_refreshes_the_other_roots(self):
        shown = self.cli("rules", "add", "Prune the lanternfish hedge", "--global", "--yes")
        self.assertIn("[roots.old]", shown.stderr)
        self.assertNotIn("needs an update", shown.stderr)
        self.assertIn("rules/user.md", self.paths(self.ask("lanternfish hedge", "--no-auto-update")))
        self.assertEqual(self.paths(self.ask("needle")), {"a.md": "STALE"})  # the last text is kept, and says so

    def test_the_explicit_command_stays_strict_and_names_the_root(self):
        for action in ("build", "update"):
            shown = self.cli("index", action, code=1).stderr
            self.assertIn("[roots.old]", shown)
            self.assertIn(str(self.base / "old"), shown)


class StartRefusals(Fixture):
    def state(self):
        return sorted(path.relative_to(self.base).as_posix() for path in self.base.rglob("*"))

    def test_the_wayslate_home_and_the_account_are_never_a_project(self):
        self.write({"app/package.json": "{}"})
        before = self.state()
        for arguments, options, reason in (
                ((self.home,), {}, "is your Wayslate home"), ((self.account,), {}, "is your home folder"),
                ((), {"cwd": self.account}, "is your home folder"),
                ((self.base / "app", "--context-repo", self.home), {}, "is your Wayslate home"),
                ((self.base / "app", "--context-repo", self.account), {}, "is your home folder"),
                ((self.account, "--context-repo", self.base / "ctx"), {}, "is your home folder")):
            with self.subTest(arguments):
                shown = self.cli("start", *arguments, "--yes", "--no-sync", code=1, **options)
                self.assertIn(reason, shown.stderr)
                self.assertEqual(self.state(), before)

    def test_a_folder_inside_the_account_still_works(self):
        self.assertIn("Ready.", self.cli("start", self.account / "notes", "--yes", "--no-sync").stdout)

    def test_the_home_is_never_registered_twice(self):
        self.write({"home/config/knowledge.toml": ""})
        self.assertIsNone(start._register_knowledge_root(self.home, "home", self.home))
        self.assertEqual((self.home / "config/knowledge.toml").read_bytes(), b"")


class ChangedRoots(Fixture):
    def test_a_home_change_does_not_activate_new_roots(self):
        self.write({"garden/a.md": "Garden needle.\n", "vault/v.md": "Unconfirmed zebra.\n",
                    "home/rules/user.md": "# Rules\n"})
        self.roots("garden")
        self.cli("index", "build")
        before = self.db.read_bytes()
        self.roots("garden", "vault")
        shown = self.cli("rules", "add", "Prune in March", "--global", "--yes").stderr
        self.assertIn("run `wayslate index update`", shown)
        self.assertEqual(self.db.read_bytes(), before)
        self.assertIn("source configuration changed", self.cli("ask", "zebra", code=1).stderr)
        self.cli("index", "update")
        self.assertEqual(self.paths(self.ask("zebra")), {"v.md": "CURRENT"})

    def test_a_home_change_builds_a_missing_index_and_renews_an_outdated_policy(self):
        self.write({"garden/a.md": "Garden needle.\n"})
        self.roots("garden")
        with contextlib.redirect_stderr(io.StringIO()) as errors:
            index.after_change()
            with store.database(self.home) as db:
                data = json.loads(db.execute("SELECT signature FROM settings").fetchone()[0])
                db.execute("UPDATE settings SET signature=?", (json.dumps({**data, "index_policy": 3}),))
            index.after_change()
        self.assertEqual(errors.getvalue(), "")
        with store.database(self.home, readonly=True) as db:
            self.assertTrue(store.built(db, index.sources()))


@unittest.skipUnless(ENFORCED, "needs enforced POSIX permissions")
class ClosedFolders(Fixture):
    def setUp(self):
        super().setUp()
        self.write({"garden/a.md": "Open needle.\n", "garden/deep/b.md": "Closed zebra.\n",
                    "garden/deep/er/c.md": "Closed okapi.\n"})
        self.roots("garden")
        self.cli("index", "build")

    def indexed(self):
        with contextlib.closing(sqlite3.connect(self.db)) as db:
            return {row[0] for row in db.execute("SELECT DISTINCT path FROM chunks WHERE repo='garden'")}

    def test_closed_folders_keep_their_rows_and_say_stale(self):
        every = {"a.md", "deep/b.md", "deep/er/c.md"}
        # 0o444 lists the names and refuses everything else. 0 refuses to list them too.
        for mode in (0o444, 0):
            for folder in ("deep", "deep/er"):
                with self.subTest(mode=oct(mode), folder=folder):
                    closed = self.base / "garden" / folder
                    self.closed(closed, mode)
                    self.write({"garden/a.md": f"Open needle {mode} {folder}.\n"})  # so that a refresh commits
                    shown = self.cli("ask", "needle zebra okapi", "--json")
                    self.assertIn(f"garden:{folder}/ cannot be read", shown.stderr)
                    pack = json.loads(shown.stdout)
                    self.assertEqual(pack["index"], "STALE")
                    self.assertEqual(self.paths(pack)["a.md"], "CURRENT")
                    self.assertEqual(self.paths(pack)["deep/er/c.md"], "STALE")
                    self.assertEqual(self.indexed(), every)
                    # Nothing changed since, and it is still not current.
                    for args in ((), ("--read-only",), ("--no-auto-update",)):
                        self.assertEqual(self.ask("needle", *args)["index"], "STALE", args)
                    closed.chmod(0o700)
                    self.assertEqual(self.ask("needle")["index"], "CURRENT")
        (self.base / "garden/deep/b.md").unlink()
        self.assertEqual(self.ask("needle")["index"], "CURRENT")
        self.assertEqual(self.indexed(), every - {"deep/b.md"})  # a real deletion is still one

    def test_a_rebuild_remembers_what_it_could_not_read(self):
        closed = self.base / "garden/deep"
        self.closed(closed, 0o444)
        self.assertEqual(json.loads(self.cli("index", "build").stdout)["unread_files"], 2)
        self.assertEqual(self.ask("needle")["index"], "STALE")
        closed.chmod(0o700)
        self.assertEqual(self.paths(self.ask("zebra")), {"deep/b.md": "CURRENT"})
        self.assertEqual(self.ask("needle")["index"], "CURRENT")

    def test_a_closed_root_and_git_history_are_handled(self):
        for args in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "one"]):
            subprocess.run(["git", "-C", str(self.base / "garden"), *args], check=True, env=self.env)
        self.assertEqual(self.ask("needle")["index"], "CURRENT")
        self.closed(self.base / "garden/deep", 0)
        self.write({"garden/a.md": "Open needle, later.\n"})
        subprocess.run(["git", "-C", str(self.base / "garden"), "commit", "-q", "-a", "--amend", "-m", "two"],
                       check=True, env=self.env, capture_output=True)
        pack = self.ask("needle zebra")
        self.assertEqual((pack["index"], self.paths(pack)["a.md"]), ("STALE", "CURRENT"))
        (self.base / "garden/deep").chmod(0o700)
        pack = self.ask("needle zebra")
        self.assertEqual((pack["index"], set(self.paths(pack).values())), ("CURRENT", {"CURRENT"}))
        self.closed(self.base / "garden", 0)
        self.assertEqual(self.ask("needle")["index"], "STALE")
        self.assertEqual(self.indexed(), {"a.md", "deep/b.md", "deep/er/c.md"})


class RulesSpelling(Fixture):
    def test_root_rules_are_indexed_under_any_spelling(self):
        root = store.Root("garden", self.base, "shared", "", ("RULES.md", "*.md"), ("drafts/*",))
        for name in ("rules.md", "Rules.md", "RULES.md", "RULES.MD"):
            self.assertTrue(root.accepts(name), name)
        self.assertFalse(root.accepts("docs/RULES.MD"))
        only = store.Root("garden", self.base, "shared", "", ("RULES.md",), ())
        self.assertTrue(only.accepts("rules.md"))
        self.assertFalse(only.accepts("notes.md"))
        hidden = store.Root("garden", self.base, "shared", "", ("*.md",), ("RULES.md",))
        self.assertFalse(hidden.accepts("Rules.md"))
        self.assertFalse(store.Root("garden", self.base, "shared", "", ("*.txt",), ()).accepts("rules.md"))

    def test_an_adopted_rules_file_leads_the_answer(self):
        self.write({"garden/RULES.MD": "- Prune the lanternfish hedge in March.\n", "garden/context.md": "# State\n",
                    "garden/AI_BOOTSTRAP.md": "# Garden\n"})
        self.cli("start", self.base / "garden", "--yes", "--no-sync")
        chunk = self.ask("lanternfish hedge")["chunks"][0]
        self.assertEqual((chunk["path"].casefold(), chunk["evidence_class"]), ("rules.md", "standing rule"))


class WriteAheadLog(Fixture):
    def setUp(self):
        super().setUp()
        self.write({"garden/a.md": "Garden needle.\n"})
        self.roots("garden")
        self.cli("index", "build")

    def files(self):
        return {path.name: path.read_bytes() for path in self.db.parent.iterdir() if path.name.startswith("index")}

    def test_a_read_never_creates_log_files(self):
        with contextlib.closing(sqlite3.connect(self.db)) as db:
            db.execute("PRAGMA journal_mode=WAL")
        self.assertEqual(self.db.read_bytes()[18:20], b"\x02\x02")
        for sibling in (False, True):
            if sibling:  # a rollback header with a log left next to it
                self.cli("index", "build")
                self.db.with_name("index.sqlite-wal").write_bytes(b"")
            before = self.files()
            shown = self.cli("ask", "needle", "--read-only", code=1).stderr
            self.assertIn("write-ahead log", shown)
            self.assertIn("wayslate index update", shown)
            self.assertEqual(self.files(), before)
        # The advice works.
        self.cli("index", "update")
        self.assertEqual(set(self.files()), {"index.sqlite"})
        self.assertEqual(self.paths(self.ask("needle", "--read-only")), {"a.md": "CURRENT"})

    def test_an_ordinary_question_converts_the_index(self):
        with contextlib.closing(sqlite3.connect(self.db)) as db:
            db.execute("PRAGMA journal_mode=WAL")
        self.assertEqual(self.paths(self.ask("needle")), {"a.md": "CURRENT"})
        self.assertEqual(self.db.read_bytes()[18:20], b"\x01\x01")


class LeadingRules(Fixture):
    def test_every_leading_rule_enters_before_any_linked_page(self):
        self.write({
            "garden/RULES.md": "- Prune the hedge, see [plan](plan.md).\n",
            "garden/plan.md": "Plan " + "filler " * 60 + "\n",
            "garden/other.md": "Prune notes, see [extra](extra.md).\n", "garden/extra.md": "Extra page.\n",
            "home/rules/user.md": "- Prune the hedge in March.\n"})
        self.roots("garden")
        self.cli("index", "build")
        pack = self.ask("prune the hedge", "--budget", "9000")
        order = [chunk["path"] for chunk in pack["chunks"]]
        self.assertEqual(order[:3], ["RULES.md", "rules/user.md", "plan.md"])
        linked = {chunk["path"]: chunk.get("via", "") for chunk in pack["chunks"]}
        self.assertIn("RULES.md", linked["plan.md"])
        self.assertIn("other.md", linked["extra.md"])
        # With room for one page less, the linked page is the one that is left out.
        size = {chunk["path"]: len(json.dumps({k: v for k, v in chunk.items()}, ensure_ascii=False).encode())
                for chunk in pack["chunks"]}
        pack = self.ask("prune the hedge", "--budget", str(size["RULES.md"] + size["rules/user.md"] + 20))
        self.assertEqual([chunk["path"] for chunk in pack["chunks"]], ["RULES.md", "rules/user.md"])

    def test_two_leading_rules_that_link_to_each_other_still_expand(self):
        self.write({"garden/RULES.md": "- Prune the hedge, see home:rules/user.md.\n",
                    "home/rules/user.md": "- Prune the hedge, see [method](../library.md).\n",
                    "home/library.md": "The method.\n"})
        self.roots("garden", visibility="private")
        self.cli("index", "build")
        found = {chunk["path"]: "via" in chunk for chunk in self.ask("prune the hedge", "--budget", "9000")["chunks"]}
        self.assertEqual(found, {"RULES.md": False, "rules/user.md": False, "library.md": True})


class Citations(unittest.TestCase):
    def test_numbered_lists_can_be_cited(self):
        for answer in ("1. Prune in March [a].\n2. Water daily [b].", "1) Prune in March [a].", "- 1. Prune [a].",
                       "10. Prune in March [a]. Water daily [b]."):
            self.assertTrue(query.cited(answer, {"a", "b"}), answer)
        for answer in ("1. Prune in March.\n2. Water daily [b].", "1. [a].", "1.", "1. Prune [a]. 2. Water.",
                       "In 1999. Prune [a]."):
            self.assertFalse(query.cited(answer, {"a", "b"}), answer)

    def test_a_problem_names_the_first_line_the_reason_and_the_tag(self):
        for answer, line, reason, ref in (
                ("# Title\n\nPrune in March [a].\nWater daily.\nFeed it.", 4, "MISSING_CITATION", None),
                ("Prune in March [a]. Water daily [zz].", 1, "CITATION_NOT_VALID", "zz"),
                ("Prune in March [a].\n\n[b] says water daily.", 3, "CITATION_NOT_AT_END_OF_CLAIM", "b"),
                ("Prune in March [a].\n```\ncode", 2, "UNCLOSED_CODE_BLOCK", None),
                ("# Title\n", None, "NO_CLAIMS", None), ("", None, "NO_CLAIMS", None)):
            self.assertEqual(query.citation_problem(answer, {"a", "b"}), {"line": line, "reason": reason, "ref": ref}, answer)
            self.assertFalse(query.cited(answer, {"a", "b"}))

    def test_unknown_passes_alone_with_or_without_a_period(self):
        for answer in ("UNKNOWN", "UNKNOWN.", " UNKNOWN.\n"):
            self.assertTrue(query.cited(answer, set()), answer)
        for answer in ("UNKNOWN..", "Unknown.", "UNKNOWN. Water daily.", "The date is UNKNOWN."):
            self.assertFalse(query.cited(answer, set()), answer)


class Screening(Fixture):
    # Assembled so that no scanner mistakes this file for a leak.
    LINK = "https" + "://sam:" + "hunter2222" + "@example.invalid/feed"

    def test_web_addresses_with_credentials_are_secrets(self):
        self.assertTrue(secrets.has_secret(f"Feed: {self.LINK}"))
        self.write({"ws/a.md": f"Feed: {self.LINK}\n"})
        self.assertIn("CREDENTIAL_URI", {finding["code"] for finding in context_lint.check_secrets(self.base / "ws")})
        for harmless in ("https://example.invalid:8443/a@b", "https://example.invalid/@sam", "http://localhost:80"):
            self.assertFalse(secrets.has_secret(harmless), harmless)

    def test_withheld_passages_are_counted_without_their_text(self):
        self.write({"garden/a.md": f"Needle.\n\n{SECRET}\n\nFeed: {self.LINK}\n"})
        self.roots("garden")
        for action in (("index", "build"), ("ask", "needle")):
            shown = self.cli(*action)
            self.assertIn("knowledge: 2 passages look like a secret and were not indexed", shown.stderr)
            self.assertNotIn("hunter2222", shown.stdout + shown.stderr)
            self.assertNotIn("a.md", shown.stderr)
            self.write({"garden/a.md": f"Needle again.\n\n{SECRET}\n\nFeed: {self.LINK}\n"})
        self.assertNotIn("hunter2222", self.db.read_bytes().decode("latin-1"))
        self.write({"garden/a.md": f"Needle once more.\n\n{SECRET}\n"})
        self.assertNotIn("secret", self.cli("ask", "needle", "--shared").stderr)
        mcp_server.set_policy(shared_only=True)
        self.write({"garden/a.md": f"Needle for the client.\n\n{SECRET}\n"})
        reply = mcp_server.call_tool("wayslate_ask", {"question": "needle"})["content"][0]["text"]
        self.assertIn("Needle for the client", reply)
        self.assertNotIn("secret", reply)


class Rebuild(Fixture):
    def setUp(self):
        super().setUp()
        self.write({"garden/a.md": "Garden needle.\n"})
        self.roots("garden")
        self.built = json.loads(self.cli("index", "build").stdout)

    def test_a_damaged_index_names_the_command_that_replaces_it(self):
        healthy, log = self.db.read_bytes(), self.db.with_name(self.db.name + "-journal")
        for damaged in (b"needle " * 2000, healthy[:len(healthy) // 2]):
            self.db.write_bytes(damaged)
            for args in (("ask", "needle"), ("ask", "needle", "--read-only"), ("index", "build"), ("index", "update")):
                shown = self.cli(*args, code=1).stderr
                self.assertIn("the knowledge index file is damaged", shown, args)
                self.assertIn("wayslate index rebuild", shown, args)
                self.assertNotIn(str(self.base), shown)
            log.write_bytes(b"left over")
            rebuilt = self.cli("index", "rebuild")
            self.assertEqual(json.loads(rebuilt.stdout), self.built)
            self.assertIn("a new one takes its place", rebuilt.stderr)
            self.assertFalse(log.exists())
            self.assertEqual(self.paths(self.ask("needle")), {"a.md": "CURRENT"})

    def test_a_healthy_index_is_built_again_in_place_and_keeps_its_vectors(self):
        with store.database(self.home) as db:
            text = db.execute("SELECT text FROM chunks").fetchone()[0]
            db.execute("INSERT INTO vectors VALUES(?, 'space', 'vector')", (store.text_key(text),))
        rebuilt = self.cli("index", "rebuild")
        self.assertEqual((json.loads(rebuilt.stdout), rebuilt.stderr), (self.built, ""))
        with store.database(self.home, readonly=True) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM vectors").fetchone()[0], 1)

    def test_a_busy_index_is_not_taken_for_a_damaged_one(self):
        holder = sqlite3.connect(self.db)
        self.addCleanup(holder.close)
        holder.execute("BEGIN EXCLUSIVE")
        with self.assertRaises(sqlite3.OperationalError):
            with store.database(self.home, timeout=0.05) as db:
                db.execute("SELECT * FROM files").fetchall()


class SavedPack(Fixture):
    def setUp(self):
        super().setUp()
        self.write({"garden/a.md": "Garden needle.\n"})
        self.roots("garden")
        self.cli("index", "build")

    def refused(self, *args):
        shown = self.cli("ask", "--check", "-", *args, code=1, input="UNKNOWN").stderr
        self.assertIn("no saved evidence pack", shown)
        for leaked in ("Errno", "last-pack-", ".wayslate-state", str(self.base)):
            self.assertNotIn(leaked, shown)

    def test_a_check_after_a_read_only_question_says_why_there_is_no_pack(self):
        self.refused()
        citation = self.ask("needle", "--read-only")["chunks"][0]["citation"]
        self.refused()
        self.refused("--read-only")
        self.assertEqual(self.ask("needle")["chunks"][0]["citation"], citation)
        shown = self.cli("ask", "--check", "-", input=f"The garden has a needle [{citation}].")
        self.assertTrue(json.loads(shown.stdout)["citations_valid"])

    def test_a_failed_check_says_where_and_why_and_names_the_question(self):
        citation = self.ask("needle")["chunks"][0]["citation"]
        good = f"The garden has a needle [{citation}]."
        passed = json.loads(self.cli("ask", "--check", "-", input=good).stdout)
        self.assertEqual(passed, {"citations_valid": True, "semantic_support": "NOT_EVALUATED", "question": "needle"})
        failed = json.loads(self.cli("ask", "--check", "-", code=1, input=f"{good}\nIt is made of steel.").stdout)
        self.assertEqual(failed["problem"], {"line": 2, "reason": "MISSING_CITATION", "ref": None})
        self.assertEqual((failed["citations_valid"], failed["question"]), (False, "needle"))
        self.write({"garden/a.md": "Another needle.\n"})
        stale = json.loads(self.cli("ask", "--check", "-", code=1, input=good).stdout)
        self.assertEqual(stale["problem"], {"line": 1, "reason": "CITATION_NOT_VALID", "ref": citation})

    def test_a_shared_check_never_repeats_the_question(self):
        self.ask("needle in the lanternfish garden", "--shared")
        for answer, code in (("UNKNOWN.", 0), ("It is made of steel.", 1)):
            shown = self.cli("ask", "--check", "-", "--shared", code=code, input=answer)
            self.assertNotIn("question", json.loads(shown.stdout))
            self.assertNotIn("lanternfish", shown.stdout + shown.stderr)
        mcp_server.set_policy(shared_only=True)
        reply = mcp_server.call_tool("wayslate_ask_check", {"draft_text": "It is made of steel."})["content"][0]["text"]
        self.assertIn("MISSING_CITATION", reply)
        self.assertNotIn("lanternfish", reply)

    def test_the_text_pack_offers_a_short_tag_that_the_check_accepts(self):
        shown = self.cli("ask", "needle").stdout
        chunk = self.ask("needle")["chunks"][0]
        self.assertIn(f"[{chunk['citation']}] CURRENT | {chunk['evidence_class']} | or [{chunk['short_ref']}]\n", shown)
        self.cli("ask", "--check", "-", input=f"The garden has a needle [{chunk['short_ref']}].")
        self.write({"garden/a.md": "Edited needle.\n"})
        old = self.cli("ask", "needle", "--no-auto-update").stdout
        self.assertIn("] STALE | ", old)
        self.assertNotIn(" | or [", old)

    def test_each_audience_has_its_own_pack(self):
        self.ask("needle", "--shared")
        self.refused()
        self.cli("ask", "--shared", "--check", "-", input="UNKNOWN")
        self.ask("needle")
        self.cli("ask", "--check", "-", input="UNKNOWN")

    def saved(self, name, *args):
        """What `wayslate ask QUESTION --json > NAME` leaves on disk."""
        path = self.base / name
        path.write_text(self.cli("ask", *args, "--json").stdout, encoding="utf-8")
        return path

    def test_an_answer_is_checked_against_the_pack_it_was_written_from(self):
        self.write({"garden/b.md": "Harbor hammer.\n"})
        pack = self.saved("needle.json", "needle")
        good = f"The garden has a needle [{json.loads(pack.read_text(encoding='utf-8'))['chunks'][0]['citation']}]."
        self.assertEqual([c["path"] for c in self.ask("hammer")["chunks"]], ["b.md"])  # it replaces the receipt
        self.cli("ask", "--check", "-", code=1, input=good)
        passed = json.loads(self.cli("ask", "--check", "-", "--pack", pack, input=good).stdout)
        self.assertEqual(passed, {"citations_valid": True, "semantic_support": "NOT_EVALUATED", "question": "needle"})
        pack.write_bytes(pack.read_text(encoding="utf-8").encode("utf-16"))  # `>` in Windows PowerShell 5
        self.cli("ask", "--check", "-", "--pack", pack, input=good)
        self.write({"garden/a.md": "Another needle.\n"})
        stale = json.loads(self.cli("ask", "--check", "-", "--pack", pack, code=1, input=good).stdout)
        self.assertEqual(stale["problem"]["reason"], "CITATION_NOT_VALID")

    def test_a_pack_works_with_nothing_written_to_the_home(self):
        pack = self.saved("needle.json", "needle", "--read-only")
        self.cli("ask", "--check", "-", "--pack", pack, "--read-only", input="UNKNOWN")
        self.assertEqual(list((self.base / "home/.wayslate-state").glob("last-pack-*")), [])

    def test_a_pack_cannot_vouch_for_what_the_index_does_not_show(self):
        self.roots("garden", visibility="private")
        self.cli("index", "update")
        private, invented = self.ask("needle")["chunks"][0]["citation"], "garden:none.md:L1-L1@worktree-" + "0" * 64
        forged = self.base / "forged.json"
        forged.write_text(json.dumps({"question": "lanternfish", "citations": [private, invented]}), encoding="utf-8")
        self.cli("ask", "--check", "-", "--pack", forged, input=f"A needle [{private}].")
        self.cli("ask", "--check", "-", "--pack", forged, code=1, input=f"A needle [{invented}].")
        shared = self.cli("ask", "--check", "-", "--pack", forged, "--shared", code=1, input=f"A needle [{private}].")
        self.assertNotIn("lanternfish", shared.stdout + shared.stderr)

    def test_a_file_that_is_not_a_pack_is_refused_with_the_way_to_save_one(self):
        self.ask("needle")
        for text in ("", "[]", "{}", '{"question": "q", "citations": [1]}', '{"question": "q", "citations": "garden"}', '{"question": "q", "chunks": [{}]}', "needle"):
            (self.base / "notes.json").write_text(text, encoding="utf-8")
            shown = self.cli("ask", "--check", "-", "--pack", self.base / "notes.json", code=1, input="UNKNOWN").stderr
            self.assertIn("notes.json is not an evidence pack", shown, text)
            self.assertIn("--json > pack.json", shown)
        self.assertIn("--pack goes with --check", self.cli("ask", "needle", "--pack", self.base / "notes.json", code=1).stderr)

    def test_a_missing_answer_file_is_still_named(self):
        self.ask("needle")
        shown = self.cli("ask", "--check", self.base / "absent-answer.txt", code=1).stderr
        self.assertIn("absent-answer.txt", shown)
        self.assertNotIn("no saved evidence pack", shown)


class MissingCompanion(Fixture):
    def setUp(self):
        super().setUp()
        self.write({"app/main.py": "", "app-context/CONTEXT.toml": '[[projects]]\nid = "app"\n',
                    "app-context/RULES.md": "- App rule.\n", "other/o.md": "UNRELATED needle.\n",
                    "home/rules/user.md": "- Mine.\n"})
        self.roots("app-context", "other", visibility="private")
        common.register_companion(self.base / "app", self.base / "app-context")
        self.cli("index", "build")
        self.assertNotIn("UNRELATED", self.cli("ask", "needle", cwd=self.base / "app").stdout)
        shutil.move(self.base / "app-context", self.base / "moved")

    def test_ask_stops_instead_of_searching_other_projects(self):
        code = self.base / "app"
        self.write({"answer.txt": "UNKNOWN"})
        for args in (("needle",), ("needle", "--read-only"), ("--check", self.base / "answer.txt")):
            shown = self.cli("ask", *args, code=1, cwd=code)
            self.assertIn("missing or no longer valid", shown.stderr)
            self.assertIn("--context-repo PATH", shown.stderr)
            self.assertNotIn("UNRELATED", shown.stdout)
        self.assertNotIn("UNRELATED", self.cli("ask", "needle", "--shared", cwd=code).stdout)
        self.assertIn("UNRELATED", self.cli("ask", "needle").stdout)  # another folder is not affected

    def test_reads_go_on_and_say_what_is_missing(self):
        code = self.base / "app"
        for args in (("rules", "list"), ("check",)):
            self.assertIn(f"warning: the context folder registered for {code} is missing",
                          self.cli(*args, cwd=code).stderr)
        self.assertNotIn("registered for", self.cli("rules", "list", "--global", cwd=code).stderr)
        self.assertNotIn("registered for", self.cli("check", self.base / "other").stderr)

        def rules(**arguments):
            reply = mcp_server.call_tool("wayslate_rules_list", arguments)
            return reply["isError"], reply["content"][0]["text"]

        with contextlib.chdir(code):
            for arguments in ({}, {"workspace": str(code)}):
                error, text = rules(**arguments)
                self.assertFalse(error, text)
                self.assertIn("missing or no longer valid", json.loads(text)["note"])
            self.write({"app/RULES.md": "- Leftover.\n"})
            data = json.loads(rules()[1])
            self.assertEqual(data["rules"][-1]["text"], "- Leftover.\n")
            self.assertIn("missing or no longer valid", data["note"])
            self.roots("app", "app-context")
            mcp_server.set_policy(shared_only=True)
            for arguments in ({}, {"workspace": str(code)}):
                text = rules(**arguments)[1]
                self.assertNotIn("missing", text)
                self.assertNotIn("app-context", text)


class Documentation(unittest.TestCase):
    def read(self, name):
        return " ".join((ROOT / name).read_text(encoding="utf-8").split())

    def test_embedding_and_citation_limits_are_stated(self):
        for name in ("docs/knowledge.md", "site/src/pages/knowledge.html"):
            text = self.read(name)
            self.assertNotIn("Text from private or excluded sources is removed first", text)
            self.assertNotIn("Text from private roots is removed first", text)
            self.assertRegex(text, r"your own private passages", name)
            self.assertRegex(text, r"[Tt]ables", name)

    def test_runtime_files_outside_the_workspace_are_documented(self):
        for name in ("docs/cli.md", "docs/knowledge.md", "site/src/pages/privacy.html"):
            text = self.read(name)
            self.assertIn("wayslate.pyz", text, name)
            self.assertIn("merge-tree", text, name)


if __name__ == "__main__":
    unittest.main()
