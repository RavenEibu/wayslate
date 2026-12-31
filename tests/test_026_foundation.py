"""The shared base of 0.26: one list of secrets, one table of clients, one list of what ships, and the small fixes with them."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import random
import re
import subprocess
import sys
import tempfile
import time
import tomllib
import unittest
from unittest import mock
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build_zipapp  # noqa: E402
from tests._env import cached_zipapp  # noqa: E402
import context_doctor  # noqa: E402
import context_lint  # noqa: E402
import fleet_dashboard  # noqa: E402
import handoff_preflight  # noqa: E402
import replay_harness  # noqa: E402
import rollout_upgrade  # noqa: E402
import text_files  # noqa: E402
from modules.knowledge import secrets, store  # noqa: E402
from tools import packaging  # noqa: E402
from tools.dev import release_audit  # noqa: E402
from tools.wayslate import (agent_guard, commit_format, common, goal, hook_clients, hooks, init_project, journal,  # noqa: E402
                            mcp_server, outputscan, receipts)
from tools.wayslate.__main__ import main  # noqa: E402

BOM = b"\xef\xbb\xbf"


class Base(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        # What Windows needs to find programs and a place for temporary files. Nothing about any client is passed on.
        keep = ("PATH", "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "TEMP", "TMP", "TMPDIR")
        self.env = {**{key: os.environ[key] for key in keep if key in os.environ}, "HOME": str(self.base), "USERPROFILE": str(self.base),
                    "WAYSLATE_HOME": str(self.base / "home"), "WAYSLATE_HUMAN": "sam", "GIT_CONFIG_GLOBAL": os.devnull,
                    "GIT_CONFIG_NOSYSTEM": "1", "PYTHONUTF8": "1"}
        self.enterContext(mock.patch.dict(os.environ, self.env, clear=True))

    def write(self, name, text):
        path = self.base / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))
        return path

    def git(self, *args, at, env=None):
        return subprocess.run(["git", "-C", str(at), "-c", "user.name=T", "-c", "user.email=t@example.invalid", *args],
                              check=True, capture_output=True, text=True, env={**os.environ, **(env or {})}).stdout.strip()

    def repository(self, name, text="fine\n"):
        folder = self.base / name
        folder.mkdir()
        self.git("init", "-q", "-b", "main", at=folder)
        (folder / f"{name}.txt").write_text(text, encoding="utf-8")
        self.git("add", ".", at=folder)
        self.git("commit", "-qm", "seed", at=folder)
        return folder

    def cli(self, *argv):
        """Return (exit code, standard output, standard error)."""
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(sys, "argv", ["wayslate", *argv]), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = main()
            except SystemExit as stop:
                code = stop.code
        return code, out.getvalue(), err.getvalue()


# Every value is synthetic and put together here, so that no scanner finds one in this file.
BODY = "aB3dE5gH" * 5
PERSON = "sam:" + "hunter2222"
WELL_KNOWN = {
    **{f"GitHub gh{kind}_": f"gh{kind}" + "_" + BODY for kind in "opsur"},
    "GitHub fine-grained": "github" + "_pat_" + BODY, "GitLab glpat": "gl" + "pat-" + BODY[:20],
    "GitLab glrt": "gl" + "rt-" + BODY[:20], "GitLab with dots": "gl" + "pat-" + BODY + ".01.0a1b2c3d4",
    "AWS AKIA": "AK" + "IA" + "Q7Z3" * 4, "AWS ASIA": "AS" + "IA" + "Q7Z3" * 4,
    **{f"Slack xox{kind}": "xo" + f"x{kind}-" + "1234567890-abcd" for kind in "abeoprs"},
    "Google key": "AI" + "za" + BODY[:35], "Google OAuth": "ya" + "29." + "a0AfH6SMB" * 3,
    "Stripe": "s" + "k_live_" + BODY, "Stripe restricted": "r" + "k_live_" + BODY, "OpenAI": "s" + "k-proj-" + BODY,
    "Anthropic": "s" + "k-ant-api03-" + BODY, "Hugging Face": "h" + "f_" + BODY[:35],
    "Bearer": "Authorization: Bear" + "er " + BODY, "JWT": "ey" + "JhbGciOiJIUzI1NiJ9" + ".ey" + "JzdWIiOiIxMjM0In0" + "." + BODY,
    "PostgreSQL": "postgres" + f"://{PERSON}@db.example.invalid/x", "SQLAlchemy": "postgresql+psycopg2" + f"://{PERSON}@db/x",
    "MongoDB": "mongodb+srv" + f"://{PERSON}@cluster.example.invalid", "Redis without a user": "redis" + "://:hunter2222@cache:6379",
    "web address": "https" + f"://{PERSON}@example.invalid/feed", "passphrase": "pass" + "phrase: " + "Tr0ub4dor-and-3",
    "secret key": "secret" + "_key = '" + "Tr0ub4dor-and-3'", "marked password": "**Pass" + "word**: `Tr0ub4dor-and-3`",
    "private key": "-----BEGIN " + "RSA PRIVATE KEY-----", "card": "4" + "1" * 15, "grouped card": " ".join(["4111", *["1" * 4] * 3]),
    "masked card": "45" + "32-xxxx-xxxx-1234",
}
# The index leaves these out as well. They stop no commit, because they hold no secret or only a test one.
ONLY_IN_THE_INDEX = {
    "Stripe test key": "s" + "k_test_" + BODY, "placeholder": "gh" + "p_" + "x" * 36, "AWS example": "AK" + "IA" + "IOSFODNN7" + "EXAMPLE",
    "code": "password = " + "read_password()", "a word for a password": "postgres" + "://user:password@localhost/db",
    "the user again": "postgres" + "://postgres:postgres@localhost:5432/test", "a variable": "https" + "://sam:${TOKEN}@example.invalid",
    "an example": "https" + "://a:b@example.invalid",
}
# A port, and an address of a person somewhere behind it. Each one was taken for a user name and a password.
PORTS = ("http://localhost:8080?email=alice@example.com", "https://api.example.com:8443?user=me@example.com",
         "https://example.com:443#sec@1", '{"url":"http://localhost:8080","email":"a@b.com"}',
         '<a href="http://localhost:8080">alice@example.com</a>', "dev,http://localhost:8080,alice@example.com",
         "[docs](http://localhost:8080),alice@example.com", "[http://localhost:8080];alice@example.com",
         "`http://localhost:8080`,alice@example.com", "{'url':'http://localhost:8080','mail':'alice@example.com'}",
         "https://example.com?next=mailto:alice@example.com", "https://example.com?at=12:3000&mail=alice@example.com")
HARMLESS = (*PORTS, "max_tokens=4096", "https://example.invalid:8443/a@b", "The bearer of good news", "asia" + "PacificSoutheast1",
            "1766534400000", "550e8400-4111-1111-1111-111111111111", "+1 415 555 0100", "task-" + "a1" * 12)


class OneListOfSecrets(Base):
    def test_the_index_and_the_outgoing_scan_agree_on_every_well_known_shape(self):
        for name, value in WELL_KNOWN.items():
            for text in (value, f"first line\nthe value is {value}\nlast line\n"):
                with self.subTest(name):
                    self.assertTrue(secrets.has_secret(text), "the index would show it")
                    self.assertTrue(outputscan.builtin_hits(text), "a commit would publish it")
        for text in HARMLESS:
            self.assertEqual((secrets.has_secret(text), outputscan.builtin_hits(text)), (False, []), text)

    def test_a_port_is_no_password_and_a_password_still_counts(self):
        real = [scheme + rest for scheme, rest in (
            ("postgres" + "://app:", "s3cr3t!@db.internal:5432/prod"), ("https" + "://user:", "token_123@api.example.com/v1"),
            ("postgres" + "://user:", "hunter2@host/db"), ("https" + "://alice:", "secret123@example.com"),
            ("http" + "://user:", "p!ss$word@127.0.0.1:8080"), ("https" + "://alice:", "12345678@example.com"))]
        real += [f'{{"url":"{real[1]}"}}', f"<{real[1]}>", f"[x]({real[1]})", f"dev,{real[1]},alice@example.com"]
        for text in (*PORTS, *real):
            self.write("ws/notes.md", f"see {text}\n")
            found = [bool(outputscan.builtin_hits(text)), secrets.has_secret(text), journal.excerpt(text, self.base) is None,
                     [item["code"] for item in context_lint.check_secrets(self.base / "ws")]]
            self.assertEqual(found, [True, True, True, ["CREDENTIAL_URI"]] if text in real else [False, False, False, []], text)

    def test_a_long_value_counts_in_both(self):
        for length in (7, 100, 399, 400, 405, 999, 1000, 1001, 5000):
            for name, sign in (("**pass" + "word**: ", ""), ("**pass" + "word**: ", '"'), ("`pass" + "word`: ", ""),
                               ("__api" + "_key__ = ", ""), ("pass" + "word=", "'"), ("client" + "_secret: ", "`")):
                for value in ("a" * length + "1", "1" * length + "a", "a" * length + ".b1c2d3e4", "Ab-" * (length // 3) + "1."):
                    text = name + sign + value + sign
                    found = bool(outputscan.builtin_hits(text)), secrets.has_secret(text)
                    if found[0] or length == 405 and value[-2:] == "a1":
                        self.assertEqual(found, (True, True), (name, sign, length, value[-9:]))

    def test_placeholders_and_test_keys_stop_no_commit(self):
        for name, value in ONLY_IN_THE_INDEX.items():
            self.assertEqual((secrets.has_secret(value), outputscan.builtin_hits(value)), (True, []), name)

    def test_the_index_leaves_out_whatever_the_outgoing_scan_refuses(self):
        pick = random.Random(26)  # the same texts in every run
        names = ("password", "PASSPHRASE", "api_key", "client-secret", "secretkey", "contrase\u00f1a", "max_token", "pwd")
        signs = ("", " ", "=", ": ", "**", "`", '"', "'", ".", "_", "-", "/", "@", "://", "\t", "\u00a0", "x", "7", "Zq", "\n")
        pieces = (*names, *signs, *WELL_KNOWN.values(), "hunter2222", "settings1.value", "1234", "4111", "****", "https", "redis")
        refused = 0
        for _ in range(20_000):
            text = "".join(pick.choice(pieces) for _ in range(pick.randint(2, 7)))
            if outputscan.builtin_hits(text):
                refused += 1
                self.assertTrue(secrets.has_secret(text), repr(text))
        self.assertGreater(refused, 5_000)

    def test_the_workspace_check_reads_the_same_list(self):
        for name in ("GitHub ghr_", "AWS ASIA", "Google OAuth", "Bearer", "JWT", "Stripe", "MongoDB"):
            self.write("ws/notes.md", f"see {WELL_KNOWN[name]}\n")
            found = context_lint.check_secrets(self.base / "ws")
            self.assertEqual([(item["level"], item["code"]) for item in found], [("WARN", "SECRET_LIKE_TOKEN")], name)
        self.write("ws/notes.md", f"see {WELL_KNOWN['web address']}\n")  # reported once, as before
        self.assertEqual([item["code"] for item in context_lint.check_secrets(self.base / "ws")], ["CREDENTIAL_URI"])

    def test_the_journal_and_the_lessons_refuse_them_too(self):
        (self.base / "home" / ".wayslate-state" / "journal").mkdir(parents=True)
        for name, value in WELL_KNOWN.items():
            self.assertIsNone(journal.excerpt(f"please look at {value}", self.base), name)
        self.assertEqual(journal.excerpt("water the roses", self.base), "water the roses")
        for name in ("GitHub ghr_", "card"):
            code, _, err = self.cli("learn", "note", "-m", f"see {WELL_KNOWN[name]}")
            self.assertEqual((code, "REJECTED" in err), (3, True), name)

    def test_ask_withholds_what_a_commit_may_not_hold(self):
        home = self.base / "home"
        for number, name in enumerate(("GitHub ghr_", "card", "passphrase", "AWS ASIA")):
            self.write(f"home/learning/applied/{number}.md", f"zebra {WELL_KNOWN[name]}\n")
        self.write("home/library.md", "zebra in the open\n")
        with store.database(home) as db, contextlib.redirect_stderr(io.StringIO()):
            report = store.update(db, store.roots(home, {}, "sam"))
            texts = [row[0] for row in db.execute("SELECT text FROM chunks")]
        self.assertEqual((texts, report["withheld_passages"]), (["zebra in the open"], 4))

    def test_a_change_of_any_rule_rebuilds_the_index(self):
        self.assertEqual(store.SCREENING, secrets.screening())
        for name in ("SECRET", "_KEY_BEGIN", "_KEY_END", "_KEY_BODY"):
            rule = getattr(secrets, name)
            with mock.patch.object(secrets, name, re.compile(rule.pattern + "|other", rule.flags)):
                self.assertNotEqual(store.SCREENING, secrets.screening(), name)
        for name in ("_CARDS", "_MASKED", "_ISSUERS"):
            with mock.patch.object(secrets.shapes, name, ()):
                self.assertNotEqual(store.SCREENING, secrets.screening(), name)

    def test_a_line_of_many_beginnings_is_read_in_time(self):
        started = time.process_time()
        for piece in ("-eyJaaaaaaaa", "postgres://", "https://a:", "Bearer ", "4111 ", "**password**: ", "**password**:", "password=",
                      "`password`:x.", "password:*", "password.a="):
            for text in (piece * (60_000 // len(piece)), piece + "a" * 60_000, piece + "*" * 15_000 + "("):
                self.assertIn(secrets.has_secret(text), (True, False))
                self.assertIsInstance(outputscan.builtin_hits(text), list)
        self.assertLess(time.process_time() - started, 60)  # it took minutes without the limits

    def test_no_source_file_holds_a_value(self):
        for path in (Path(__file__), ROOT / "tests/test_026_retrieval.py", ROOT / "tools/secret_patterns.py",
                     ROOT / "modules/knowledge/secrets.py"):
            self.assertEqual(outputscan.builtin_hits(path.read_text(encoding="utf-8")), [], path.name)


class TextFiles(Base):
    NOTE = ('---\ntitle: "Plan: \\"A\\" \\u00e9"\ndate: 2026-12-01\nurl: https://example.invalid/a#b  # a comment\n'
            "aliases: [Yard, \"Back, yard\", 'Sam''s']\ntags:\n  - garden/roses\n  # a comment\n  - needs water\ncssclasses:\n- wide\n"
            "empty:\nnested:\n  inner: 1\ntext: >-\n  one\n  two\nlong: [a,\n  b]\n# note: no\nlast: yes\n---\nBody: no\n")

    def test_scalars_lists_and_pairs(self):
        expected = {"title": 'Plan: "A" \u00e9', "date": "2026-12-01", "url": "https://example.invalid/a#b",
                    "aliases": ["Yard", "Back, yard", "Sam's"], "tags": ["garden/roses", "needs water"], "cssclasses": ["wide"],
                    "empty": "", "nested": "", "text": "one two", "long": ["a", "b"], "last": "yes"}
        for text in (self.NOTE, "\ufeff" + self.NOTE, self.NOTE.replace("\n", "\r\n")):
            data, first = text_files.split_frontmatter(text)
            self.assertEqual(data, expected)
            self.assertEqual(text.splitlines()[first], "Body: no")

    def test_a_rule_is_no_frontmatter(self):
        for text in ("", "Text\n---\na: b\n---\n", "---\nnever closed: yes\n", "--- \n"):
            self.assertEqual(text_files.split_frontmatter(text), (None, 0), text)
        self.assertEqual(text_files.parse_frontmatter("---\n---\nBody\n"), {})

    def test_lists_and_pairs_in_brackets(self):
        for text, expected in {
                "tags: [\n  a,\n  b\n]\nlast: c": {"tags": ["a", "b"], "last": "c"}, "tags: [a,\nb]": {"tags": ["a", "b"]},
                "tags:\n  # why\n  [a, b]  # those": {"tags": ["a", "b"]}, "tags: [a, # why\n  b,\n]": {"tags": ["a", "b"]},
                "related: [[Rose]]": {"related": ["Rose"]}, "tags:\n  - [a, b]\n  -\n    c\n  - #d": {"tags": ["a", "b", "c", "#d"]},
                "{\"tags\": [\"a\", \"b:c\"], 'x': y}": {"tags": ["a", "b:c"], "x": "y"},
                "{\n  \"tags\":[\n    \"a\"\n  ]\n}": {"tags": ["a"]}, "tags: #a #b": {"tags": "#a #b"},
                "tags: [\"\\xF1\", \"\\u00f1\", \"\\U000000f1\", \"\\ud83c\\udf39\"]": {"tags": [*["\u00f1"] * 3, "\U0001f339"]}}.items():
            found = text_files.read_frontmatter(f"---\n{text}\n---\nBody\n")
            self.assertEqual((found.data, found.unread), (expected, frozenset()), text)

    def test_what_could_not_be_read_is_said(self):
        for text in ("tags: [a, b", "tags: &x [a]", "tags: *x", "tags: !!str a", "<<: {tags: [a]}", "tags:\n  &x\n  - a", "  tags: [a]", "tags",
                     "tags:[a]", "- a", "? tags\n: a", "title: b\n  tags: [a]", "tags: b\ntags: a", 'tags: "b", "a"', 'tags: "a', "tags: 'a",
                     "tags: [b], [a]", "tags: [b [a]]", "tags: [b\ntitle: c]", "tags:\n    - b\n  - a", "tags:\n- b\n a: c", "{tags: [a]",
                     "{tags: [a]} b", "{? tags : [a]}", "{x: b\ntags: a}", "tags: {{x}}", 'tags: "\\q"', "tags: |x\n  a", "tags:\n  |\n  a",
                     "x: |\n    b\n  tags: a", "tags: #b\n  [a]", "tags: " + "[" * 5000):
            self.assertIn("", text_files.read_frontmatter(f"---\n{text}\n---\n").unread, text)
        for text in ("---\ntags: a\n", "\n---\ntags: a\n---\n", " ---\ntags: a\n---\n", "--- # x\ntags: a\n---\n", "+++\ntags = ['a']\n+++\n"):
            self.assertEqual(text_files.read_frontmatter(text), (None, 0, {""}), text)
        for text, key in (("tags: {a: b}", "tags"), ("tags: [a: b]", "tags"), ("tags:\n  - a: b", "tags"), ("tags:\n  - - a", "tags"),
                          ("tags:\n  a: b", "tags"), ("tags:\n  - |\n    a", "tags"), ("sam:\n  - name: b\n    role: c\ntags: [a]", "sam")):
            self.assertEqual(text_files.read_frontmatter(f"---\n{text}\n---\n").unread, {key}, text)
        for text in ("", "Text\n---\na: b\n---\n", "----\n", "# ---\n", "---\n---\n", self.NOTE.replace("nested:\n  inner: 1\n", "")):
            self.assertEqual(text_files.read_frontmatter(text).unread, set(), text)

    def test_a_list_can_be_written_in_three_ways(self):
        for value in ("garden, notes", ["garden", "notes"], ["garden", "", "notes"]):
            self.assertEqual(text_files.as_list(value), ["garden", "notes"])
        self.assertEqual((text_files.as_list(None), text_files.as_list("")), ([], []))

    def test_the_mark_goes_and_the_line_ends_stay(self):
        self.assertEqual(text_files.read_utf8_bom_safe(self.write("a.md", BOM + "\u00e9\r\n".encode())), "\u00e9\r\n")
        with self.assertRaises(UnicodeDecodeError):
            text_files.read_utf8_bom_safe(self.write("b.md", b"\xff\xfe"))

    def test_fleet_reads_a_registry_with_a_byte_order_mark(self):
        text = ('git_root = "repos"\n[[project]]\nid = "item"\nlabel = "Item"\ngroup = "g"\nstatus = "active"\npath = "item"\n'
                'truth = "ref"\nentry = "START.md"\n')
        self.assertEqual([row["id"] for row in fleet_dashboard.load_registry(self.write("projects.toml", BOM + text.encode()))[1]],
                         ["item"])


class CleanGit(Base):
    def setUp(self):
        super().setUp()
        self.mine, self.other = self.repository("mine"), self.repository("other")
        self.git("commit", "-q", "--allow-empty", "-m", "second", at=self.other)
        self.leak = {"GIT_DIR": str(self.other / ".git"), "GIT_WORK_TREE": str(self.other)}  # what a hook of `other` exports

    def test_a_receipt_names_the_repository_that_was_asked_for(self):
        head = self.git("rev-parse", "HEAD", at=self.mine)
        with mock.patch.dict(os.environ, self.leak):
            request = receipts.intent(self.mine, "edit", ["mine.txt"])
            self.assertEqual(request[:3], [str(self.mine), "main", head])
            self.assertNotEqual(receipts.intent(self.other, "edit", ["other.txt"])[2], head)

    def test_the_scan_reads_the_repository_that_was_asked_for(self):
        (self.mine / "new.txt").write_text(WELL_KNOWN["GitHub ghr_"] + "\n", encoding="utf-8")
        self.git("add", ".", at=self.mine)
        with mock.patch.dict(os.environ, self.leak):
            code, _, err = self.cli("rules", "scan-output", "--staged", "--repo", str(self.mine))
        self.assertEqual((code, "new.txt:1" in err), (1, True), err)

    def test_what_is_committed_counts_and_not_the_usual_index(self):
        # `git commit FILE` prepares its own index and names it in this variable.
        (self.mine / "part.txt").write_text(WELL_KNOWN["GitHub ghr_"] + "\n", encoding="utf-8")
        own = {"GIT_INDEX_FILE": str(self.base / "next-index")}
        self.enterContext(contextlib.chdir(self.mine))  # where Git runs its hooks
        self.git("read-tree", "HEAD", at=self.mine, env=own)
        self.git("add", "part.txt", at=self.mine, env=own)
        tree = self.git("write-tree", at=self.mine, env=own)
        self.assertEqual(self.cli("rules", "scan-output", "--staged", "--repo", str(self.mine))[0], 0)
        with mock.patch.dict(os.environ, own):
            self.assertEqual(self.cli("rules", "scan-output", "--staged", "--repo", str(self.mine))[0], 1)
            self.assertEqual(receipts.intent(self.mine, "commit", [])[4], tree)
        self.assertNotEqual(receipts.intent(self.mine, "commit", [])[4], tree)


    def test_the_index_of_a_hook_is_not_read_for_another_worktree(self):
        linked = self.base / "linked"
        self.git("worktree", "add", "-q", "-b", "side", str(linked), at=self.mine)
        folders = {self.mine: self.mine / ".git", linked: self.mine / ".git" / "worktrees" / "linked"}
        for here, there in ((self.mine, linked), (linked, self.mine)):
            (there / "new.txt").write_text(WELL_KNOWN["GitHub ghr_"] + "\n", encoding="utf-8")
            self.git("add", ".", at=there)
            index = str(folders[here] / "index")
            # A hook of the main worktree gets a relative path and no GIT_DIR. One of a linked worktree gets both, in full.
            hooks_of = [{"GIT_DIR": str(folders[here]), "GIT_INDEX_FILE": index}]
            hooks_of += [{"GIT_INDEX_FILE": index}, {"GIT_INDEX_FILE": ".git/index"}] if here == self.mine else []
            for exported in hooks_of:
                with contextlib.chdir(here), mock.patch.dict(os.environ, exported):
                    self.assertEqual(self.cli("rules", "scan-output", "--staged")[0], 0, exported)
                    code, _, err = self.cli("rules", "scan-output", "--staged", "--repo", str(there))
                    self.assertEqual((code, "new.txt:1" in err), (1, True), (exported, err))
                    self.assertEqual(receipts.intent(there, "commit", [])[4], self.git("write-tree", at=there, env={
                        "GIT_DIR": str(folders[there]), "GIT_INDEX_FILE": str(folders[there] / "index")}))
            self.git("reset", "-q", "--hard", at=there)

    def test_a_bare_repository_with_a_work_tree_elsewhere(self):
        bare, account = self.base / "dot.git", self.base / "account"
        account.mkdir()
        self.git("init", "-q", "--bare", str(bare), at=self.base)
        (account / "rc.txt").write_text(WELL_KNOWN["GitHub ghr_"] + "\n", encoding="utf-8")
        exported = {"GIT_DIR": str(bare), "GIT_WORK_TREE": str(account)}
        self.git("add", "rc.txt", at=account, env=exported)
        with contextlib.chdir(account), mock.patch.dict(os.environ, {**exported, "GIT_INDEX_FILE": str(bare / "index")}):
            self.assertEqual(self.cli("rules", "scan-output", "--staged")[0], 2)  # it says so, and never passes as clean
            code, _, err = self.cli("rules", "scan-output", "--staged", "--repo", str(bare))
        self.assertEqual((code, "rc.txt:1" in err), (1, True), err)


class OneTableOfClients(Base):
    ALL = {"claude", "codex", "gemini-cli", "antigravity", "cursor", "windsurf", "opencode", "copilot", "claude-desktop",
           "vscode", "zed"}
    ONLY_RULES = {"amp", "cline", "continue", "crush", "devin", "factory", "goose", "junie", "kilo", "kiro", "pi", "qwen", "roo", "warp"}

    def install(self, client, *extra):
        return self.cli("mcp", "--install", client, *extra)

    def test_every_table_uses_the_same_names(self):
        self.assertEqual(set(hook_clients.INSTALLED), self.ALL | self.ONLY_RULES)
        self.assertEqual(set(hook_clients.MCP), self.ALL)
        for table in (hook_clients.PROFILES, hook_clients.CLIENTS, hook_clients.EXTRA_ADAPTER_FILES, hook_clients.CORE_ADAPTER_CLIENTS,
                      hook_clients.ALIASES.values(), {hook_clients.canonical(name) for name in goal.DECISIONS}):
            self.assertLessEqual(set(table), self.ALL | self.ONLY_RULES)
        self.assertFalse(set(hook_clients.ALIASES) & self.ALL)
        self.assertEqual(mcp_server.MCP_CLIENTS, ("claude-desktop", "claude-code", "codex", "gemini-cli", "antigravity", "cursor",
                                                  "windsurf", "vscode", "copilot", "opencode", "zed"))

    def test_both_names_of_a_client_work_in_every_command(self):
        (self.base / ".claude").mkdir()
        for name in ("claude", "claude-code"):
            code, out, err = self.cli("hooks", "install", "--client", name, "--only", "prompt-cards", "--dry-run")
            self.assertEqual((code, "settings.json" in out), (0, True), err)
            self.assertIn("claude: not-installed", self.cli("hooks", "status", "--client", name)[1])
            code, out, _ = self.install(name, "--dry-run")
            self.assertEqual((code, str(self.base / ".claude.json") in out), (0, True))
            self.assertEqual(self.cli("sync", "--only", name, "--dry-run")[0], 0)
        self.assertEqual(self.cli("hooks", "install", "--client", "claud", "--dry-run")[0], 2)
        self.assertEqual(self.install("claud", "--dry-run")[0], 2)

    def test_the_settings_of_a_client_can_use_either_name(self):
        (self.base / ".claude").mkdir()
        resolve = lambda overrides, **options: common.resolve_providers(self.base / "home", overrides, **options)  # noqa: E731
        self.assertNotIn("claude", resolve({"claude-code": {"enabled": False}}))
        self.assertIn("claude", resolve({"claude-code": {"enabled": False}, "claude": {"enabled": True}}))  # its own name wins
        custom = resolve({"claude-code": {"skills_dir": str(self.base / "mine")}})  # it was a client of its own, and stays one
        self.assertEqual((custom["claude-code"].skills_dir, custom["claude"].skills_dir),
                         (self.base / "mine", self.base / ".claude" / "skills"))
        self.write("home/config/providers.toml", "[providers.claude-code]\nenabled = false\n")
        self.assertTrue(common.provider_disabled("claude"))
        self.assertTrue(common.provider_disabled("claude-code"))

    def test_the_home_of_gemini_cli_moves_hooks_skills_rules_and_the_server(self):
        chosen = self.base / "gemini home"
        (chosen / ".gemini").mkdir(parents=True)
        (self.base / ".gemini" / "config").mkdir(parents=True)  # Antigravity, which does not read the variable
        with mock.patch.dict(os.environ, GEMINI_CLI_HOME=str(chosen)):
            profile = common.resolve_providers(self.base / "home", {})
            self.assertEqual((profile["gemini-cli"].skills_dir, profile["gemini-cli"].rules_file),
                             (chosen / ".gemini/skills", chosen / ".gemini/GEMINI.md"))
            self.assertEqual(profile["antigravity"].rules_file, self.base / ".gemini/GEMINI.md")
            self.assertEqual(hooks.client_path("gemini-cli"), chosen / ".gemini/settings.json")
            self.assertEqual(self.install("gemini-cli")[0], 0)
            self.assertIn("wayslate", json.loads((chosen / ".gemini/settings.json").read_text(encoding="utf-8"))["mcpServers"])
            self.assertEqual(mcp_server._client_config_spec("antigravity")[0], self.base / ".gemini/config/mcp_config.json")
        self.assertNotIn("gemini-cli", common.installed_clients())
        self.assertEqual(hooks.client_path("gemini-cli"), self.base / ".gemini/settings.json")

    def test_opencode_gets_its_server_where_it_gets_its_skills(self):
        config = self.base / "xdg"
        (config / "opencode").mkdir(parents=True)
        self.assertEqual(self.install("opencode")[0], 0)  # as an older release did, whatever the variable said
        former = self.base / ".config" / "opencode" / "opencode.json"
        self.assertIn("wayslate", json.loads(former.read_text(encoding="utf-8"))["mcp"])
        with mock.patch.dict(os.environ, XDG_CONFIG_HOME=str(config)):
            code, _, err = self.install("opencode")
            self.assertEqual(code, 0)
            self.assertIn("wayslate", json.loads((config / "opencode/opencode.json").read_text(encoding="utf-8"))["mcp"])
            self.assertEqual(common.resolve_providers(self.base / "home", {})["opencode"].skills_dir, config / "opencode/skills")
            self.assertIn(f'mcp --uninstall opencode --config-path "{former}"', err)
            self.assertEqual(self.cli("mcp", "--uninstall", "opencode", "--config-path", str(former))[0], 0)
            self.assertEqual(self.install("opencode")[2], "")

    def test_every_client_is_found(self):
        self.assertEqual(common.installed_clients(), set())
        with mock.patch.object(sys, "platform", "linux"), mock.patch.dict(os.environ, APPDATA=str(self.base / ".config")):
            for folder in (".claude", ".codex", ".gemini/tmp", ".gemini/config", ".cursor", ".codeium/windsurf", ".config/opencode",
                           ".copilot", ".config/Claude", ".config/Code/User", ".config/zed"):
                (self.base / folder).mkdir(parents=True)
            self.assertEqual(common.installed_clients(), self.ALL)
            for folder in (".config/amp", ".cline", ".continue", ".config/crush", ".devin", ".factory", ".junie",
                           ".config/Block/goose/config" if os.name == "nt" else ".config/goose", ".config/kilo", ".kiro", ".pi/agent", ".qwen", ".roo", ".warp"):
                (self.base / folder).mkdir(parents=True)
            self.assertEqual(common.installed_clients(), self.ALL | self.ONLY_RULES)
            self.assertEqual(set(common.resolve_providers(self.base / "home", {})), set(hook_clients.PROFILES))

    def test_a_misspelled_adapter_is_an_error_and_writes_nothing(self):
        init = ("init", str(self.base / "ws"), "--name", "Garden", "--owner", "Sam")
        code, _, err = self.cli(*init, "--adapters", "copilt,cursor")
        self.assertEqual((code, "unknown adapter: copilt" in err), (1, True), err)
        self.assertFalse((self.base / "ws").exists())
        with self.assertRaisesRegex(ValueError, "Choose from all, core, copilot, cursor, windsurf"):
            init_project.extra_adapters("vim")
        for spec, extra in (("", []), ("core", []), ("Cursor, copilot,", ["copilot", "cursor"]), ("claude-code,windsurf", ["windsurf"]),
                            ("all", ["copilot", "cursor", "windsurf"])):
            self.assertEqual(init_project.extra_adapters(spec), extra, spec)
        self.assertEqual(self.cli(*init, "--adapters", "core,cursor")[0], 0)
        self.assertTrue((self.base / "ws/.cursor/rules/wayslate.mdc").is_file())
        self.assertFalse((self.base / "ws/.github").exists())


class AMovedHome(Base):
    def setUp(self):
        super().setUp()
        self.product, self.moved = self.repository("product"), self.base / "moved home"
        for name in ("root", "state"):
            (self.base / name).mkdir()
        self.write("moved home/rules/controls.toml", f"[controls]\nprotect_repos = [{json.dumps(self.product.as_posix())}]\n")
        self.write("moved home/rules/cards.toml", '[[card]]\nid = "k"\ntopics = ["garden"]\ntext = "Water the roses"\n')
        del os.environ["WAYSLATE_HOME"]  # the client did not pass it on

    def hook(self, name, event, *argv):
        env = {**os.environ, "PYTHONPATH": str(ROOT / "tools")}
        return subprocess.run([sys.executable, "-B", "-m", "wayslate", "hooks", "run", name, *argv], input=json.dumps(event),
                              capture_output=True, text=True, encoding="utf-8", env=env, cwd=self.base / "root", timeout=60)

    def guard(self, *argv):
        event = {"tool_name": "Write", "tool_input": {"file_path": str(self.product / "a.txt")}, "cwd": str(self.base / "root")}
        return self.hook("tool-guard", event, "--root", str(self.base / "root"), "--state", str(self.base / "state"), *argv)

    def test_the_guard_protects_the_repositories_of_the_home_that_it_was_given(self):
        self.assertEqual(self.guard().returncode, 0)  # the usual home protects nothing
        refused = self.guard("--home", str(self.moved))
        self.assertEqual((refused.returncode, "Protected repository" in refused.stderr), (2, True), refused.stderr)

    def test_a_home_that_is_gone_stops_the_guard_and_no_prompt(self):
        gone = ("--home", str(self.base / "gone"))
        refused = self.guard(*gone)
        self.assertEqual((refused.returncode, "There is no Wayslate home" in refused.stderr), (2, True), refused.stderr)
        shown = self.hook("prompt-cards", {"prompt": "hello"}, *gone)
        self.assertEqual((shown.returncode, "There is no Wayslate home" in shown.stderr), (0, True), shown.stderr)
        self.assertEqual(self.guard("--home", "").returncode, 2)

    def test_every_hook_takes_it_and_the_option_wins(self):
        os.environ["WAYSLATE_HOME"] = str(self.base / "another")
        self.assertIn("Water the roses", self.hook("prompt-cards", {"prompt": "the garden"}, "--home", str(self.moved)).stdout)
        for name in hooks.DEFINITIONS:
            self.assertIn("--home", self.hook(name, {}, "--help").stdout, name)

    def test_a_command_with_and_without_it_is_known(self):
        options = {"root": self.base / "root", "state": self.base / "state"}
        for home in (None, self.moved):
            for name in hooks.DEFINITIONS:
                command = hooks.command_for(name, {**options, "home": home}, ["wayslate"], hook_clients.CLIENTS["gemini-cli"])
                self.assertEqual((hooks.owner(command), "--home" in command), (name, home is not None))


class OneListOfWhatShips(Base):
    def test_the_archive_holds_the_list_and_nothing_else(self):
        with zipfile.ZipFile(build_zipapp.build_zipapp(self.base / "wayslate.pyz")) as app:
            names = {name for name in app.namelist() if not name.endswith("/")}
        self.assertEqual(names, {*packaging.archive_files(ROOT), "__main__.py", "modules/__init__.py"})
        self.assertIn("secret_patterns.py", names)

    def test_the_wheel_leaves_out_what_only_the_repository_needs(self):
        files = packaging.wheel_files(ROOT)
        for name in ("wayslate/hook_clients.py", "share/wayslate/tools/secret_patterns.py", "share/wayslate/modules/knowledge/secrets.py",
                     "share/wayslate/core/CORE_RULES.md"):
            self.assertIn(name, files)
        self.assertEqual([name for name in files if name.endswith(("build_zipapp.py", "/packaging.py", ".pyc"))
                          or "/tests/test_" in name or release_audit.is_forbidden_packaged_path(name)], [])

    def test_what_left_in_0_27_is_in_no_package(self):
        shipped = "\n".join([*packaging.wheel_files(ROOT), *packaging.archive_files(ROOT), *packaging.source_files(ROOT)])
        for name in ("framework_setup", "workspace_mapper", "seat_state", "local_state", "capability_action", "phase_context_plan",
                     "context_budget_probe", "EVOLUTION.md", "storage_connector_drivers"):
            self.assertNotIn(name, shipped)
        self.assertIn("storage_connector.py", shipped)  # the check of a manifest stays, for doctor
        # A script that still calls the old command must not take silence for an approval.
        old = subprocess.run([sys.executable, "-B", str(ROOT / "tools/storage_connector.py"), "approve", "manifest.json", "p", "doc.md"],
                             capture_output=True, text=True, cwd=self.base)
        self.assertEqual((old.returncode, "examples/storage-connector/" in old.stderr), (1, True), old.stderr)

    def test_the_audit_names_a_file_that_is_extra_or_missing(self):
        listed = packaging.wheel_files(ROOT)
        for change, said in ((lambda files: files | {"wayslate/stray.py"}, "does not list: wayslate/stray.py"),
                             (lambda files: files - {"wayslate/hooks.py"}, "lacks files that tools/packaging.py lists: wayslate/hooks.py")):
            with zipfile.ZipFile(self.base / "wayslate-1.0-py3-none-any.whl", "w") as wheel:
                for name in change(listed):
                    wheel.writestr(f"wayslate-1.0.data/data/{name}" if name.startswith("share/") else name, "")
                wheel.writestr("wayslate-1.0.dist-info/METADATA", "")
            errors = release_audit.inspect_dist_archives(self.base, ROOT)["errors"]
            self.assertTrue(any(said in error for error in errors), errors)
        app = cached_zipapp(self.base / "wayslate.pyz")
        with zipfile.ZipFile(app, "a") as archive:
            archive.writestr("stray.py", "")
        with mock.patch.object(release_audit, "build_dist_archives", return_value=("SKIPPED", "")):
            errors = release_audit.check_packaging_leaks(ROOT, zipapp_path=app)["errors"]
        self.assertEqual(errors, ["wayslate.pyz holds files that tools/packaging.py does not list: stray.py"])

    def test_the_file_never_stands_in_for_the_library_of_the_same_name(self):
        # setuptools imports `packaging`, and tools/ comes first on the path of the audit and of these tests.
        self.write("library/packaging/__init__.py", "")
        self.write("library/packaging/version.py", "NAME = 'the library'\n")
        run = lambda *folders: subprocess.run(  # noqa: E731
            [sys.executable, "-B", "-S", "-c", "import sys; sys.path[:0] = sys.argv[1:]; import packaging.version as v; print(v.NAME)",
             str(ROOT / "tools"), *folders], capture_output=True, text=True, cwd=self.base)
        self.assertEqual(run(str(self.base / "library")).stdout.strip(), "the library")
        self.assertIn("No module named 'packaging'", run().stderr)


class SmallFixes(Base):
    def test_a_wrong_type_in_humans_toml_is_explained(self):
        for text, said in (('default = "es"\n', "[default] must be a table"), ("[default]\nlanguage = 5\n", "must be a text"),
                           ('[humans.sam]\nlanguage = ["es"]\n', "the language of [humans.sam]"), ('humans = "sam"\n', "[humans] must be a table")):
            self.write("home/config/humans.toml", text)
            code, _, err = self.cli("lang")
            self.assertEqual((code, said in err), (1, True), err)
        self.write("home/config/humans.toml", '[default]\nlanguage = "es"\n[humans.sam]\nname = "Sam"\n')
        self.assertEqual(self.cli("lang")[1:], ("es\n", ""))

    def test_an_id_is_compared_inside_its_own_table(self):
        def found():
            return [item["id"] for item in context_doctor.diagnose(self.base / "ws") if item["id"] == "DUPLICATE_ID"]

        tables = '[[projects]]\nid = "garden"\n[[sources]]\nid = "garden"\n[[specialists]]\nid = "garden"\n'
        self.write("ws/CONTEXT.toml", tables)
        self.assertEqual(found(), [])
        for table in ("projects", "sources", "specialists"):
            self.write("ws/CONTEXT.toml", tables + f'[[{table}]]\nid = "Garden"\n')
            self.assertEqual(found(), ["DUPLICATE_ID"], table)

    def test_a_failure_class_of_the_wrong_type_is_an_error_and_no_traceback(self):
        for value in ([], {}, 5, None):
            result = handoff_preflight.preflight_handoff({"version": 1, "failure_class": value, "expected_return_contract": {"format": value}},
                                                         blocker_packet={"failure_class": value})
            self.assertFalse(result["ok"])
            self.assertIn(f"INVALID_FAILURE_CLASS:{value!r}", result["errors"])
            self.assertIn(f"BLOCKER:INVALID_FAILURE_CLASS:{value!r}", result["errors"])
        self.assertFalse(handoff_preflight.preflight_handoff({}, blocker_packet=["no packet"])["ok"])
        path = self.write("handoff.json", '{"version": 1, "failure_class": []}')
        code, _, err = self.cli("handoff-check", str(path))
        self.assertEqual((code, "INVALID_FAILURE_CLASS:[]" in err), (1, True), err)

    def test_one_malformed_case_fails_alone(self):
        good = next(iter(sorted((ROOT / "tests" / "replay_fixtures").glob("*.json"))))
        case = json.loads(good.read_text(encoding="utf-8"))
        self.write("cases/1-good.json", good.read_bytes())
        self.write("cases/2-type.json", json.dumps({**case, "input_contract": {"evaluator": [], "payload": {}}}))
        self.write("cases/3-empty.json", json.dumps({**case, "input_contract": {**case["input_contract"], "payload": {}}}))
        self.write("cases/4-list.json", "[]")
        self.write("cases/5-bytes.json", b"\xff\xfe")
        self.write("cases/6-good.json", good.read_bytes())
        report = replay_harness.run_replay_suite(self.base / "cases")
        self.assertEqual((report["ok"], report["total"], report["passed"], report["failed"]), (False, 6, 2, 4))
        self.assertTrue(report["results"][1]["errors"][0].startswith("MALFORMED_CASE:TypeError"), report["results"][1])
        code, out, err = self.cli("replay", str(self.base / "cases"))
        self.assertEqual((code, "2/6" in out, err.count("MALFORMED_CASE")), (1, True, 2), err)

    def answer(self, data):
        return mock.patch("urllib.request.urlopen", side_effect=lambda *_, **__: io.BytesIO(data))

    def test_a_long_release_answer_is_read_and_a_cut_one_is_reported(self):
        release = {"tag_name": "v99.0.0", "draft": False, "prerelease": False, "published_at": "2026-12-01T00:00:00Z"}
        self.write("ws/CONTEXT.toml", f'[framework]\nname = "wayslate"\nversion = "{common_version()}"\n')
        with self.answer(json.dumps({"body": "x" * 200_000, **release}).encode()):
            self.assertEqual(rollout_upgrade.fetch_upstream_version(), "99.0.0")
        for data, said in ((json.dumps({"body": "x" * 300_000, **release}).encode(), "larger than 256 KiB"), (b'{"tag_name": "v99', "not valid JSON")):
            with self.answer(data):
                info = rollout_upgrade.check_workspace_update(self.base / "ws", kit_root=ROOT, online=True)
                code, out, err = self.cli("rollout", "--check-update", str(self.base / "ws"), "--online")
            self.assertEqual((info["update_available"], said in info["warning"]), (False, True), info)
            self.assertEqual((code, "UP_TO_DATE" in out, said in err), (0, True, True), err)
        with mock.patch("urllib.request.urlopen", side_effect=OSError):  # no network stays quiet
            self.assertNotIn("warning", rollout_upgrade.check_workspace_update(self.base / "ws", kit_root=ROOT, online=True))

    def test_an_unfinished_search_does_not_call_a_name_free(self):
        path = ROOT / "modules/skills-learning/skills/deep-research/scripts/check_name.py"
        spec = importlib.util.spec_from_file_location("check_name", path)
        check_name = importlib.util.module_from_spec(spec)
        with mock.patch.dict(sys.modules, check_name=check_name):  # its dataclass looks itself up there
            spec.loader.exec_module(check_name)
        for answer, status in (({"total_count": 0, "incomplete_results": True, "items": []}, "UNCHECKED"),
                               ({"total_count": 0, "incomplete_results": False, "items": []}, "FREE"),
                               ({"total_count": 1, "incomplete_results": True, "items": [{"full_name": "a/b"}]}, "HIT")):
            with mock.patch.object(check_name, "_http_json", return_value=(200, answer, "")):
                self.assertEqual(check_name._check_github_repos("garden").status, status)

    def test_a_branch_that_sort_or_format_creates_is_checked(self):
        policy = commit_format.load(self.write("policy.toml", BRANCHES))

        def problem(command):
            with mock.patch.object(agent_guard, "_POLICY", policy):
                return agent_guard._format_problem(command.split(" "))

        for command in ("git branch --sort=refname Bad-Name", "git branch --format=%(refname) Bad-Name", "git branch --sort refname Bad-Name",
                        "git branch --format %(refname) --sort=refname Bad-Name main", "git branch Bad-Name"):
            self.assertTrue(problem(command), command)
        for command in ("git branch --sort refname", "git branch --sort=refname", "git branch --format %(refname) --sort refname",
                        "git branch --sort refname --list Bad*", "git branch -r --sort refname Bad*", "git branch -a --format %(refname) Bad*",
                        "git branch --sort=refname fix/a-name", "git branch --contains HEAD"):
            self.assertIsNone(problem(command), command)


BRANCHES = """[commit_format]
commit = "{type}: {summary}"
branch = "{type}/{summary}"
[commit_format.fields]
type = { one_of = ["feat", "fix"] }
summary = { kind = "text" }
"""


def common_version():
    return tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]


if __name__ == "__main__":
    unittest.main()
