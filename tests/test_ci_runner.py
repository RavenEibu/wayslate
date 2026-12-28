"""Tests for the shared zipapp test cache (tests._env) and parallel CI runner (tools/dev/run_tests.py)."""
from __future__ import annotations

import contextlib
import io
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

from tests import _env

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "dev"))
import run_tests  # noqa: E402


class ZipappCacheTests(unittest.TestCase):
    def test_cached_zipapp_uses_preset_and_isolates_mutations(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            preset = base / "preset.pyz"
            preset.write_bytes(b"#!/usr/bin/env python3\nPK-synthetic-zipapp-bytes")
            with mock.patch.dict(os.environ, {"WAYSLATE_TEST_ZIPAPP": str(preset)}):
                copy_a = _env.cached_zipapp(base / "a" / "wayslate.pyz")
                copy_b = _env.cached_zipapp(base / "b" / "wayslate.pyz")
                self.assertEqual(copy_a.read_bytes(), preset.read_bytes())
                self.assertEqual(copy_b.read_bytes(), preset.read_bytes())
                # Mutating or truncating copy_a must never affect the shared preset or copy_b.
                copy_a.write_bytes(b"corrupted")
                self.assertEqual(preset.read_bytes(), b"#!/usr/bin/env python3\nPK-synthetic-zipapp-bytes")
                self.assertEqual(copy_b.read_bytes(), preset.read_bytes())

    def test_shared_zipapp_falls_back_when_preset_missing_and_builds_once(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            calls = 0

            def fake_build(output: Path) -> Path:
                nonlocal calls
                calls += 1
                output.write_bytes(b"synthetic-built-once")
                return output

            with (
                mock.patch.dict(os.environ, {"WAYSLATE_TEST_ZIPAPP": str(base / "missing.pyz")}),
                mock.patch.object(_env, "_ZIPAPP_PATH", None),
                mock.patch.object(_env, "_PRESET_ZIPAPP", ""),
            ):
                tools_dir = str(ROOT / "tools")
                if tools_dir not in sys.path:
                    sys.path.insert(0, tools_dir)
                import build_zipapp  # noqa: E402

                with mock.patch.object(build_zipapp, "build_zipapp", side_effect=fake_build):
                    first = _env.shared_zipapp()
                    second = _env.shared_zipapp()
                    copy = _env.cached_zipapp(base / "out" / "wayslate.pyz")
                self.assertEqual(calls, 1)
                self.assertEqual(first, second)
                self.assertEqual(copy.read_bytes(), b"synthetic-built-once")

    def test_shared_zipapp_survives_cleared_os_environ(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            preset = Path(td).resolve() / "preset.pyz"
            preset.write_bytes(b"preset-from-import")
            with (
                mock.patch.object(_env, "_PRESET_ZIPAPP", str(preset)),
                mock.patch.dict(os.environ, {}, clear=True),
            ):
                self.assertEqual(_env.shared_zipapp(), preset)


class ParallelRunnerTests(unittest.TestCase):
    def test_discover_files_matches_unittest_discover_on_tests_tree(self) -> None:
        discovered = run_tests.discover_files([Path("tests")], root=ROOT)
        rel_discovered = sorted(p.relative_to(ROOT / "tests").as_posix()[:-3].replace("/", ".") for p in discovered)

        suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"), pattern="test_*.py")
        mods: set[str] = set()

        def walk(node: object) -> None:
            if isinstance(node, unittest.TestSuite):
                for child in node:
                    walk(child)
            else:
                mods.add(node.__class__.__module__)

        walk(suite)
        self.assertEqual(rel_discovered, sorted(mods))

    def test_run_suite_parallel_passes_and_reports_counts(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            tdir = base / "t"
            tdir.mkdir()
            (tdir / "test_alpha.py").write_text(
                "import unittest\nclass A(unittest.TestCase):\n"
                "    def test_ok(self): self.assertEqual(1 + 1, 2)\n"
                "    @unittest.skip('demo')\n"
                "    def test_skip(self): pass\n",
                encoding="utf-8",
            )
            (tdir / "test_beta.py").write_text(
                "import sys, unittest\nclass B(unittest.TestCase):\n"
                "    def test_ok(self):\n"
                "        self.assertFalse(sys.stdin.isatty())\n",
                encoding="utf-8",
            )
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = run_tests.run_suite([tdir], jobs=2, root=base, zipapp_cache=False, top=2)
            self.assertEqual(rc, 0, out.getvalue() + err.getvalue())
            self.assertIn("OK: 3 tests (1 skipped) across 2 modules", out.getvalue())

    def test_run_suite_propagates_failure_and_rejects_empty_or_missing_dir(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            tdir = base / "t"
            tdir.mkdir()
            (tdir / "test_bad.py").write_text(
                "import unittest\nclass Bad(unittest.TestCase):\n"
                "    def test_boom(self): self.fail('expected boom')\n",
                encoding="utf-8",
            )
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = run_tests.run_suite([tdir], jobs=1, root=base, zipapp_cache=False, top=0)
            self.assertEqual(rc, 1)
            self.assertIn("expected boom", err.getvalue())
            self.assertIn("FAILED:", out.getvalue())

            empty = base / "empty"
            empty.mkdir()
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(run_tests.run_suite([empty], root=base, zipapp_cache=False), 2)
                self.assertEqual(run_tests.run_suite([base / "nope"], root=base, zipapp_cache=False), 2)

    def test_module_skip_stdout_noise_and_timeout_handling(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            tdir = base / "t"
            tdir.mkdir()
            (tdir / "test_mod_skip.py").write_text(
                "import unittest\ndef setUpModule(): raise unittest.SkipTest('os skip')\n"
                "class S(unittest.TestCase):\n    def test_x(self): pass\n",
                encoding="utf-8",
            )
            (tdir / "test_noisy.py").write_text(
                "import unittest\nclass N(unittest.TestCase):\n"
                "    def test_print(self):\n        print('Ran 50 tests in 0.1s\\nOK (skipped=9)')\n",
                encoding="utf-8",
            )
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = run_tests.run_suite([tdir], jobs=2, root=base, zipapp_cache=False, top=0)
            self.assertEqual(rc, 0, out.getvalue() + err.getvalue())
            self.assertIn("OK: 1 tests (1 skipped) across 2 modules", out.getvalue())

            slow_dir = base / "slow"
            slow_dir.mkdir()
            (slow_dir / "test_hang.py").write_text(
                "import time, unittest\nclass H(unittest.TestCase):\n    def test_sleep(self): time.sleep(5)\n",
                encoding="utf-8",
            )
            out2, err2 = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out2), contextlib.redirect_stderr(err2):
                rc2 = run_tests.run_suite([slow_dir], jobs=1, root=base, zipapp_cache=False, top=0, timeout=1)
            self.assertEqual(rc2, 1)
            self.assertIn("timed out", err2.getvalue())
            self.assertIn("test_hang.py", err2.getvalue())


if __name__ == "__main__":
    unittest.main()
