#!/usr/bin/env python3
"""Parallel stdlib unittest runner for CI and local verification.

Lives under tools/dev/ so it is excluded from wheels, sdists, and wayslate.pyz.
Runs each discovered test module in its own isolated subprocess across runner cores,
optionally pre-building a single shared wayslate.pyz (WAYSLATE_TEST_ZIPAPP) that
tests copy via tests._env.cached_zipapp() instead of rebuilding the archive dozens
of times.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import fnmatch
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
RAN_RE = re.compile(r"^Ran (\d+) tests? in ", re.M)
FOOTER_RE = re.compile(r"^(?:OK|FAILED|NO TESTS RAN)\s*(?:\(([^)]*)\))?\s*$", re.M)
SKIPPED_RE = re.compile(r"\bskipped=(\d+)\b")
ZIPAPP_MARKERS = ("cached_zipapp", "shared_zipapp", "_matrix")

# Measured slowest files start first (LPT scheduling) to minimize parallel tail latency.
SLOW_FIRST = (
    "test_profile_matrix.py",
    "test_closed_loop_rules.py",
    "test_e2e_journeys.py",
    "test_021_profiles_and_help.py",
    "test_examples_and_release_audit.py",
    "test_021_release_retrieval.py",
    "test_021_release_workspace.py",
    "test_hooks_wiring.py",
    "test_pi_extension.py",
    "test_selfcheck.py",
    "test_auto_update.py",
    "test_021_edge_fixes.py",
    "test_hooks.py",
    "test_automatic_rules.py",
    "test_cli.py",
    "test_team.py",
)
SLOW_RANK = {name: idx for idx, name in enumerate(SLOW_FIRST)}


def discover_files(start_dirs: list[Path], pattern: str = "test_*.py", *, root: Path = ROOT) -> list[Path]:
    """Discover test files following unittest's package rules (direct files + subpackages with __init__.py)."""
    root = root.resolve()
    found: list[Path] = []
    seen: set[Path] = set()

    def walk(directory: Path) -> None:
        for entry in sorted(directory.iterdir()):
            if entry.name.startswith(".") or entry.name == "__pycache__":
                continue
            if entry.is_file() and fnmatch.fnmatch(entry.name, pattern):
                resolved = entry.resolve()
                if resolved not in seen:
                    seen.add(resolved)
                    found.append(resolved)
            elif entry.is_dir() and (entry / "__init__.py").is_file():
                walk(entry)

    for raw in start_dirs:
        target = raw if raw.is_absolute() else (root / raw)
        if not target.is_dir():
            raise FileNotFoundError(f"test directory does not exist: {raw}")
        walk(target.resolve())
    return found


def schedule_files(files: list[Path]) -> list[Path]:
    """Order slowest / largest test modules first to avoid long straggler tails."""
    return sorted(
        files,
        key=lambda p: (SLOW_RANK.get(p.name, len(SLOW_FIRST)), -p.stat().st_size, p.as_posix()),
    )


def module_argv(path: Path, *, root: Path = ROOT) -> list[str]:
    """Build the unittest command for one test file (dotted module when importable, else discover)."""
    resolved = path.resolve()
    root_resolved = root.resolve()
    try:
        rel = resolved.relative_to(root_resolved)
    except ValueError:
        return [sys.executable, "-m", "unittest", "discover", "-s", str(resolved.parent), "-p", resolved.name]
    parts = (*rel.parent.parts, rel.stem)
    if parts and all(part.isidentifier() for part in parts):
        return [sys.executable, "-m", "unittest", ".".join(parts)]
    return [sys.executable, "-m", "unittest", "discover", "-s", str(resolved.parent), "-p", resolved.name]


def _needs_zipapp(files: list[Path]) -> bool:
    for path in files:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if any(marker in text for marker in ZIPAPP_MARKERS):
            return True
    return False


def _parse_counts(stderr: str) -> tuple[int, int]:
    """Parse only unittest's final summary footer from stderr."""
    matches = list(RAN_RE.finditer(stderr))
    if not matches:
        return 0, 0
    last = matches[-1]
    ran = int(last.group(1))
    footer = FOOTER_RE.search(stderr, last.end())
    skipped = 0
    if footer and footer.group(1):
        skip_match = SKIPPED_RE.search(footer.group(1))
        if skip_match:
            skipped = int(skip_match.group(1))
    return ran, skipped


def _run_one(path: Path, *, root: Path, env: dict[str, str], timeout: int | None = None) -> dict[str, object]:
    argv = module_argv(path, root=root)
    t0 = time.monotonic()
    timed_out = False
    try:
        proc = subprocess.run(
            argv,
            cwd=str(root),
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout if timeout and timeout > 0 else None,
        )
        returncode = proc.returncode
        stdout = proc.stdout or ""
        stderr = proc.stderr or ""
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        returncode = 124
        stdout = exc.stdout if isinstance(exc.stdout, str) else (exc.stdout.decode("utf-8", "replace") if exc.stdout else "")
        stderr = exc.stderr if isinstance(exc.stderr, str) else (exc.stderr.decode("utf-8", "replace") if exc.stderr else "")
        stderr = f"{stderr}\nTIMEOUT after {timeout}s".lstrip("\n")
    elapsed = time.monotonic() - t0
    combined = stdout + ("\n" if stdout and stderr else "") + stderr
    ran, skipped = (0, 0) if timed_out else _parse_counts(stderr)
    try:
        label = path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        label = str(path)
    return {
        "label": label,
        "returncode": returncode,
        "timed_out": timed_out,
        "elapsed": elapsed,
        "ran": ran,
        "skipped": skipped,
        "output": combined,
    }


def _positive_int(value: str) -> int:
    try:
        parsed = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"must be a positive integer: {value!r}") from exc
    if parsed < 1:
        raise argparse.ArgumentTypeError(f"must be >= 1: {parsed}")
    return parsed


def run_suite(
    start_dirs: list[Path],
    *,
    pattern: str = "test_*.py",
    jobs: int | None = None,
    root: Path = ROOT,
    zipapp_cache: bool = True,
    top: int = 10,
    timeout: int = 600,
) -> int:
    root = root.resolve()
    try:
        files = discover_files(start_dirs, pattern=pattern, root=root)
    except FileNotFoundError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    if not files:
        print(f"ERROR: no test files matching {pattern!r} found under {[str(d) for d in start_dirs]}", file=sys.stderr)
        return 2

    workers = jobs or max(1, min(os.cpu_count() or 2, 8))
    workers = min(workers, len(files))
    ordered = schedule_files(files)

    env = dict(os.environ)
    existing_pp = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = f"{root}{os.pathsep}{existing_pp}" if existing_pp else str(root)
    env["PYTHONUTF8"] = "1"

    zipapp_dir: Path | None = None
    t_start = time.monotonic()
    results: list[dict[str, object]] = []
    try:
        if zipapp_cache and not env.get("WAYSLATE_TEST_ZIPAPP") and _needs_zipapp(ordered):
            tools_dir = str(root / "tools")
            if tools_dir not in sys.path:
                sys.path.insert(0, tools_dir)
            import build_zipapp  # noqa: PLC0415

            zipapp_dir = Path(tempfile.mkdtemp(prefix="wayslate-ci-zipapp-"))
            pyz = build_zipapp.build_zipapp(zipapp_dir / "wayslate.pyz")
            env["WAYSLATE_TEST_ZIPAPP"] = str(pyz)

        pool = ThreadPoolExecutor(max_workers=workers)
        try:
            futures = [pool.submit(_run_one, path, root=root, env=env, timeout=timeout) for path in ordered]
            for fut in as_completed(futures):
                res = fut.result()
                results.append(res)
                if res["returncode"] != 0:
                    tag = "TIMEOUT" if res["timed_out"] else f"exit {res['returncode']}"
                    print(f"FAIL: {res['label']} ({res['elapsed']:.1f}s, {tag})", flush=True)
        except KeyboardInterrupt:
            pool.shutdown(wait=False, cancel_futures=True)
            print("\nINTERRUPTED: cancelled queued test modules", file=sys.stderr)
            return 130
        else:
            pool.shutdown(wait=True)
    finally:
        if zipapp_dir is not None:
            shutil.rmtree(zipapp_dir, ignore_errors=True)

    wall = time.monotonic() - t_start
    total_ran = sum(int(r["ran"]) for r in results)
    total_skipped = sum(int(r["skipped"]) for r in results)
    serial_sum = sum(float(r["elapsed"]) for r in results)
    failures = [r for r in results if r["returncode"] != 0 or (int(r["ran"]) == 0 and int(r["skipped"]) == 0)]

    for fail in sorted(failures, key=lambda r: str(r["label"])):
        reason = "timed out" if fail["timed_out"] else (f"exit {fail['returncode']}" if fail["returncode"] != 0 else "0 tests ran")
        print(f"\n=== FAIL: {fail['label']} ({reason}) ===", file=sys.stderr)
        print(str(fail["output"]).rstrip(), file=sys.stderr)

    if top > 0:
        print("\nSlowest modules:")
        for r in sorted(results, key=lambda item: float(item["elapsed"]), reverse=True)[:top]:
            print(f"  {float(r['elapsed']):6.1f}s  {r['label']} ({r['ran']} tests)")

    skip_note = f" ({total_skipped} skipped)" if total_skipped else ""
    status = "FAILED" if failures else "OK"
    print(
        f"\n{status}: {total_ran} tests{skip_note} across {len(results)} modules "
        f"in {wall:.1f}s ({workers} workers, sum {serial_sum:.1f}s)"
    )
    if failures:
        print(f"Failing modules ({len(failures)}): {', '.join(sorted(str(f['label']) for f in failures))}", file=sys.stderr)
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Wayslate unittest suites in parallel with shared zipapp caching.")
    parser.add_argument(
        "-s",
        "--start-dir",
        action="append",
        type=Path,
        dest="start_dirs",
        help="directory to discover test files in (repeatable; default: tests)",
    )
    parser.add_argument("-p", "--pattern", default="test_*.py", help="filename glob pattern (default: test_*.py)")
    parser.add_argument("-j", "--jobs", type=_positive_int, default=None, help="worker count (default: min(cpu_count, 8))")
    parser.add_argument("--no-zipapp-cache", action="store_true", help="disable pre-building a shared wayslate.pyz")
    parser.add_argument("--top", type=int, default=10, help="show top N slowest modules (0 to hide; default: 10)")
    parser.add_argument("--timeout", type=int, default=600, help="per-module timeout in seconds (0 disables; default: 600)")
    args = parser.parse_args(argv)
    return run_suite(
        args.start_dirs or [Path("tests")],
        pattern=args.pattern,
        jobs=args.jobs,
        zipapp_cache=not args.no_zipapp_cache,
        top=args.top,
        timeout=args.timeout,
    )


if __name__ == "__main__":
    raise SystemExit(main())
