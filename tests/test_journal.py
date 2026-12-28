"""The optional journal: a note before and after each turn, for picking up work that was cut off."""
from concurrent.futures import ThreadPoolExecutor
import contextlib
from datetime import datetime, timedelta, timezone
import errno
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

from tests._env import cached_zipapp, isolated_env

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from tools.wayslate import hooks, journal  # noqa: E402
from tools.wayslate.__main__ import main  # noqa: E402

# Built from parts, so that the scan of this repository does not stop here.
SECRETS = {"a token late in a long prompt": "word " * 80 + "ghp_" + "A1b2" * 9, "a password": "password = " + "Tr0ub4dor" + "&3x",
           "a password after a line break": "password =\n" + "Tr0ub4dor" + "&3x", "a key": "-----BEGIN RSA PRIVATE " + "KEY-----\nMIIE",
           "a card": "pay with 4111 " + "1111 1111 1111"}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name).resolve()
        self.env = isolated_env(self.base)
        self.home, self.ws = Path(self.env["WAYSLATE_HOME"]), self.base / "ws"
        (self.home / "rules").mkdir(parents=True)
        self.ws.mkdir()
        for name, text in (("CONTEXT.toml", ""), ("AI_BOOTSTRAP.md", "# b\n"), ("CONTEXT.md", "Goal: water the beds.\n")):
            (self.ws / name).write_text(text, encoding="utf-8")
        for argv in (("init", "-q", "-b", "main"), ("add", "."), ("commit", "-qm", "seed")):
            subprocess.run(["git", "-C", str(self.ws), *argv], check=True, env=self.env)
        self.folder = self.home / ".wayslate-state" / "journal"

    def cli(self, *argv, stdin="", answer=None, cwd=None):
        """Run a command in this process: (exit code, output, errors). `answer` is typed at a terminal."""
        out, err, before = io.StringIO(), io.StringIO(), os.getcwd()
        source = io.TextIOWrapper(io.BytesIO(stdin if isinstance(stdin, bytes) else stdin.encode("utf-8")), encoding="utf-8")
        if answer is not None:
            source.isatty = lambda: True
        os.chdir(cwd or self.ws)
        try:
            with mock.patch.dict(os.environ, self.env, clear=True), mock.patch.object(sys, "argv", ["wayslate", *argv]), \
                    mock.patch.object(sys, "stdin", source), mock.patch("builtins.input", side_effect=[answer]), \
                    contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = main()
        finally:
            os.chdir(before)
        return code, out.getvalue(), err.getvalue()

    def on(self, *extra):
        self.assertEqual(self.cli("journal", "on", "--yes", *extra)[0], 0)

    def prompt(self, text, session="s1", cwd=None):
        event = json.dumps({"session_id": session, "cwd": str(cwd or self.ws), "prompt": text})
        return self.cli("hooks", "run", "prompt-cards", stdin=event)

    def stop(self, text, session="s1", cwd=None, turn="t"):
        event = json.dumps({"session_id": session, "turn_id": turn, "cwd": str(cwd or self.ws), "last_assistant_message": text})
        return self.cli("hooks", "run", "draft-review", "--format", "claude", "--mode", "block", stdin=event)

    def rows(self, session="s1"):
        path = self.folder / f"{journal._key(session)}.jsonl"
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []

    def start(self):
        return self.cli("rules", "reload", "--limit", "9000")[1]


class Switch(Base):
    def test_it_is_off_until_a_person_agrees_to_what_it_keeps(self):
        self.assertEqual(self.prompt("hello"), (0, "", ""))
        self.assertEqual(self.cli("journal", "status")[:2], (0, journal.OFF + "\n"))
        self.assertEqual(self.cli("journal")[:2], (0, journal.OFF + "\n"))
        self.assertEqual(self.cli("journal", "add", "x"), (1, "", journal.OFF + "\n"))
        code, out, err = self.cli("journal", "on")  # no terminal, and nobody agreed
        self.assertEqual(code, 1)
        self.assertIn("pass --yes once they agree: Turn the journal on?", err)
        for words in ("first 240 characters", "left out whole", "14 days", "also a cloud one", "--no-text"):
            self.assertIn(words, out)
        self.assertEqual(self.cli("journal", "on", answer="n")[0], 2)
        self.assertFalse(self.folder.exists())
        self.assertEqual(self.cli("journal", "on", answer="y")[0], 0)
        self.assertTrue(self.folder.is_dir())

    def test_off_asks_and_deletes_the_notes(self):
        self.on()
        self.prompt("draw a map")
        self.assertEqual(self.cli("journal", "off", answer="n")[0], 2)
        self.assertEqual(len(self.rows()), 1)
        self.assertEqual(self.cli("journal", "off", "--yes")[0], 0)
        self.assertFalse(self.folder.exists())
        self.assertEqual(self.cli("journal", "off")[0], 0)  # already off: nothing to ask

    def test_status_says_what_it_keeps_and_whether_a_client_writes_to_it(self):
        self.on()
        out = self.cli("journal", "status")[1]
        self.assertIn("The journal is on. It keeps short excerpts of requests and replies.", out)
        self.assertIn("No client writes to it yet", out)
        config = self.base / "settings.json"
        self.assertEqual(self.cli("hooks", "install", "--client", "claude", "--config", str(config), "--yes")[0], 0)
        self.assertNotIn("No client writes", self.cli("journal", "status")[1])
        self.on("--no-text")
        self.assertIn("It keeps times and branches, and no text.", self.cli("journal", "status")[1])

    @unittest.skipUnless(os.name == "posix", "POSIX permissions")
    def test_only_the_owner_can_read_it(self):
        self.on()
        self.prompt("hello")
        self.assertEqual(stat.S_IMODE(self.folder.stat().st_mode), 0o700)
        self.assertEqual([stat.S_IMODE(path.stat().st_mode) for path in self.folder.glob("*.jsonl")], [0o600])
        self.assertEqual(stat.S_IMODE((self.folder.parent / "journal.lock").stat().st_mode), 0o600)


class Turns(Base):
    def setUp(self):
        super().setUp()
        self.on()

    def test_a_turn_is_noted_before_the_model_starts_and_when_it_ends(self):
        self.assertEqual(self.prompt("Rename the budget\n sheet"), (0, "", ""))  # nothing for the model to read
        opened = self.rows()[-1]
        self.assertEqual((opened["s"], opened["text"], opened["ws"]), ("IN_PROGRESS", "Rename the budget sheet", str(self.ws)))
        self.assertRegex(opened["at"], r"^main@[0-9a-f]{7,}$")
        self.assertEqual(self.stop("Renamed 3 sheets. " + "x" * 400), (0, "", ""))
        closed = self.rows()[-1]
        self.assertEqual((closed["s"], len(closed["text"])), ("DONE", 240))
        out = self.cli("journal")[1]
        self.assertTrue(out.startswith("JOURNAL != CONTEXT. JOURNAL != ACCEPTED_DECISION."))
        self.assertIn(f"IN_PROGRESS {opened['t']} {opened['at']}  Rename the budget sheet\n", out)
        self.assertEqual(subprocess.run(["git", "-C", str(self.ws), "status", "--porcelain"], capture_output=True).stdout, b"")

    def test_the_log_line_of_a_reply_is_preferred(self):
        self.stop("Long text\n[LOG] IN_PROGRESS: totals; done: tab 1; next: tab 2\nmore\n[LOG] DONE")
        self.assertEqual(self.rows()[-1]["text"], "IN_PROGRESS: totals; done: tab 1; next: tab 2")

    def test_a_secret_or_a_private_term_leaves_the_whole_text_out(self):
        for name, text in SECRETS.items():
            self.prompt(text)
            self.assertEqual((self.rows()[-1]["s"], self.rows()[-1]["text"]), ("IN_PROGRESS", None), name)
        settings = self.home / "rules" / "controls.toml"
        settings.write_text('[controls]\ndeny_terms = ["moonlight project"]\n[controls.audience.partner]\ndeny_terms = ["harbor hall"]\n',
                            encoding="utf-8")
        for text in ("the Moonlight Project", "the moonlight\nproject", "meet at Harbor Hall"):
            self.prompt(text)
            self.assertIsNone(self.rows()[-1]["text"], text)
        settings.write_text("[controls]\nnope = 1\n", encoding="utf-8")  # it cannot say which terms are private
        self.assertEqual(self.prompt("anything")[0], 0)
        self.assertIsNone(self.rows()[-1]["text"])
        stored = "".join(path.read_text(encoding="utf-8") for path in self.folder.iterdir()).lower()
        for part in ("ghp_", "tr0ub4dor", "miie", "4111", "moonlight", "harbor", "anything"):
            self.assertNotIn(part, stored)

    def test_the_whole_reply_is_checked_before_its_log_line_is_kept(self):
        for number, secret in enumerate((*SECRETS.values(), "the client secret is " + "abcd" * 2)):
            self.stop(f"[LOG] IN_PROGRESS: safe note\n\nIt is {secret}\n", session=f"r{number}")
            self.assertEqual([row["text"] for row in self.rows(f"r{number}") if row["text"]], [], number)
        self.assertEqual([row["text"] for row in self.rows(f"r{number}")], [None])  # the review does not hold this one

    def test_a_value_next_to_the_name_of_a_secret_is_left_out_whatever_it_looks_like(self):
        name, phrase = "secret" + "_key", "pass" + "phrase"
        for number, text in enumerate((f"{name}=demo123.sample456", f"{phrase}=sample123.dotted", f"{phrase}: settings.value",
                                       f"the client secret is: {'abcd' * 2}", f"la contrase\u00f1a es {'abcd' * 2}",
                                       f'"{name}" : "abcd"', f"API key = `{'x9-y' * 2}`",
                                       f'[LOG] IN_PROGRESS: {phrase} = "red blue yellow green"', f"{phrase}: red blue yellow",
                                       f'[LOG] IN_PROGRESS: {phrase} = "it\'s a sunny day"',
                                       f"the {phrase} is 'red blue yellow'", f'the {phrase} is "it\'s a sunny day"')):
            self.prompt(text, session=f"n{number}")
            self.assertEqual([row["text"] for row in self.rows(f"n{number}")], [None], text)
        self.assertEqual(self.cli("journal", "add", f'[LOG] IN_PROGRESS: {phrase} = "it\'s a sunny day"')[0], 3)
        for number, text in enumerate(("Add a password field to the form", "Rename the secret santa list", "Where do API keys go?",
                                       "The password is not in the file")):
            self.prompt(text, session=f"p{number}")
            self.assertEqual([row["text"] for row in self.rows(f"p{number}")], [text])

    def test_no_text_keeps_only_the_time_and_the_branch(self):
        self.on("--no-text")
        self.prompt("quiet")
        self.assertEqual((self.rows()[-1]["text"], self.rows()[-1]["at"][:5]), (None, "main@"))
        self.on()
        self.prompt("loud")
        self.assertEqual(self.rows()[-1]["text"], "loud")

    def test_a_reply_that_is_held_does_not_end_the_turn(self):
        self.prompt("draft it")
        self.assertIn('"decision": "block"', self.stop("the " + SECRETS["a password"])[1])
        self.assertEqual(self.rows()[-1]["s"], "IN_PROGRESS")
        self.stop("the " + SECRETS["a password"])  # held at most once
        self.assertEqual((self.rows()[-1]["s"], self.rows()[-1]["text"]), ("DONE", None))

    def test_a_session_that_moves_to_another_folder_closes_its_own_turn(self):
        other = self.base / "other"
        other.mkdir()
        (other / "CONTEXT.toml").write_text("", encoding="utf-8")
        self.prompt("start here")
        self.stop("ended elsewhere", cwd=other)
        self.assertEqual([(row["s"], Path(row["ws"]).name) for row in self.rows()], [("IN_PROGRESS", "ws"), ("DONE", "other")])
        self.assertIn("No unfinished turns.", self.cli("journal", "show", "--open")[1])

    def test_a_line_cut_by_a_power_failure_costs_one_entry(self):
        self.prompt("before the cut")
        with next(self.folder.glob("*.jsonl")).open("ab") as stream:
            stream.write(b'{"v":1,"t":"2026-')
        self.prompt("after the cut")
        out = self.cli("journal")[1]
        self.assertIn("before the cut", out)
        self.assertIn("after the cut", out)

    def test_many_sessions_write_at_once(self):
        with mock.patch.dict(os.environ, self.env, clear=True), ThreadPoolExecutor(8) as pool:
            list(pool.map(lambda n: journal.append(self.ws, journal.OPEN, f"job {n}", journal._key(f"p{n % 6}")), range(24)))
        self.assertEqual(sum(len(self.rows(f"p{n}")) for n in range(6)), 24)

    def test_many_processes_write_the_same_session_at_once(self):
        script = (
            "import sys\n"
            "from pathlib import Path\n"
            "from tools.wayslate import journal\n"
            "ws, worker = Path(sys.argv[1]), sys.argv[2]\n"
            "for i in range(6):\n"
            "    journal.append(ws, journal.OPEN, f'w{worker}-{i}', journal._key('shared'))\n"
        )
        env = {**self.env, "PYTHONPATH": str(ROOT)}
        procs = [
            subprocess.Popen([sys.executable, "-c", script, str(self.ws), str(w)], env=env, cwd=str(ROOT),
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            for w in range(4)
        ]
        for proc in procs:
            out, err = proc.communicate(timeout=30)
            self.assertEqual(proc.returncode, 0, out + err)
        rows = self.rows("shared")
        self.assertEqual(len(rows), 24)
        self.assertEqual({row["text"] for row in rows}, {f"w{w}-{i}" for w in range(4) for i in range(6)})

    def test_a_session_is_kept_for_14_days_after_its_last_turn(self):
        for name, days in (("old", 15), ("recent", 13)):
            path = self.folder / f"{name}.jsonl"
            path.write_text("{}\n", encoding="utf-8")
            os.utime(path, (time.time() - days * 86_400,) * 2)
        self.prompt("new session")
        self.assertEqual({path.stem for path in self.folder.glob("*.jsonl")}, {"recent", journal._key("s1")})

    def test_a_session_that_comes_back_does_not_show_what_was_due_to_go(self):
        self.prompt("an old request")
        path = self.folder / f"{journal._key('s1')}.jsonl"
        os.utime(path, (time.time() - 15 * 86_400,) * 2)
        self.prompt("a new request")
        self.assertEqual([row["text"] for row in self.rows()], ["a new request"])

    def test_the_terms_of_a_code_repository_count_for_a_line_added_by_hand(self):
        code, registry = self.base / "code", self.home / ".wayslate-state/companions.toml"
        code.mkdir()
        (code / "CONTEXT.toml").write_text('[controls]\ndeny_terms = ["harbor hall"]\n', encoding="utf-8")
        (self.ws / "CONTEXT.toml").write_text('[[projects]]\nid = "x"\n', encoding="utf-8")
        (self.home / "config/knowledge.toml").write_text(f"[roots.x]\npath = {json.dumps(str(self.ws))}\n", encoding="utf-8")
        registry.write_text(f"[companions]\n{json.dumps(str(code))} = {json.dumps(str(self.ws))}\n", encoding="utf-8")
        self.assertEqual(self.cli("journal", "add", "[LOG] IN_PROGRESS: meet at Harbor Hall", cwd=code)[0], 3)
        self.assertEqual(self.cli("journal", "add", "[LOG] IN_PROGRESS: meet", "--workspace", str(code), cwd=self.base)[0], 0)
        self.assertIn("meet", self.cli("journal")[1])  # the note is the companion's

    def test_a_line_added_by_hand(self):
        self.assertEqual(self.cli("journal", "add", "[LOG] IN_PROGRESS: tax form; done: page 1; next: page 2")[1], "noted: IN_PROGRESS\n")
        self.assertIn("tax form", self.cli("journal", "show", "--open")[1])
        code, out, err = self.cli("journal", "add", SECRETS["a password"])
        self.assertEqual((code, out), (3, ""))
        self.assertNotIn("Tr0ub", err)
        self.assertEqual(self.cli("journal", "add", "[LOG] DONE")[1], "noted: DONE\n")
        self.assertNotIn("tax form", self.cli("journal", "show", "--open")[1])


class KeepDays(Base):
    """config/journal.toml. A hook reads it with every prompt, so no mistake in it may stop one."""

    def configure(self, text):
        (self.home / "config/journal.toml").write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))

    def days(self):
        with mock.patch.dict(os.environ, self.env, clear=True):
            return journal.keep_days()

    def test_a_number_from_1_to_90_counts_and_anything_else_means_14(self):
        self.assertEqual(self.days(), 14)
        for text, days in (("keep_days = 1\n", 1), ("keep_days = 90\n", 90), ("\ufeffkeep_days = 30\n", 30), ("other = 1\nkeep_days = 7\n", 7),
                           ("", 14), ("keep_days = 0\n", 14), ("keep_days = 91\n", 14), ("keep_days = -5\n", 14), ("keep_days = 7.0\n", 14),
                           ('keep_days = "7"\n', 14), ("keep_days = true\n", 14), ("keep_days = [7]\n", 14), ("[keep_days]\nx = 1\n", 14),
                           ("keep_days = \n", 14), (b"\xff\xfe\x00", 14), ("a = " + "[" * 20_000, 14)):
            self.configure(text)
            self.assertEqual(self.days(), days, text[:40])
        (self.home / "config/journal.toml").unlink()
        (self.home / "config/journal.toml").mkdir()
        self.assertEqual(self.days(), 14)

    def test_a_turn_is_noted_whatever_the_file_says(self):
        self.on()
        for number, text in enumerate(("keep_days = ", b"\xff", 'keep_days = "x"', "a = " + "[" * 20_000)):
            self.configure(text)
            self.assertEqual(self.prompt(f"request {number}", session=f"s{number}"), (0, "", ""))
            self.assertEqual(self.rows(f"s{number}")[-1]["text"], f"request {number}")
            self.assertIn("no end in the journal", self.start())

    def test_the_notes_stay_that_long_and_the_commands_say_so(self):
        self.configure("keep_days = 30\n")
        self.assertIn("30 days", self.cli("journal", "on", "--yes")[1])
        self.assertIn("each kept 30 days", self.cli("journal", "status")[1])
        for name, days in (("gone", 31), ("kept", 29)):
            path = self.folder / f"{name}.jsonl"
            path.write_text("{}\n", encoding="utf-8")
            os.utime(path, (time.time() - days * 86_400,) * 2)
        self.prompt("new")
        self.assertEqual({path.stem for path in self.folder.glob("*.jsonl")}, {"kept", journal._key("s1")})
        self.configure("keep_days = 7\n")
        self.prompt("newer", session="s2")
        self.assertFalse((self.folder / "kept.jsonl").exists())

    def test_doctor_names_each_mistake(self):
        def found():
            findings = json.loads(self.cli("doctor", str(self.ws), "--home", "--json")[1])["findings"]
            return [(item["id"], item["severity"], item["evidence"]) for item in findings if item["path"] == "home/config/journal.toml"]
        self.assertEqual(found(), [])
        self.configure("keep_days = 30\n")
        self.assertEqual(found(), [])
        self.configure("keep_days = 400\nkeep = 3\n")
        self.assertEqual(found(), [("HOME_JOURNAL_INVALID", "ERROR", "keep_days must be a whole number from 1 to 90, so 14 days count"),
                                   ("HOME_JOURNAL_INVALID", "ERROR", "unknown key 'keep': the only one is keep_days")])
        self.configure("keep_days = \n")
        self.assertEqual([(code, severity) for code, severity, _ in found()], [("HOME_CONFIG_INVALID", "ERROR")])
        self.configure(f"keep_days = {'[' * 5000}{']' * 5000}\n")  # deeper than the parser goes
        self.assertEqual([(code, severity) for code, severity, _ in found()], [("HOME_CONFIG_INVALID", "ERROR")])

    def test_doctor_reports_deeply_nested_toml_across_configs(self):
        deep = f"a = {'[' * 5000}{']' * 5000}\n"
        (self.home / "config" / "humans.toml").write_text(deep, encoding="utf-8")
        (self.home / "config" / "providers.toml").write_text(deep, encoding="utf-8")
        (self.home / "config" / "model.toml").write_text(deep, encoding="utf-8")
        (self.home / ".wayslate-state").mkdir(exist_ok=True)
        (self.home / ".wayslate-state" / "companions.toml").write_text(deep, encoding="utf-8")
        (self.ws / "CONTEXT.toml").write_text(deep, encoding="utf-8")
        if not (self.ws / ".git").exists():
            subprocess.run(["git", "-C", str(self.ws), "init", "-q"], check=True)
        (self.ws / ".git" / "wayslate-team.toml").write_text(deep, encoding="utf-8")
        code, out, err = self.cli("doctor", str(self.ws), "--home", "--json")
        self.assertEqual(code, 1, err)
        self.assertNotIn("RecursionError", err)
        by_path = {(item["path"], item["id"]) for item in json.loads(out)["findings"]}
        self.assertIn(("home/config/humans.toml", "HOME_HUMANS_CONFIG_INVALID"), by_path)
        self.assertIn(("home/config/providers.toml", "HOME_CONFIG_INVALID"), by_path)
        self.assertIn(("home/.wayslate-state/companions.toml", "COMPANION_CONFIG_INVALID"), by_path)
        self.assertIn(("CONTEXT.toml", "CONTEXT_REGISTRY_PARSE"), by_path)
        self.assertIn((".git/wayslate-team.toml", "TEAM_CONFIG_INVALID"), by_path)


class Search(Base):
    def setUp(self):
        super().setUp()
        self.on()

    def find(self, terms="", where=None, **options):
        with mock.patch.dict(os.environ, self.env, clear=True), mock.patch.multiple(sys, stdout=None, stderr=None):  # it prints nothing
            return [note["text"] for note in journal.search(where or self.ws, terms, **options)]

    def store(self, *rows, name="stored"):
        """Write lines as an older release, or somebody with an editor, could have left them."""
        lines = [json.dumps({"v": 1, "t": "2026-12-20T10:00:00Z", "s": "DONE", "at": "main@abc1234", "ws": str(self.ws), **row}) for row in rows]
        (self.folder / f"{name}.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")

    def test_the_best_match_comes_first_and_the_newest_of_equals(self):
        self.store({"text": "Moved the tomato beds", "t": "2026-12-20T10:00:00Z"}, {"text": "Planned the budget for tomatoes", "t": "2026-12-21T10:00:00Z"},
                   {"text": "Planned the summer", "t": "2026-12-22T10:00:00Z"}, {"text": "Planned the winter", "t": "2026-12-23T10:00:00Z"})
        self.assertEqual(self.find("the budget for the tomatoes"), ["Planned the budget for tomatoes", "Moved the tomato beds"])
        self.assertEqual(self.find(["planned"]), ["Planned the winter", "Planned the summer", "Planned the budget for tomatoes"])
        self.assertEqual(self.find("", limit=2), ["Planned the winter", "Planned the summer"])
        self.assertEqual(self.find("zebra"), [])
        self.assertEqual(self.find("planned", since_ns=int(datetime(2026, 12, 22, tzinfo=timezone.utc).timestamp()) * 10**9),
                         ["Planned the winter", "Planned the summer"])

    def test_words_in_any_script_and_with_or_without_accents(self):
        self.store({"text": "Revis\u00e9 el men\u00fa del caf\u00e9"}, {"text": "\u5e84\u5ead\u306e\u8a08\u753b\u3092\u898b\u76f4\u3057\u305f"})
        self.assertEqual(self.find("cafe"), ["Revis\u00e9 el men\u00fa del caf\u00e9"])
        self.assertEqual(self.find("\u8a08\u753b\u306f\u3069\u3046"), ["\u5e84\u5ead\u306e\u8a08\u753b\u3092\u898b\u76f4\u3057\u305f"])

    def test_only_the_notes_of_this_workspace(self):
        other = self.base / "other"
        other.mkdir()
        self.store({"text": "roses here"}, {"text": "roses there", "ws": str(other)})
        self.assertEqual(self.find("roses"), ["roses here"])
        (self.ws / "beds").mkdir()
        self.assertEqual(self.find("roses", where=self.ws / "beds"), ["roses here"])
        self.assertEqual(self.find("roses", where=other), ["roses there"])

    def test_every_note_is_screened_again(self):
        rows = [{"text": f"roses {secret}"} for secret in SECRETS.values()]
        rows += [{"text": "roses, the client secret is " + "abcd" * 2}, {"text": "roses at Harbor Hall"}, {"text": "roses of the moonlight project"},
                 {"text": "roses " + "x" * 300_000}, {"text": 7}, {"text": None}, {"text": "roses are red"}]
        self.store(*rows)
        settings = self.home / "rules/controls.toml"
        settings.write_text('[controls]\ndeny_terms = ["moonlight project"]\n[controls.audience.partner]\ndeny_terms = ["harbor hall"]\n',
                            encoding="utf-8")  # listed after the notes were written
        self.assertEqual(self.find("roses"), ["roses are red"])
        self.assertEqual(self.find("", limit=99), ["roses are red"])
        (self.ws / "CONTEXT.toml").write_text('[controls]\ndeny_terms = ["are red"]\n', encoding="utf-8")  # the project's own terms
        self.assertEqual(self.find("roses"), [])
        (self.ws / "CONTEXT.toml").write_text("", encoding="utf-8")
        settings.write_text("[controls]\nnope = 1\n", encoding="utf-8")  # nobody can say what is private
        self.assertEqual(self.find("roses"), [])
        settings.unlink()
        self.assertIn("roses are red", self.find("roses"))
        (self.folder / journal.NO_TEXT).touch()
        self.assertEqual(self.find("roses"), [])

    def test_a_branch_that_names_something_private_is_left_out(self):
        (self.home / "rules/controls.toml").write_text('[controls]\ndeny_terms = ["moonlight"]\n', encoding="utf-8")
        self.store({"text": "roses", "at": "moonlight@abc"}, {"text": "tulips"})
        with mock.patch.dict(os.environ, self.env, clear=True):
            self.assertEqual([note["at"] for note in journal.recent(self.ws)], ["", "main@abc1234"])
            (self.folder / journal.NO_TEXT).touch()
            self.assertEqual([(note["at"], note["text"]) for note in journal.recent(self.ws)], [("", None), ("main@abc1234", None)])

    def test_damaged_and_old_lines_are_skipped_and_nothing_is_written(self):
        self.store({"text": "roses", "t": "yesterday"}, {"text": "roses", "t": "2026-12-20"}, {"text": "roses now"})
        with (self.folder / "stored.jsonl").open("ab") as stream:
            stream.write(b'{"v":1,"t":"2026-\n[1]\n')
        self.store({"text": "roses then"}, name="old")
        os.utime(self.folder / "old.jsonl", (time.time() - 15 * 86_400,) * 2)
        before = {path: (path.read_bytes(), path.stat().st_mtime_ns) for path in self.home.rglob("*") if path.is_file()}
        self.assertEqual(self.find("roses"), ["roses now"])
        self.assertEqual({path: (path.read_bytes(), path.stat().st_mtime_ns) for path in self.home.rglob("*") if path.is_file()}, before)
        self.assertEqual(self.cli("journal", "off", "--yes")[0], 0)
        self.assertEqual(self.find("roses"), [])

    @unittest.skipIf(os.name != "posix" or os.geteuid() == 0, "needs a file that this account cannot read")
    def test_a_file_that_nobody_can_read_is_named_and_hides_no_other(self):
        self.store({"text": "roses now"})
        self.store({"text": "roses in a locked file"}, name="locked")
        (self.folder / "locked.jsonl").chmod(0)
        self.assertEqual(self.find("roses"), ["roses now"])
        for arguments, code in (((), 0), (("show", "--open"), 0), (("show", "--json"), 0), (("status",), 0)):
            found, out, err = self.cli("journal", *arguments)
            self.assertEqual((found, "locked" in out), (code, False), out + err)
            self.assertIn("warning: 1 session of the journal cannot be read and is left out", err)
        self.assertEqual([row["text"] for row in json.loads(self.cli("journal", "show", "--json")[1])], ["roses now"])
        self.assertIn(": 1 session(s)", self.cli("journal", "status")[1])


class InAnAnswer(Base):
    """`ask --include-journal`: a hint next to the evidence, and never a part of it."""

    def setUp(self):
        super().setUp()
        (self.home / "config/knowledge.toml").write_text(f'[roots.beds]\npath = {json.dumps(str(self.ws))}\nvisibility = "shared"\n', encoding="utf-8")
        (self.ws / "CONTEXT.toml").write_text('[[projects]]\nid = "beds"\n', encoding="utf-8")
        self.on()
        self.cli("journal", "add", "[LOG] IN_PROGRESS: water the lanternfish; next: feed it")

    def ask(self, *argv):
        code, out, err = self.cli("ask", "lanternfish beds", *argv)
        self.assertEqual(code, 0, err)
        return out

    def test_the_notes_have_a_key_and_a_section_of_their_own(self):
        plain = json.loads(self.ask("--json"))
        self.assertNotIn("journal_notes", plain)
        pack = json.loads(self.ask("--include-journal", "--json"))
        self.assertEqual([note["text"] for note in pack.pop("journal_notes")], ["[LOG] IN_PROGRESS: water the lanternfish; next: feed it"])
        self.assertNotIn("lanternfish", json.dumps(pack["chunks"]))
        shown = self.ask("--include-journal")
        evidence, _, notes = shown.partition("\nJOURNAL != CONTEXT. Notes of past work on this computer. They are no evidence, so do not cite them.")
        self.assertIn("water the beds", evidence.lower())
        self.assertIn("water the lanternfish", notes)
        self.assertNotIn("JOURNAL", self.ask())

    def test_no_check_accepts_a_note_as_evidence(self):
        pack = json.loads(self.ask("--include-journal", "--json"))
        saved = [json.loads(path.read_text(encoding="utf-8")) for path in (self.home / ".wayslate-state").rglob("*.json") if "pack" in path.as_posix()]
        self.assertEqual(len(saved), 2)  # the pack and the last receipt
        self.assertNotIn("feed it", json.dumps(saved))
        self.assertEqual({tuple(sorted(item)) for item in saved}, {("citations", "question"), ("audience", "citations", "question")})
        note = pack["journal_notes"][0]
        good = next(chunk["citation"] for chunk in pack["chunks"] if chunk["status"] == "CURRENT")
        file = self.base / "pack.json"
        file.write_text(json.dumps(pack), encoding="utf-8")
        for flags in ([], ["--pack-id", pack["pack_id"]], ["--pack", str(file)]):
            self.assertEqual(self.cli("ask", "--check", "-", *flags, stdin=f"Water the beds [{good}].\n")[0], 0, flags)
            for tag in (note["t"], note["at"], note["text"], "journal", "journal:" + note["t"], f"journal_notes:0:L1-L1@{note['at']}"):
                self.assertEqual(self.cli("ask", "--check", "-", *flags, stdin=f"The lanternfish is wet [{tag}].\n")[0], 1, tag)

    def test_a_shared_answer_never_has_them(self):
        for flags in (["--shared"], ["--shared", "--json"], ["--shared", "--read-only"]):
            code, out, err = self.cli("ask", "lanternfish", "--include-journal", *flags)
            self.assertEqual((code, out, "private to this computer" in err), (1, "", True), err)
        self.assertNotIn("lanternfish", "".join(line for line in self.ask("--shared").splitlines()[1:]))
        for flags in (["--check", "-"], ["--feedback", "miss"]):
            self.assertIn("goes with a question", self.cli("ask", "x", "--include-journal", *flags)[2])

    def test_since_and_a_journal_that_is_off(self):
        log = next(self.folder.glob("*.jsonl"))
        log.write_text(log.read_text(encoding="utf-8").replace('"t":"20', '"t":"19'), encoding="utf-8")
        self.assertIn("- no note matches", self.ask("--include-journal", "--since", "7d"))
        self.cli("journal", "off", "--yes")
        code, out, err = self.cli("ask", "beds", "--include-journal")
        self.assertEqual((code, journal.OFF in err, "- no note matches" in out), (0, True, True))


class Recovery(Base):
    def setUp(self):
        super().setUp()
        self.on()

    def test_a_cut_off_turn_is_announced_until_a_later_session_has_finished_one(self):
        self.assertNotIn("journal", self.start())
        self.prompt("rename the sheets")
        out = self.start()
        self.assertTrue(out.startswith("FIRST read `AI_BOOTSTRAP.md` in "))
        self.assertIn("A turn here has no end in the journal: it was cut off, or another session still works on it. Run `wayslate "
                      "journal`, check the files, and ask before you continue that work.", out)
        self.assertNotIn("journal", self.cli("rules", "reload", "--limit", "9000", "--event", "compact")[1])
        later = datetime.now(timezone.utc) + timedelta(minutes=1)
        with mock.patch.object(journal, "datetime", mock.Mock(now=lambda _: later)):  # a session that begins a minute later
            self.prompt("where were we?", "s2")
            self.assertIn("no end in the journal", self.start())
            self.stop("Checked: 2 of 3 sheets were renamed. I finished the third.", "s2")
        self.assertNotIn("no end in the journal", self.start())
        self.assertIn("rename the sheets", self.cli("journal", "show", "--open")[1])  # still listed on request

    def test_a_folder_without_a_context_is_told_too_and_the_command_can_be_copied(self):
        bare = self.base / "bare"
        subprocess.run(["git", "init", "-q", str(bare)], check=True, env=self.env)
        self.prompt("sort the photos", cwd=bare)
        event = json.dumps({"cwd": str(bare), "hook_event_name": "SessionStart"})
        with mock.patch.object(hooks, "launcher", lambda: ["python3", "/my tools/wayslate.pyz"]):
            out = self.cli("hooks", "run", "reload-start", stdin=event, cwd=self.base)[1]
        self.assertIn("A turn here has no end in the journal", out)
        self.assertIn('"/my tools/wayslate.pyz" journal`' if os.name == "nt" else "`python3 '/my tools/wayslate.pyz' journal`", out)

    def test_a_turn_that_is_due_to_go_is_not_announced(self):
        self.prompt("rename the sheets")
        path = self.folder / f"{journal._key('s1')}.jsonl"
        for days, told in ((13, True), (15, False)):
            os.utime(path, (time.time() - days * 86_400,) * 2)
            self.assertEqual("no end in the journal" in self.start(), told, days)
            self.assertTrue(path.exists())  # a session start removes nothing
        self.assertEqual(json.loads(self.cli("journal", "show", "--open", "--json")[1]), [])

    def test_a_clean_end_is_not_announced_and_another_folder_is_not_mentioned(self):
        self.prompt("rename")
        self.stop("done")
        self.assertNotIn("no end in the journal", self.start())
        other = self.base / "other"
        other.mkdir()
        (other / "CONTEXT.toml").write_text("", encoding="utf-8")
        self.prompt("elsewhere", "s3", cwd=other)
        self.assertNotIn("no end in the journal", self.start())


class Failures(Base):
    """A client reads exit 2 as a refusal of the prompt, so no failure of the journal may reach it."""

    def setUp(self):
        super().setUp()
        self.on()

    def test_no_event_can_make_the_hook_refuse_a_prompt(self):
        good = {"session_id": "s", "cwd": str(self.ws), "prompt": SECRETS["a password"]}
        cases = {"no session": json.dumps({"prompt": "x"}), "not JSON": "not json", "a list": "[]", "empty": "", "no UTF-8": b'{"prompt":"\xff"}',
                 "deep": '{"session_id":"s","a":' + "[" * 200_000, "a folder that is gone": json.dumps({**good, "cwd": str(self.base / "gone")}),
                 "a number as folder": json.dumps({**good, "cwd": 7}), "a path as session": json.dumps({**good, "session_id": "../../x"})}
        for name, raw in cases.items():
            code, out, err = self.cli("hooks", "run", "prompt-cards", stdin=raw)
            self.assertNotEqual(code, 2, name)
            self.assertNotIn("Tr0ub", out + err, name)
        self.assertEqual([path for path in self.base.rglob("*.jsonl") if path.parent != self.folder], [])

    def test_a_folder_that_cannot_be_written_and_a_computer_without_git(self):
        with mock.patch.object(journal.os, "open", side_effect=PermissionError("no")):
            code, out, err = self.prompt("x")
        self.assertEqual((code, out), (0, ""))
        self.assertIn("warning: this turn was not noted in the journal (PermissionError)", err)
        self.env["PATH"] = str(self.base / "nothing")
        self.assertEqual(self.prompt("still noted")[0], 0)
        self.assertEqual((self.rows()[-1]["text"], self.rows()[-1]["at"]), ("still noted", ""))

    def test_a_stuck_journal_lock_never_blocks_a_prompt_hook(self):
        (self.home / "rules" / "cards.toml").write_text(
            '[[card]]\nid = "garden"\ntopics = ["water"]\ntext = "Check soil moisture first."\n',
            encoding="utf-8",
        )
        holder_code = (
            "import sys\n"
            "from pathlib import Path\n"
            "from tools.wayslate.common import locked\n"
            "with locked(Path(sys.argv[1])):\n"
            "    print('READY', flush=True)\n"
            "    sys.stdin.read()\n"
        )
        lock_path = self.folder.parent / "journal.lock"
        env = {**self.env, "PYTHONPATH": str(ROOT)}
        holder = subprocess.Popen(
            [sys.executable, "-c", holder_code, str(lock_path)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, env=env, cwd=str(ROOT),
        )
        try:
            self.assertEqual(holder.stdout.readline().strip(), "READY")
            started = time.monotonic()
            with mock.patch.object(journal, "LOCK_WAIT", 0.2):
                code, out, err = self.prompt("water the beds", session="other")
            elapsed = time.monotonic() - started
        finally:
            if holder.stdin:
                holder.stdin.close()
            holder.wait(timeout=10)
            if holder.stdout:
                holder.stdout.close()
            if holder.stderr:
                holder.stderr.close()
        self.assertEqual(code, 0)
        self.assertLess(elapsed, 5.0)
        self.assertIn("Check soil moisture first.", out)
        self.assertIn("warning: this turn was not noted in the journal (TimeoutError)", err)

    def test_in_process_lock_timeout_and_missing_folder_errno(self):
        held = threading.Event()
        release = threading.Event()

        def hold():
            with journal._WRITE_LOCK:
                held.set()
                release.wait(5)

        worker = threading.Thread(target=hold)
        worker.start()
        try:
            self.assertTrue(held.wait(2))
            with mock.patch.dict(os.environ, self.env, clear=True), mock.patch.object(journal, "LOCK_WAIT", 0.1):
                with self.assertRaises(TimeoutError):
                    journal.append(self.ws, journal.OPEN, "blocked", journal._key("s1"))
                off_code, _, off_err = self.cli("journal", "off", "--yes")
                self.assertEqual(off_code, 1)
                self.assertIn("timed out waiting for journal lock", off_err)
                self.assertTrue(self.folder.is_dir())
        finally:
            release.set()
            worker.join(timeout=5)
        self.assertEqual(self.cli("journal", "off", "--yes")[0], 0)
        with mock.patch.dict(os.environ, self.env, clear=True):
            with self.assertRaises(FileNotFoundError) as raised:
                journal.append(self.ws, journal.OPEN, "after off", journal._key("s1"))
        self.assertEqual(raised.exception.errno, errno.ENOENT)
        self.assertEqual(raised.exception.filename, str(self.folder))

    def test_no_new_hook_exists(self):
        # 0.24.0 can share this home. It answers a hook that it does not know with exit 2.
        self.assertEqual(set(hooks.DEFINITIONS), {"tool-guard", "prompt-cards", "reload-start", "reload-compact", "draft-review"})


class Portable(Base):
    def test_the_archive_notes_a_turn_and_names_itself(self):
        pyz = cached_zipapp(self.base / "wayslate.pyz")

        def run(*argv, stdin=""):
            done = subprocess.run([sys.executable, "-I", str(pyz), *argv], input=stdin, capture_output=True, text=True, encoding="utf-8",
                                  env=self.env, cwd=self.ws)
            self.assertEqual(done.returncode, 0, done.stderr)
            return done.stdout

        run("journal", "on", "--yes")
        self.assertEqual(run("hooks", "run", "prompt-cards", stdin=json.dumps({"session_id": "s1", "prompt": "water the beds"})), "")
        self.assertIn("water the beds", run("journal"))
        self.assertIn(f"{pyz} journal`, check the files", run("rules", "reload", "--limit", "9000"))


if __name__ == "__main__":
    unittest.main()
