import argparse
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from wayslate import learn, review


class StewardReview(unittest.TestCase):
    def setUp(self):
        root = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, WAYSLATE_HOME=root, WAYSLATE_HUMAN="owner"))
        self.learning = Path(root) / "learning"
        self.parser = argparse.ArgumentParser()
        commands = self.parser.add_subparsers()
        learn.register(commands)
        review.register(commands)
        with patch("sys.stdin", io.StringIO("Verify a readback.")), redirect_stderr(io.StringIO()):
            args = self.parser.parse_args(["learn", "readback"])
            with redirect_stdout(io.StringIO()):
                self.assertEqual(args.run(args), 0)
        self.lesson = next((self.learning / "inbox").glob("*.md"))

    def invoke(self, *argv):
        args = self.parser.parse_args(["review", *argv])
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(args.run(args), 0)
        return json.loads(out.getvalue())

    def nominate(self):
        return self.invoke("nominate", self.lesson.name, "--origin", "REAL_REGRESSION",
                           "--ownership-level", "DOMAIN_GENERAL", "--severity", "HIGH")

    def test_genealogy(self):
        candidate = self.nominate()
        key = candidate["candidate_id"]
        self.assertEqual(self.invoke("list"), [dict(candidate=candidate, decisions=[])])
        first = self.invoke("decide", key, "NEEDS_MORE_EVIDENCE", "--reason", "repeat", "--yes")
        second = self.invoke("decide", key, "APPROVE_FOR_PROMOTION", "--reason", "reproduced", "--yes")
        self.assertEqual(self.invoke("history", key), dict(candidate=candidate, decisions=[first, second]))
        self.assertEqual(second["sequence"], 2)
        self.assertTrue(self.lesson.is_file())
        self.assertFalse(list((self.learning / "applied").glob("*")))
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.nominate()

    def test_tamper_and_traversal(self):
        self.lesson.write_bytes(self.lesson.read_bytes() + b"changed")
        with self.assertRaisesRegex(ValueError, "digest"):
            self.nominate()
        with self.assertRaisesRegex(ValueError, "invalid candidate"):
            self.invoke("history", "..")
