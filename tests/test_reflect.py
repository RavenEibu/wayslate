"""`wayslate reflect`: a packet that only reads, and a patch that only a person can apply."""
import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from tests._env import isolated_env

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from wayslate import apply, journal, lessons, reflect  # noqa: E402
from wayslate.__main__ import main  # noqa: E402

# Built from parts, so that the scan of this repository does not stop here.
TOKEN = "gh" + "p_" + "A1b2" * 9
PASSWORD = "pass" + "word: " + "Tr0ub4dor" + "&3x"


def tree(root, *skip):
    """Every file and link below a folder, with its bytes. The .git of the home counts too."""
    return {path.relative_to(root).as_posix(): os.readlink(path) if path.is_symlink() else path.read_bytes()
            for path in root.rglob("*") if (path.is_file() or path.is_symlink()) and path.relative_to(root).as_posix() not in skip}


class NoStream(io.TextIOBase):
    def write(self, text):
        raise AssertionError(f"it wrote to a standard stream: {text!r}")


class Fixture(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(mock.patch.dict(os.environ, isolated_env(self.base), clear=True))
        self.home, self.draft = self.base / "home", self.base / "draft"
        self.inbox, self.proposals = self.home / "learning/inbox", self.home / "learning/proposals"
        self.garden = self.base / "garden"
        self.write({"garden/CONTEXT.toml": '[[projects]]\nid = "garden"\n', "garden/RULES.md": "- Water before noon.\n",
                    "home/rules/core.md": "# Core\n", "home/rules/user.md": "# User rules\n\n## Units\n\n- Use metric units.\n",
                    "home/skills/learn/SKILL.md": "---\nname: learn\n---\nWrite it down.\n", "home/.gitignore": "/.wayslate-state/\n"})
        self.git("init", "-q", "-b", "main")
        self.git("add", ".")
        self.git("commit", "-qm", "seed")
        self.enterContext(contextlib.chdir(self.garden))

    def git(self, *args, at=None):
        return subprocess.run(["git", "-C", str(at or self.home), *args], check=True, capture_output=True, text=True).stdout

    def write(self, files):
        for name, text in files.items():
            path = self.base / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))

    def cli(self, *argv, code=0, stdin=""):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(sys, "argv", ["wayslate", *map(str, argv)]), mock.patch.object(sys, "stdin", io.StringIO(stdin)), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                found = main()
            except SystemExit as stop:
                found = stop.code
        self.assertEqual(found, code, out.getvalue() + err.getvalue())
        self.err = err.getvalue()
        return out.getvalue()

    def learn(self, slug, text="Refresh the index after schedule edits.", task="general", provider="unknown"):
        """Save a lesson. Return its file name."""
        self.cli("learn", slug, "--task", task, "--provider", provider, stdin=text + "\n")
        return next(path.name for path in self.inbox.iterdir() if path.name.endswith(f"-{slug}.md"))


class Packet(Fixture):
    def packet(self, **options):
        with mock.patch.multiple(sys, stdout=NoStream(), stderr=NoStream()):
            return reflect.build_packet(**{"workspace": self.garden, **options})

    def names(self, packet):
        return {group["topic"]: [lesson["lesson"].partition(":")[0] for lesson in group["lessons"]] for group in packet["lessons"]}

    def fill(self):
        """Something for every part of a packet."""
        self.lessons = [self.learn("index-stale"), self.learn("index-lock", "Two processes wait for one lock."),
                        self.learn("metric", "Units matter.", task="docs"), self.learn("alone", "Nothing alike.", provider="codex")]
        self.cli("journal", "on", "--yes")
        self.cli("journal", "add", "[LOG] IN_PROGRESS: beds; next: bed two")
        self.cli("route-log", "log", "--model", "a:b:high", "--type", "debug", "--risk", "low", "--first-try", "no", "--verdict", "undersized")
        self.write({"home/handoffs/garden/one.md": "# Beds\n\nGoal: finish bed two.\n", "home/handoffs/kitchen/two.md": "KITCHENCANARY\n",
                    "account/codex/sessions/a.jsonl": json.dumps({"input": {"skill": "learn"}}) + "\n",
                    "home/config/providers.toml": "[providers.codex]\nenabled = true\n"})

    def test_it_holds_every_part_and_only_reads(self):
        self.fill()
        before = tree(self.base)
        packet = self.packet()
        self.assertEqual(tree(self.base), before)
        self.assertEqual(packet["pending"], 4)
        self.assertEqual(self.names(packet), {"about index": self.lessons[:2], "task docs": [self.lessons[2]], "provider codex": [self.lessons[3]]})
        for group in packet["lessons"]:
            for lesson in group["lessons"]:
                name, _, digest = lesson["lesson"].partition(":")
                self.assertEqual(digest, lessons.parse((self.inbox / name).read_bytes()).sha256)  # as `review list` shows it
        self.assertEqual([note["text"] for note in packet["journal"]], ["[LOG] IN_PROGRESS: beds; next: bed two"])
        self.assertEqual([(handoff["file"], handoff["text"]) for handoff in packet["handoffs"]],
                         [("handoffs/garden/one.md", "# Beds Goal: finish bed two.")])
        self.assertEqual(packet["routing"], [{"type": "debug", "model": "a:b:high", "tasks": 1, "first_try": 0, "oversized": 0, "undersized": 1}])
        self.assertEqual((packet["skills"][0]["used"], packet["skills"][0]["unused"]), ({"learn": 1}, []))
        self.assertEqual(packet["rules"], [{"file": "RULES.md", "rule": "- Water before noon."},
                                           {"file": "rules/user.md", "rule": "Units: - Use metric units."}])
        self.assertEqual((set(packet["omitted"].values()), packet["withheld"]), ({0}, 0))
        self.assertNotIn("CANARY", reflect.encoded(packet) + reflect.render(packet))
        again = self.packet()
        self.assertEqual(again, {**packet, "since": again["since"]})  # the same every time

    def test_the_command_prints_the_same_packet(self):
        self.fill()
        before = tree(self.base)
        printed = json.loads(self.cli("reflect", "--json"))
        self.assertEqual({**printed, "since": ""}, {**self.packet(), "since": ""})
        shown = self.cli("reflect")
        for text in (*self.lessons, "## Lessons: about index", "JOURNAL != CONTEXT", "handoffs/garden/one.md", "Use metric units", "undersized"):
            self.assertIn(text, shown)
        self.assertEqual(tree(self.base), before)

    def test_both_forms_stay_within_the_budget(self):
        for number in range(30):
            self.write({f"home/learning/inbox/n{number:02}.md": f"Water garden {number}. " + "\u00e9\U0001f33b " * 90})
        self.write({f"home/handoffs/garden/{number}.md": "x " * 300 for number in range(9)})
        self.write({"garden/RULES.md": "".join(f"- Rule {number} says something of its own.\n" for number in range(99))})
        smallest = 1200
        for budget in (smallest, 1500, 2048, 4000, 8192, 20_000, 200_000):
            packet = self.packet(budget=budget)
            for form in (reflect.encoded(packet), reflect.render(packet)):
                self.assertLessEqual(len(form.encode("utf-8")) + 1, budget)
            shown = sum(len(group["lessons"]) for group in packet["lessons"])
            self.assertEqual(shown + packet["omitted"]["lessons"], 30)
            self.assertGreater(shown, 0)
            if budget >= 4000:
                self.assertTrue(packet["handoffs"] and packet["rules"], budget)  # the lessons do not take everything
        self.assertEqual(set(packet["omitted"].values()), {0})
        self.assertLessEqual(len(self.cli("reflect", "--budget", "1500").encode("utf-8")), 1500)
        self.assertLessEqual(len(self.cli("reflect", "--budget", "1500", "--json").encode("utf-8")), 1500)
        self.cli("reflect", "--budget", "100", code=1)
        self.assertIn("needs a budget of more than", self.err)

    def test_since_limits_recent_work_and_no_pending_lesson(self):
        self.fill()
        old = 1_700_000_000
        for path in (self.home / "handoffs/garden/one.md", self.base / "account/codex/sessions/a.jsonl"):
            os.utime(path, (old, old))
        log = next(journal.folder().glob("*.jsonl"))
        log.write_text(log.read_text(encoding="utf-8").replace('"t":"20', '"t":"19'), encoding="utf-8")
        packet = self.packet(since="7d")
        self.assertEqual((packet["pending"], packet["journal"], packet["handoffs"], packet["skills"]), (4, [], [], []))
        self.assertTrue(self.packet(since="2001-01-01")["handoffs"])
        with self.assertRaisesRegex(ValueError, "is not a date"):
            self.packet(since="soon")

    def test_nothing_that_could_be_private_gets_in(self):
        self.write({"home/rules/controls.toml": '[controls]\ndeny_terms = ["moonlight project"]\n',
                    "home/learning/inbox/token.md": f"Use {TOKEN} there.\n", "home/learning/inbox/word.md": f"{PASSWORD}\n",
                    "home/learning/inbox/moonlight-project.md": "Plain text.\n", "home/learning/inbox/plain.md": "The Moonlight Project is late.\n",
                    "home/learning/inbox/good.md": "Water early.\n",
                    "home/handoffs/garden/a.md": f"key {TOKEN}\n", "home/handoffs/garden/moonlight project.md": "x\n",
                    "garden/RULES.md": f"- Never print {TOKEN}.\n- Water before noon.\n"})
        packet = self.packet()
        text = reflect.encoded(packet) + reflect.render(packet)
        for private in (TOKEN, "Tr0ub", "oonlight"):
            self.assertNotIn(private, text)
        self.assertIn("Water early.", text)
        self.assertEqual((packet["pending"], packet["withheld"]), (4, 7))
        # Nobody can say what is private while the controls have a mistake, so no text is shown.
        self.write({"home/rules/controls.toml": "[controls]\nnope = 1\n"})
        self.assertNotIn("Water", reflect.encoded(self.packet()))

    def test_a_lesson_that_is_too_long_to_check_is_counted(self):
        self.write({"home/learning/inbox/huge.md": "word " * 300_000, "home/learning/inbox/a.md": "Water early.\n"})
        packet = self.packet()
        self.assertEqual((packet["pending"], packet["withheld"]), (1, 1))
        self.assertNotIn("huge", reflect.encoded(packet))

    @unittest.skipIf(os.name != "posix" or os.geteuid() == 0, "needs a file that this account cannot read")
    def test_a_file_that_nobody_can_read_is_counted_and_stops_nothing(self):
        self.fill()
        self.write({"home/learning/inbox/locked.md": "LESSONCANARY\n", "home/handoffs/garden/locked.md": "HANDOFFCANARY\n",
                    "home/.wayslate-state/journal/locked.jsonl": "NOTECANARY\n"})
        whole = self.packet()
        self.assertEqual((whole["pending"], len(whole["handoffs"]), whole["withheld"]), (5, 2, 0))
        for name in ("learning/inbox/locked.md", "handoffs/garden/locked.md", ".wayslate-state/journal/locked.jsonl"):
            (self.home / name).chmod(0)
        packet = self.packet()
        self.assertEqual((packet["pending"], len(packet["handoffs"]), len(packet["journal"]), packet["withheld"]), (4, 1, 1, 3))
        self.assertNotIn("CANARY", reflect.encoded(packet))
        self.assertIn("or cannot be read: 3 texts.", self.cli("reflect"))
        (self.home / "learning/routing.jsonl").chmod(0)
        packet = self.packet()
        self.assertEqual((packet["routing"], packet["withheld"]), ([], 4))

    def test_escape_codes_of_a_terminal_are_shown_by_number(self):
        self.write({"home/learning/inbox/a.md": "red \x1b[31m text\n"})
        self.assertIn("red <U+001B>[31m text", reflect.render(self.packet()))

    def test_links_and_other_projects_stay_out(self):
        self.write({"elsewhere/x.md": "OUTSIDECANARY\n", "home/handoffs/kitchen/b.md": "KITCHENCANARY\n", "home/handoffs/loose.md": "LOOSECANARY\n"})
        try:
            self.inbox.mkdir(parents=True)
            (self.inbox / "link.md").symlink_to(self.base / "elsewhere/x.md")
            (self.home / "handoffs/garden").symlink_to(self.base / "elsewhere", target_is_directory=True)
        except OSError:
            self.skipTest("links need a privilege here")
        self.assertNotIn("CANARY", reflect.encoded(self.packet()))
        (self.home / "handoffs/garden").unlink()
        self.write({"home/handoffs/garden/own.md": "Goal: beds.\n"})
        (self.home / "handoffs/garden/link.md").symlink_to(self.home / "handoffs/kitchen/b.md")
        self.assertEqual([handoff["file"] for handoff in self.packet()["handoffs"]], ["handoffs/garden/own.md"])
        shutil.rmtree(self.inbox)
        self.inbox.symlink_to(self.base / "elsewhere", target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "unsafe learning directory"):
            self.packet()

    def test_without_a_workspace_no_project_is_read(self):
        self.fill()
        packet = self.packet(workspace=None)
        self.assertEqual((packet["workspace"], packet["journal"], packet["handoffs"]), (None, [], []))
        self.assertEqual({rule["file"] for rule in packet["rules"]}, {"rules/user.md"})
        self.assertEqual(packet["pending"], 4)

    def test_a_code_repository_reads_its_companion(self):
        self.write({"code/a.py": "x\n", "home/config/knowledge.toml": f"[roots.garden]\npath = {json.dumps(str(self.garden))}\nvisibility = \"shared\"\n",
                    "home/.wayslate-state/companions.toml": f"[companions]\n{json.dumps(str(self.base / 'code'))} = {json.dumps(str(self.garden))}\n",
                    "home/handoffs/code/a.md": "Goal: beds.\n"})
        packet = self.packet(workspace=self.base / "code")
        self.assertEqual((packet["workspace"], len(packet["handoffs"])), (str(self.garden), 1))
        self.assertIn("Water before noon", reflect.encoded(packet))


class Patch(Fixture):
    def setUp(self):
        super().setUp()
        self.lesson = self.learn("index-stale")
        self.write({"draft/rules/user.md": (self.home / "rules/user.md").read_text(encoding="utf-8") + "- Refresh the index after edits.\n"})

    def patch(self, *, code=0, lessons=None, source=None, output="index.patch", extra=()):
        return self.cli("reflect", "--make-patch", "--lessons", lessons or self.lesson, "--from-dir", source or self.draft, "--output", output,
                        *extra, code=code)

    def refused(self, message, **options):
        """No proposal is saved, and nothing else in the home changes."""
        before = tree(self.home, ".wayslate-state/home.lock")
        self.patch(code=options.pop("code", 1), **options)
        self.assertRegex(self.err, message)
        self.assertEqual(tree(self.home, ".wayslate-state/home.lock"), before)

    def test_a_proposal_names_its_lessons_and_a_person_applies_it(self):
        before = tree(self.home)
        shown = self.patch()
        after = tree(self.home)
        data = after.pop("learning/proposals/index.patch")
        self.assertEqual(after, before)  # not even an object of Git
        digest = lessons.parse((self.inbox / self.lesson).read_bytes()).sha256
        self.assertTrue(data.startswith(f"X-Wayslate-Lessons: {self.lesson}:{digest}\ndiff --git a/rules/user.md".encode()))
        self.assertEqual(apply.linked_lessons(data), {self.lesson: {digest}})
        self.assertEqual(shown.splitlines()[-1], "  wayslate apply index.patch")
        self.assertIn("changes: rules/user.md\n", shown)
        self.cli("apply", "index.patch", "--yes", "--no-sync")
        self.assertIn("- Refresh the index after edits.", (self.home / "rules/user.md").read_text(encoding="utf-8"))
        self.assertTrue((self.home / "learning/applied" / self.lesson).is_file())
        self.assertFalse((self.inbox / self.lesson).exists())
        # Its name is taken now, also with another lesson.
        other = self.learn("other", "Something else.")
        self.write({"draft/rules/user.md": "# User rules\n"})
        self.refused("already in learning/applied", lessons=other)

    def test_a_new_file_an_edit_and_several_lessons(self):
        second = self.learn("second", "Another one.")
        self.write({"draft/skills/beds/SKILL.md": "---\nname: beds\n---\nDig.\n", "draft/skills/learn/SKILL.md": "---\nname: learn\n---\nWrite it.\n"})
        digest = lessons.parse((self.inbox / second).read_bytes()).sha256
        self.patch(lessons=f" {self.lesson} ,{second}:{digest.upper()},")
        self.assertEqual(self.cli("apply", "index.patch", "--yes", "--no-sync").count("archives lesson"), 2)
        self.assertEqual((self.home / "skills/beds/SKILL.md").read_text(encoding="utf-8"), "---\nname: beds\n---\nDig.\n")
        self.assertEqual((self.home / "rules/core.md").read_text(encoding="utf-8"), "# Core\n")  # the draft did not have it

    def test_a_name_that_leaves_the_folder_or_hides_is_refused(self):
        for name in ("../index.patch", "a/index.patch", "a\\index.patch", "/tmp/index.patch", "C:index.patch", ".index.patch", ".patch",
                     "a..patch", "..patch", "index.txt", "index.patch.txt", "index", "in\0dex.patch", "index.patch\n", "in dex.patch",
                     "con.patch", "NUL.x.patch", "index.patch:stream", "a" * 200 + ".patch", "\u00edndex.patch"):
            with self.subTest(name):
                self.refused("--output takes a plain file name", output=name)

    def test_no_file_is_replaced(self):
        self.patch()
        self.refused("already in learning/proposals")
        self.write({"home/learning/applied/old.patch": "x\n"})
        self.refused("already in learning/applied", output="old.patch")

    def test_links_are_refused_at_both_ends(self):
        self.write({"outside.txt": "OUTSIDE\n"})
        self.proposals.mkdir(parents=True, exist_ok=True)
        try:
            (self.proposals / "link.patch").symlink_to(self.base / "gone.patch")
            (self.draft / "link.md").symlink_to(self.base / "outside.txt")
        except OSError:
            self.skipTest("links need a privilege here")
        self.refused("already in learning/proposals", output="link.patch")
        self.assertFalse((self.base / "gone.patch").exists())
        self.refused("link.md is not a regular file")
        (self.draft / "link.md").unlink()
        (self.draft / "rules/user.md").unlink()
        (self.draft / "rules/user.md").symlink_to(self.base / "outside.txt")
        self.refused("rules/user.md is not a regular file")
        (self.inbox / "linked.md").symlink_to(self.base / "outside.txt")
        self.refused("inbox lesson filename", lessons="linked.md")
        shutil.rmtree(self.proposals)
        (self.base / "away").mkdir()
        self.proposals.symlink_to(self.base / "away", target_is_directory=True)
        self.refused("is a link", output="new.patch")
        self.assertEqual(list((self.base / "away").iterdir()), [])

    def test_every_lesson_has_to_be_in_the_inbox_as_it_was_read(self):
        self.write({"home/learning/applied/done.md": "x\n", "outside.md": "x\n"})
        for name, message in (("missing.md", "there is no lesson"), ("done.md", "there is no lesson"), ("../applied/done.md", "is not the file name"),
                              (str(self.base / "outside.md"), "is not the file name"), ("a b.md", "is not the file name"),
                              ("notes.txt", "is not the file name"), (f"{self.lesson}:{'0' * 64}", "changed since you read it"),
                              (" , ", "at least one lesson"), (f"{self.lesson},missing.md", "there is no lesson")):
            with self.subTest(name):
                self.refused(message, lessons=name)

    def test_a_secret_stops_the_proposal_and_is_not_repeated(self):
        for number, text in enumerate((f"Use {TOKEN}.\n", f"{PASSWORD}\n", "-----BEGIN RSA PRIVATE " + "KEY-----\nMIIE\n",
                                       "pay with 4111 " + "1111 1111 1111\n")):
            with self.subTest(number):
                self.write({"draft/rules/extra.md": text})
                self.refused("REJECTED: the patch could hold a secret", code=3)
                for part in (TOKEN, "Tr0ub", "MIIE", "1111"):
                    self.assertNotIn(part, self.err)
        (self.draft / "rules/extra.md").unlink()
        self.write({f"draft/skills/{TOKEN}/SKILL.md": "x\n"})  # in a name, too
        self.refused("REJECTED", code=3)

    def test_what_nobody_can_read_is_refused(self):
        for data in (b"\0\1\2" * 9, "caf\u00e9\n".encode("latin-1"), "key\n".encode("utf-16")):
            with self.subTest(data[:4]):
                self.write({"draft/rules/extra.md": data})
                self.refused("not text|not UTF-8")

    def test_lessons_decisions_and_proposals_cannot_be_forged(self):
        for name in ("learning/inbox/new.md", f"learning/inbox/{self.lesson}", "learning/applied/x.md", "learning/proposals/x.patch",
                     "learning/decisions/x/receipt-00000001.json", "Learning/Inbox/new.md", ".wayslate-state/x.json"):
            with self.subTest(name):
                self.write({f"draft/{name}": "forged\n"})
                self.refused("a proposal cannot change")
                shutil.rmtree(self.draft / name.split("/")[0])

    def test_a_file_in_the_place_of_a_folder_deletes_nothing(self):
        """What a plain folder does not have stays as it is, also when one of its names hides a folder or a file of the home."""
        self.write({"home/handoffs/garden/one.md": "Git does not know this file.\n", "home/loose.md": "Nor this one.\n"})
        for name, message in (("learning", "a proposal cannot change learning"), ("Learning", "a proposal cannot change Learning"),
                              ("skills", "skills/learn/SKILL.md would be deleted"), ("skills/learn", "skills/learn/SKILL.md would be deleted"),
                              ("rules/user.md/more.md", "rules/user.md is not a regular file"),
                              ("handoffs", "handoffs does not fit"), ("loose.md/more.md", "loose.md/more.md does not fit")):
            with self.subTest(name):
                shutil.rmtree(self.draft)
                self.write({f"draft/{name}": "Not a folder.\n"})
                self.refused(message)
        self.assertTrue((self.inbox / self.lesson).is_file())

    def test_a_clone_deletes_no_file_that_it_never_had(self):
        clone = self.base / "clone"
        self.git("clone", "-q", str(self.home), str(clone), at=self.base)
        shutil.rmtree(clone / "skills")
        self.write({"clone/skills": "Not a folder.\n"})
        self.patch(source=clone, output="own.patch")  # it had every file that this deletes
        self.write({"home/skills/beds/SKILL.md": "---\nname: beds\n---\nDig.\n"})
        self.git("add", "skills")
        self.git("commit", "-qm", "a skill that came later")
        self.refused("skills/beds/SKILL.md changed in your Wayslate home after this draft", source=clone)

    def test_a_home_whose_path_has_the_sign_between_two_paths(self):
        moved = self.base / (f'my{os.pathsep}"home"\\' if os.name == "posix" else f"my{os.pathsep}home")
        self.home.rename(moved)
        with mock.patch.dict(os.environ, WAYSLATE_HOME=str(moved)):
            self.assertIn("changes: rules/user.md\n", self.patch())
            self.assertTrue((moved / "learning/proposals/index.patch").is_file())

    def test_a_draft_without_a_change_or_in_the_wrong_place(self):
        shutil.rmtree(self.draft)
        self.write({"draft/rules/core.md": "# Core\n"})
        self.refused("has no change")
        self.refused("is not a folder", source=self.base / "nowhere")
        for source in (self.home, self.home / "rules", self.base):
            self.refused("a folder of its own", source=source)

    def test_a_clone_can_delete_and_must_not_be_out_of_date(self):
        clone = self.base / "clone"
        self.git("clone", "-q", str(self.home), str(clone), at=self.base)
        (clone / "skills/learn/SKILL.md").unlink()
        self.git("config", "user.name", "T", at=clone)
        self.learn("later", "A lesson that came after the clone.")  # it is a commit, and no reason to start again
        self.patch(source=clone, output="retire.patch")
        text = (self.proposals / "retire.patch").read_text(encoding="utf-8")
        self.assertIn("deleted file mode", text)
        self.assertEqual(text.count("diff --git"), 1)
        self.write({"clone/rules/user.md": "- Mine.\n"})
        self.cli("rules", "add", "Name the source", "--global", "--yes")
        self.refused("rules/user.md changed in your Wayslate home after this draft", source=clone, output="old.patch")
        self.git("clone", "-q", str(self.home), str(self.base / "fresh"), at=self.base)
        self.write({"fresh/rules/user.md": "- Mine.\n"})
        self.git("-c", "user.name=T", "-c", "user.email=t@example.invalid", "commit", "-qam", "edit", at=self.base / "fresh")
        self.patch(source=self.base / "fresh", output="fresh.patch")  # a commit of its own counts as well
        subprocess.run(["git", "init", "-q", str(self.base / "foreign")], check=True)
        self.write({"foreign/a.md": "x\n"})
        self.refused("does not follow from your Wayslate home", source=self.base / "foreign", output="foreign.patch")

    def test_a_copy_of_the_whole_home_only_gives_what_was_edited(self):
        self.write({"home/notes.md": "Git does not know this file.\n", "home/.wayslate-state/index.txt": "x\n"})
        shutil.rmtree(self.draft)
        shutil.copytree(self.home, self.draft, ignore=shutil.ignore_patterns(".git"))
        self.write({"draft/rules/user.md": "- Mine.\n"})
        self.assertIn("changes: rules/user.md\n", self.patch())

    def test_an_edit_in_the_home_that_nobody_saved_is_no_base(self):
        self.write({"home/rules/user.md": "# Something else\n"})
        self.refused("does not apply to your Wayslate home")

    def test_a_team_gets_the_commands_of_the_steward_and_they_work(self):
        self.write({"home/.git/wayslate-team.toml": "x = 1\n"})
        lines = [line.strip() for line in self.patch().splitlines() if line.startswith("  wayslate ")]
        digest = lessons.parse((self.inbox / self.lesson).read_bytes()).sha256
        self.assertEqual([line.split()[1:3] for line in lines], [["review", "nominate"], ["review", "decide"], ["apply", "index.patch"]])
        self.assertIn(f"--candidate {digest}", lines[2])
        import shlex
        for line in lines:
            self.cli(*shlex.split(line)[1:], *(["--yes"] if "nominate" not in line else []), *(["--no-sync"] if "apply" in line else []))
        self.assertIn("Refresh the index after edits", (self.home / "rules/user.md").read_text(encoding="utf-8"))

    def test_the_flags_of_the_two_uses_do_not_mix(self):
        for flags in (["--make-patch"], ["--make-patch", "--lessons", "a.md"], ["--output", "a.patch"], ["--lessons", "a.md"], ["--from-dir", "x"],
                      ["--make-patch", "--lessons", "a.md", "--from-dir", "x", "--output", "a.patch", "--json"]):
            self.cli("reflect", *flags, code=2)


if __name__ == "__main__":
    unittest.main()
