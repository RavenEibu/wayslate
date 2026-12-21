import json
from pathlib import Path
import tempfile
import time
import unittest
from tools.wayslate.write_gate import check_message, consume, receipt


class Gate(unittest.TestCase):
    def test_scope_expiry_and_reuse(self):
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder)
            request = ["root", "branch", "head", "edit", ["file"]]
            for ttl in (60, -1):
                receipt(state, request).write_text(json.dumps(dict(request=request, expires=time.time()+ttl)))
                with self.assertRaises(FileNotFoundError):
                    consume(state, request + ["other"])
                if ttl > 0:
                    consume(state, request)
                else:
                    with self.assertRaises(ValueError):
                        consume(state, request)
                with self.assertRaises(FileNotFoundError):
                    consume(state, request)

    def test_footers(self):
        check_message("Add documentation")
        for footer in ("Co-Authored-By: bot", "Generated with tools", "AI-Assisted: yes"):
            with self.assertRaises(ValueError):
                check_message("Add documentation\n\n" + footer)

    def test_real_repository(self):
        import subprocess
        from tools.wayslate.write_gate import intent
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            subprocess.run(["git", "init", "-q", "-b", "test", folder], check=True)
            subprocess.run(["git", "-C", folder, "-c", "user.name=Test", "-c",
                            "user.email=test@example.invalid", "commit", "-qm", "seed", "--allow-empty"], check=True)
            self.assertEqual(intent(root, "edit", ["file"])[-1], ["file"])
            for unsafe in ("../escape", ".git/config"):
                with self.assertRaises(ValueError):
                    intent(root, "edit", [unsafe])
            before = intent(root, "commit", [])
            (root / "file").write_text("changed")
            subprocess.run(["git", "-C", folder, "add", "file"], check=True)
            self.assertNotEqual(intent(root, "commit", []), before)

    def test_exactly_one_concurrent_claim(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        with tempfile.TemporaryDirectory() as folder:
            state = Path(folder)
            request = ["root", "branch", "head", "edit", ["file"]]
            receipt(state, request).write_text(json.dumps(dict(request=request, expires=time.time()+60)))
            barrier = Barrier(2)

            def claim():
                barrier.wait(timeout=5)
                try:
                    consume(state, request)
                    return True
                except FileNotFoundError:
                    return False

            with ThreadPoolExecutor(max_workers=2) as pool:
                results = [pool.submit(claim) for _ in range(2)]
                self.assertCountEqual([f.result() for f in results], [True, False])
