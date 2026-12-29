"""An answer that is ready comes out even when its pack cannot be saved."""
import errno
import json
import shutil
import unittest
from unittest.mock import patch

from tests.test_021_release_retrieval import Fixture

from wayslate import ask


class UnsavedPack(Fixture):
    def setUp(self):
        super().setUp()
        self.write({"garden/a.md": "First needle.\n", "home/rules/user.md": "# Mine\n"})
        self.roots("garden")
        self.ask("needle")
        self.state = self.home / ".wayslate-state"

    def block(self):
        """A file in the place of the folder: no pack can be saved on any system, whoever runs this."""
        shutil.rmtree(self.state / "packs")
        self.write({"home/.wayslate-state/packs": "in the way\n"})

    def warnings(self, result):
        return [line for line in result.stderr.splitlines() if line.startswith("warning")]

    def test_the_question_is_answered_with_a_warning(self):
        self.block()
        self.write({"garden/b.md": "Second needle.\n"})
        for args in ((), ("--shared",)):
            with self.subTest(args=args):
                result = self.cli("ask", "needle", "--json", *args)
                self.assertEqual(self.paths(json.loads(result.stdout)), {"a.md": "CURRENT", "b.md": "CURRENT"})
                [warning] = self.warnings(result)
                self.assertIn("this pack was not saved", warning)
                self.assertNotIn(str(self.base), warning)
        self.assertIn("Second needle", self.cli("ask", "needle").stdout)

    def test_the_printed_pack_can_still_check_an_answer(self):
        self.block()
        pack = self.cli("ask", "needle", "--json").stdout
        self.write({"pack.json": pack, "answer.txt": f"One needle [{json.loads(pack)['chunks'][0]['citation']}].\n"})
        self.cli("ask", "--check", "answer.txt", "--pack", "pack.json")

    def test_a_full_disk(self):
        said = []
        full = OSError(errno.ENOSPC, "No space left on device", str(self.state / "packs/tmp1"))
        with patch.object(ask, "atomic_write", side_effect=full):
            pack = ask.ask_pack(question="needle", cwd=self.base, notify=said.append)
        self.assertEqual(self.paths(pack), {"a.md": "CURRENT"})
        self.assertEqual(said, pack["warnings"])
        self.assertIn("(No space left on device)", said[0])
        self.assertNotIn(str(self.base), said[0])

    def test_saving_works_again_without_a_repair(self):
        self.block()
        self.cli("ask", "needle")
        (self.state / "packs").unlink()
        result = self.cli("ask", "needle", "--json")
        self.assertEqual(self.warnings(result), [])
        self.assertTrue((self.state / "packs" / f"{json.loads(result.stdout)['pack_id']}.json").is_file())


if __name__ == "__main__":
    unittest.main()
