"""A local verification anyone can run by hand: the same gates CI runs, with the platform, Python and commit on the first line.

Standard library only, and it works from wayslate.pyz. Without --suite it exercises the installed or portable
copy end to end in a throwaway home. With --suite, inside a checkout, it also runs the unit tests CI runs.
"""
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import zipfile

from . import _version

SUITES = (("tests", ["-s", "tests", "-p", "test_*.py"]),
          ("modules/knowledge/tests", ["-s", "modules/knowledge/tests"]),
          ("modules/private-state/tests", ["-s", "modules/private-state/tests"]),
          ("modules/team/tests", ["-s", "modules/team/tests"]))
GATES = (("manifest", ["tools/manifest_check.py"]), ("site", ["tools/site/build.py", "--check"]))


def _self_command():
    running = sys.argv[0] if sys.argv else ""
    if running and zipfile.is_zipfile(running):
        return [sys.executable, running]
    return [sys.executable, "-m", "wayslate"]


def _checkout():
    root = Path(__file__).resolve().parents[2]
    return root if (root / "tests").is_dir() and (root / "tools").is_dir() else None


def commit(root):
    if root is None or not (root / ".git").exists():
        return "n/a"
    try:
        out = subprocess.run(["git", "-C", str(root), "rev-parse", "--short", "HEAD"], capture_output=True, text=True)
        dirty = subprocess.run(["git", "-C", str(root), "status", "--porcelain"], capture_output=True, text=True).stdout.strip()
        return (out.stdout.strip() or "n/a") + ("+dirty" if dirty else "")
    except OSError:
        return "n/a"


def _run(command, env, cwd=None):
    try:
        result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace",
                                env=env, cwd=cwd, timeout=1800)
    except (OSError, subprocess.SubprocessError) as error:
        return False, [f"could not run: {type(error).__name__}"]
    return result.returncode == 0, (result.stdout + result.stderr).strip().splitlines()[-3:]


def checks(suite):
    root = _checkout()
    own = _self_command()
    results = []
    with tempfile.TemporaryDirectory() as folder:
        base = Path(folder)
        env = {**os.environ, "WAYSLATE_HOME": str(base / "home"), "XDG_CACHE_HOME": str(base / "cache"),
               "PYTHONUTF8": "1"}
        if root is not None:
            env["PYTHONPATH"] = str(root / "tools") + os.pathsep + env.get("PYTHONPATH", "")
        for profile in ("lite", "full"):
            workspace = base / f"ws-{profile}"
            results.append((f"start {profile}", *_run([*own, "start", str(workspace), "--profile", profile, "--yes",
                                                      "--no-sync"], env)))
            results.append((f"check {profile}", *_run([*own, "check", str(workspace)], env)))
            results.append((f"doctor {profile}", *_run([*own, "doctor", str(workspace)], env)))
        results.append(("replay", *_run([*own, "replay"], env)))
        config = base / "client.json"
        later = (("hooks dry-run", ["hooks"], ["hooks", "install", "--client", "claude", "--config", str(config),
                                               "--portable", str(own[-1]), "--root", str(base), "--state", str(base),
                                               "--dry-run"]),
                 ("rules reload", ["rules", "reload"], ["rules", "reload", "--limit", "4000", "--workspace",
                                                        str(base / "ws-full")]),
                 ("rules card", ["rules", "card"], ["rules", "card", "--query", "ready to commit"]))
        for name, probe, arguments in later:
            # A release that lacks a feature skips its check instead of failing.
            if _run([*own, *probe, "--help"], env)[0]:
                results.append((name, *_run([*own, *arguments], env)))
        if suite and root is not None:
            for name, arguments in GATES:
                results.append((name, *_run([sys.executable, *arguments], env, cwd=root)))
            for name, arguments in SUITES:
                suite_env = {**env, "PYTHONPATH": str(root) + os.pathsep + env["PYTHONPATH"]}
                results.append((f"unittest {name}", *_run([sys.executable, "-m", "unittest", "discover", *arguments],
                                                          suite_env, cwd=root)))
        elif suite:
            results.append(("unit tests", False, ["--suite needs a checkout with tests/"]))
    return results


def run(args):
    root = _checkout()
    header = (f"platform={platform.system()} {platform.release()} {platform.machine()} "
              f"python={platform.python_version()} wayslate={_version.__version__} commit={commit(root)}")
    try:
        results = checks(args.suite)
    except Exception as error:  # a crash is a failed check, and the report still prints
        results = [("selfcheck itself", False, [f"{type(error).__name__}: {error}"])]
    failed = [name for name, ok, _ in results if not ok]
    if args.json:
        print(json.dumps({"header": header, "ok": not failed,
                          "checks": [{"name": n, "ok": ok, "tail": tail} for n, ok, tail in results]}, indent=2))
    else:
        print(f"SELFCHECK {header}")
        for name, ok, tail in results:
            print(f"  {'ok  ' if ok else 'FAIL'} {name}")
            if not ok:
                print("\n".join(f"       {line}" for line in tail))
        print(f"SELFCHECK {'PASS' if not failed else 'FAIL'} {header}")
    return 1 if failed else 0


def register(commands):
    parser = commands.add_parser("selfcheck", help="run the CI gates locally and print platform, Python and commit")
    parser.add_argument("--suite", action="store_true", help="also run the unit tests CI runs (needs a checkout)")
    parser.add_argument("--json", action="store_true")
    parser.set_defaults(run=run)
