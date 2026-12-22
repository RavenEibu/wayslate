"""Track a project's verifiable objective and answer provider stop hooks."""
import hashlib
import json
import os
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from .common import atomic_write, git_root, home, locked, positive_int


STOP_GRACE = 2.0  # seconds a timed-out check has to clean up before it is killed

# The value each client's stop hook expects when the agent should keep working.
DECISIONS = {"antigravity": "continue", "agy": "continue", "gemini-cli": "deny", "claude": "block", "codex": "block"}


def register(commands):
    parser = commands.add_parser("goal", help="track a verifiable project objective")
    subcommands = parser.add_subparsers(dest="action", required=True)
    setup = subcommands.add_parser("set")
    setup.add_argument("condition")
    setup.add_argument("--check", required=True)
    setup.add_argument("--max", type=positive_int, default=8)
    setup.add_argument("--timeout", type=positive_int, default=300)
    setup.set_defaults(run=run)
    for name in ("check", "status", "clear"):
        subcommands.add_parser(name).set_defaults(run=run)
    hook = subcommands.add_parser("stop-hook")
    hook.add_argument("--format", choices=("generic", *DECISIONS), default="generic",
                      help="client response format (generic infers it from the event)")
    hook.set_defaults(run=stop_hook)


def project(directory):
    directory = Path(directory).resolve(strict=True)
    if not directory.is_dir():
        raise ValueError("goal project must be a directory")
    return git_root(directory) or directory


def state_path(root):
    digest = hashlib.sha256(str(root).encode("utf-8")).hexdigest()
    return home() / ".wayslate-state" / "goals" / f"{digest}.json"


def load(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None


def save(path, goal):
    atomic_write(path, json.dumps(goal, ensure_ascii=False, indent=2).encode("utf-8"))


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _signal_group(process, number):
    """Send a signal to the whole group. Returns False once nothing in it is left."""
    try:
        os.killpg(process.pid, number)
        return True
    except (ProcessLookupError, PermissionError):  # macOS refuses a group that has only ended processes
        return False


def _stop_group(process):
    """End the shell and everything it started. Killing only the shell would leave the real check running."""
    if os.name == "nt":
        try:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        except OSError:
            process.kill()
    else:
        deadline = time.monotonic() + STOP_GRACE
        running = _signal_group(process, signal.SIGTERM)
        while running and time.monotonic() < deadline:
            time.sleep(0.05)
            process.poll()  # collects the shell, so that an empty group can disappear
            running = _signal_group(process, 0)
        if running:
            _signal_group(process, signal.SIGKILL)
    try:
        process.communicate(timeout=STOP_GRACE)
    except subprocess.TimeoutExpired:  # a process that left the group still holds the pipe
        if os.name != "nt":
            process.stdout.close()


def run_command(command, root, timeout):
    """Run a check in its own process group. Returns (exit code, output), with 124 after the time limit."""
    group = ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else
             {"start_new_session": True})
    process = subprocess.Popen(command, shell=True, cwd=root, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True, errors="replace", **group)
    try:
        output, _ = process.communicate(timeout=timeout)
        return process.returncode, output
    except subprocess.TimeoutExpired:
        _stop_group(process)
        return 124, f"Timed out after {timeout} seconds."
    except BaseException:  # Ctrl+C reaches only this process, not the new group
        _stop_group(process)
        raise


def run_check(goal, root, path):
    start = time.monotonic()
    code, output = run_command(goal["check"], root, goal["timeout"])
    goal["attempts"] += 1
    goal["last"] = {"ts": timestamp(), "code": code, "seconds": round(time.monotonic() - start, 1),
                    "output": "\n".join(output.strip().splitlines()[-15:])[-1500:]}
    goal["met"] = goal["last"]["ts"] if code == 0 else None
    save(path, goal)
    return code == 0


def run(args):
    root = project(Path.cwd())
    path = state_path(root)
    with locked(path.with_suffix(".lock")):
        if args.action == "set":
            if not args.condition.strip() or not args.check.strip():
                raise ValueError("goal set requires a condition and a check command")
            save(path, {
                "project": str(root), "condition": args.condition, "check": args.check,
                "max": args.max, "timeout": args.timeout, "created": timestamp(),
                "attempts": 0, "last": None, "met": None,
            })
            print(f"Objective set in {root}")
            return 0

        goal = load(path)
        if goal is None:
            print("No objective in this project.")
            return 2 if args.action == "check" else 0
        if args.action == "clear":
            path.unlink()
            print(f"Objective cleared in {root}")
            return 0
        if args.action == "status":
            state = "in progress"
            if goal["met"]:
                state = f"met {goal['met']}"
            elif goal["attempts"] >= goal["max"]:
                state = "BLOCKED (maximum reached)"
            print(f"Objective ({state}) in {root}\n  condition: {goal['condition']}\n"
                  f"  check: {goal['check']}\n  attempts: {goal['attempts']}/{goal['max']}")
            if last := goal["last"]:
                print(f"  last: code {last['code']} ({last['ts']})\n{last['output']}")
            return 0

        ok = run_check(goal, root, path)
        last = goal["last"]
        print(f"{'MET' if ok else 'NOT MET'} "
              f"(attempt {goal['attempts']}/{goal['max']}, code {last['code']}, {last['seconds']} s)")
        if not ok and last["output"]:
            print(last["output"])
        return 0 if ok else 1


def keep_working(format, event):
    if format == "generic":
        # Antigravity's events carry terminationReason. The other clients accept "block".
        format = "antigravity" if "terminationReason" in event else "claude"
    return DECISIONS[format]


def hook_response(args):
    event = json.loads(sys.stdin.read() or "{}")
    if event.get("terminationReason") in ("USER_CANCELED", "ERROR"):
        return {}
    root = project(event.get("cwd") or Path.cwd())
    path = state_path(root)
    if not path.is_file():
        return {}
    with locked(path.with_suffix(".lock")):
        goal = load(path)
        if not goal or goal["met"] or goal["attempts"] >= goal["max"]:
            return {}
        if run_check(goal, root, path):
            return {}
        last = goal["last"]
        reason = (
            f"[wayslate goal] The objective does not hold yet: {goal['condition']}\n"
            f"The check exited with code {last['code']} (attempt {goal['attempts']}/{goal['max']}).\n"
            f"{last['output']}\nKeep working toward the objective. If blocked, tell the user."
        )
        if goal["attempts"] >= goal["max"]:
            reason += "\nLast allowed attempt. Report what is blocking the objective."
        return {"decision": keep_working(args.format, event), "reason": reason}


def stop_hook(args):
    try:
        response = hook_response(args)
    except Exception:
        # Provider hooks must let the agent stop if event parsing, state, or the check fails unexpectedly.
        response = {}
    print(json.dumps(response, ensure_ascii=False))
