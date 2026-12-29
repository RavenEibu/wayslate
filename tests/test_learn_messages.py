"""`wayslate learn` says why a lesson was not committed, and what is wrong with a slug."""
import subprocess
import unittest

from tests.test_021_rollout_and_cli_hardening import CliCase, git, write

from wayslate import common


class UncommittedLesson(CliCase):
    def setUp(self):
        super().setUp()
        self.cli("init-home")

    def warning(self):
        result = self.cli("learn", "kept", "-m", "Synthetic lesson.")
        self.assertEqual(len(list((self.home / "learning/inbox").glob("*-kept.md"))), 1)
        lines = [line for line in result.stderr.decode("utf-8").splitlines() if "without a Git commit" in line]
        self.assertEqual(len(lines), 1, result.stderr)
        return lines[0]

    def hook(self, script):
        write(self.home / ".git/hooks/pre-commit", "#!/bin/sh\n" + script).chmod(0o755)

    def test_what_a_hook_said_is_passed_on(self):
        self.hook("echo 'lint: two lines' >&2\necho 'and a second one' >&2\nexit 1\n")
        self.assertIn("(lint: two lines and a second one)", self.warning())

    def test_a_silent_hook_still_gets_a_reason(self):
        self.hook("exit 1\n")
        self.assertIn("(git exited with status 1)", self.warning())

    def test_a_lock_left_by_another_program(self):
        write(self.home / ".git/index.lock", "")
        self.assertIn("index.lock", self.warning())

    def test_a_signing_program_that_is_missing(self):
        git(self.home, "config", "commit.gpgsign", "true")
        git(self.home, "config", "gpg.format", "openpgp")
        git(self.home, "config", "gpg.program", "no-such-signing-program")
        self.assertIn("no-such-signing-program", self.warning())

    def test_a_committed_lesson_has_no_warning(self):
        self.assertNotIn(b"warning", self.cli("learn", "kept", "-m", "Synthetic lesson.").stderr)


class Slug(CliCase):
    def test_the_message_is_about_the_slug_and_not_the_lesson(self):
        self.cli("init-home")
        for slug in ("\u8a08\u753b", "?!", ""):
            with self.subTest(slug=slug):
                said = self.cli("learn", slug, "-m", "\u8a08\u753b\u3092\u78ba\u8a8d", code=1).stderr
                self.assertIn(b"the slug needs a letter from a to z or a digit", said)
                self.assertNotIn(b"nonempty lesson", said)
        said = self.cli("learn", "plan", input=b" \n", code=1).stderr
        self.assertIn(b"nonempty lesson", said)
        self.assertNotIn(b"slug", said)
        self.cli("learn", "plan", "-m", "\u8a08\u753b\u3092\u78ba\u8a8d")


class FailureReason(unittest.TestCase):
    def test_it_is_one_short_printable_line(self):
        error = subprocess.CalledProcessError(1, "git", stderr=b"\x1b[31mred\x1b[0m\r\n\xff" + b" word" * 200)
        reason = common.failure_reason(error)
        self.assertTrue(reason.isprintable())
        self.assertLessEqual(len(reason), 303)
        self.assertTrue(reason.endswith("..."))
        self.assertEqual(common.failure_reason(FileNotFoundError(2, "No such file", "git")), "No such file")


if __name__ == "__main__":
    unittest.main()
