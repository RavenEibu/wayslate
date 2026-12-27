"""The shared base of 0.26: one list of secrets, one table of clients, one list of what ships, and the small fixes with them."""
import contextlib
import io
import os
from pathlib import Path
import random
import re
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build_zipapp  # noqa: E402
import context_lint  # noqa: E402
import fleet_dashboard  # noqa: E402
import text_files  # noqa: E402
from modules.knowledge import secrets, store  # noqa: E402
from tools import packaging  # noqa: E402
from tools.dev import release_audit  # noqa: E402
from tools.wayslate import hook_clients, hooks, journal, outputscan, receipts  # noqa: E402
from tools.wayslate.__main__ import main  # noqa: E402

BOM = b"\xef\xbb\xbf"


class Base(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.env = {"PATH": os.environ["PATH"], "HOME": str(self.base), "USERPROFILE": str(self.base),
                    "WAYSLATE_HOME": str(self.base / "home"), "WAYSLATE_HUMAN": "sam", "GIT_CONFIG_GLOBAL": os.devnull,
                    "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""), "PYTHONUTF8": "1"}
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
HARMLESS = ("max_tokens=4096", "https://example.invalid:8443/a@b", "The bearer of good news", "asia" + "PacificSoutheast1",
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
        started = time.monotonic()
        for piece in ("-eyJaaaaaaaa", "postgres://", "https://a:", "Bearer ", "4111 ", "**password**: "):
            self.assertIn(secrets.has_secret(piece * (60_000 // len(piece))), (True, False))
        self.assertLess(time.monotonic() - started, 20)  # it took minutes without the limits

    def test_no_source_file_holds_a_value(self):
        for path in (Path(__file__), ROOT / "tools/secret_patterns.py", ROOT / "modules/knowledge/secrets.py"):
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
        self.git("read-tree", "HEAD", at=self.mine, env=own)
        self.git("add", "part.txt", at=self.mine, env=own)
        tree = self.git("write-tree", at=self.mine, env=own)
        self.assertEqual(self.cli("rules", "scan-output", "--staged", "--repo", str(self.mine))[0], 0)
        with mock.patch.dict(os.environ, own):
            self.assertEqual(self.cli("rules", "scan-output", "--staged", "--repo", str(self.mine))[0], 1)
            self.assertEqual(receipts.intent(self.mine, "commit", [])[4], tree)
        self.assertNotEqual(receipts.intent(self.mine, "commit", [])[4], tree)


class OneListOfWhatShips(Base):
    def test_the_archive_holds_the_list_and_nothing_else(self):
        with zipfile.ZipFile(build_zipapp.build_zipapp(self.base / "wayslate.pyz")) as app:
            names = {name for name in app.namelist() if not name.endswith("/")}
        self.assertEqual(names, {*packaging.archive_files(ROOT), "__main__.py", "modules/__init__.py"})
        self.assertIn("secret_patterns.py", names)
        self.assertIn("init/framework_setup.py", names)

    def test_the_wheel_leaves_out_what_only_the_repository_needs(self):
        files = packaging.wheel_files(ROOT)
        for name in ("wayslate/hook_clients.py", "share/wayslate/tools/secret_patterns.py", "share/wayslate/modules/knowledge/secrets.py",
                     "share/wayslate/core/CORE_RULES.md"):
            self.assertIn(name, files)
        self.assertEqual([name for name in files if "/init/" in name or name.endswith(("build_zipapp.py", "/packaging.py", ".pyc"))
                          or "/tests/test_" in name or release_audit.is_forbidden_packaged_path(name)], [])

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
        app = build_zipapp.build_zipapp(self.base / "wayslate.pyz")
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


if __name__ == "__main__":
    unittest.main()
