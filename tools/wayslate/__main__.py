"""Entry point for python -m wayslate."""
import argparse
from contextlib import suppress
from importlib import import_module
import os
import subprocess
import sys
import threading

from . import _ensure_runtime_paths  # nothing else of the package here, see main()

EVERYDAY_COMMANDS = ("start", "ask", "learn", "apply", "check", "skills", "goal", "mcp")

HELP_EPILOG = f"""new here? "wayslate help" is a short guide by task, and "wayslate help TOPIC" explains one topic
(start, rules, skills, rag, lite, portable, mcp, autonomy)

core everyday commands ({len(EVERYDAY_COMMANDS)}):
  {", ".join(EVERYDAY_COMMANDS)}

setup, sync & team:
  upgrade, rollout, rules, connect, sync, index, init-home, init, lang, review, reflect, journal, where, gate, pr-check, hooks, fleet, team-status, route, slice, doctor, selfcheck

governance & advanced (also grouped under `wayslate gov <cmd>`):
  gov plan | thread | handoff-check | preflight | onboard | privacy-check | discover | clean | replay | route-log
"""


# A client waits for these: on every request, on every tool call, and for the MCP server before it lists its tools. Loading
# the other commands would double the time, and some of them cannot even register in a folder that was deleted.
WAITED_FOR = {"hooks": "hooks", "gate": "write_gate", "mcp": "mcp_server"}


def build_parser(*, version_only=False, command=None):
    from ._version import __version__
    parser = argparse.ArgumentParser(
        prog="wayslate",
        description="Wayslate: your knowledge, rules, and learning system for any AI.",
        epilog=HELP_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    if version_only:
        return parser

    _ensure_runtime_paths()
    if command in WAITED_FOR:
        module = import_module(f".{WAITED_FOR[command]}", __package__)
        module.register(parser.add_subparsers(required=True, metavar="<command>"))
        return parser
    from . import (
        apply,
        ask,
        check,
        clean,
        connect,
        discover,
        doctor,
        fleet,
        goal,
        handoff,
        help_cmd,
        hooks,
        index,
        init_home,
        init_project,
        journal,
        lang,
        learn,
        mcp_server,
        onboard,
        plan,
        pr_check,
        preflight,
        privacy,
        reflect,
        replay,
        selfcheck,
        review,
        rollout,
        rules,
        route,
        route_log,
        skills,
        slice_cmd,
        start,
        sync,
        team_status,
        thread,
        upgrade,
        where,
        write_gate,
    )

    commands = parser.add_subparsers(required=True, metavar="<command>")
    for command in (
        start,
        ask,
        learn,
        apply,
        check,
        skills,
        goal,
        mcp_server,
        upgrade,
        rollout,
        rules,
        connect,
        sync,
        index,
        init_home,
        init_project,
        lang,
        review,
        reflect,
        journal,
        where,
        write_gate,
        pr_check,
        hooks,
        fleet,
        team_status,
        route,
        slice_cmd,
        doctor,
        selfcheck,
        onboard,
        preflight,
        discover,
        privacy,
        plan,
        handoff,
        thread,
        clean,
        replay,
        route_log,
    ):
        command.register(commands)
    gov = commands.add_parser("gov", help="governance and advanced deterministic checks")
    gov_sub = gov.add_subparsers(required=True, metavar="<gov-command>")
    for mod in (plan, thread, handoff, preflight, onboard, privacy, discover, clean, replay, route_log):
        mod.register(gov_sub)
    help_cmd.register(commands, parser)
    return parser


def _utf8_stdio():
    """Use UTF-8 for redirected streams too, where Windows would pick the legacy code page.

    In a pipe, also write each line at once. Otherwise an error comes before the lines that led to it, and somebody who
    reads the end of the output, as an AI does, sees what looks like success.
    """
    for stream, errors in ((sys.stdin, "strict"), (sys.stdout, "replace"), (sys.stderr, "replace")):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors=errors, line_buffering=stream is not sys.stdin)
        except (OSError, ValueError):
            pass  # closed or already read by an embedding program


ANSWER_WITHIN = 7  # seconds. A client waits 10 for its guard, and then it lets the call through


def _refuse_late_call():
    """End with 2, which is what refuses. The reason may find a full disk, a closed stream or a pipe that nobody empties."""
    try:
        end = threading.Timer(1, os._exit, (2,))
        end.daemon = True
        end.start()
        print(f"The guard has no answer after {ANSWER_WITHIN} seconds, so it refuses. Try again, or split a long command into "
              "smaller steps.\nThe call did not run. Say so in your reply.", file=sys.stderr, flush=True)
    finally:
        os._exit(2)


def main():
    words = sys.argv[1:]
    guard = words[:3] == ["hooks", "run", "tool-guard"] or words[:2] == ["gate", "guard"]
    return _guard(words) if guard else _run(words)


def _guard(words):
    """Run a guard. A client lets a tool call through unless its guard exits with 2, so whatever goes wrong ends that way: a
    module that an unfinished upgrade left out, a wait for the files of the archive, or nobody there to read the reason."""
    clock = threading.Timer(ANSWER_WITHIN, _refuse_late_call)
    clock.daemon = True
    clock.start()
    try:
        if not _run(words):
            return 0
    except Exception as error:  # noqa: BLE001
        with suppress(OSError, ValueError):
            print(f"wayslate: the guard could not start. {type(error).__name__}: {error}", file=sys.stderr)
    finally:
        clock.cancel()
    try:
        if sys.stderr:
            sys.stderr.flush()
    except (OSError, ValueError):
        os._exit(2)  # Python itself would end with 120 here
    return 2


def _run(words):
    _utf8_stdio()
    try:
        parser = build_parser(version_only=words == ["--version"], command=words[0] if words else None)
        args = parser.parse_args(words or ["help"])
        code = args.run(args)
        return code if words else 2  # `wayslate` alone shows the guide, and still says that no command was given
    except KeyboardInterrupt:
        print("\nwayslate: stopped", file=sys.stderr)
        return 130
    except subprocess.CalledProcessError as error:
        if error.stderr:
            print(error.stderr.decode("utf-8", errors="replace").strip(), file=sys.stderr)
        return error.returncode
    except KeyError as error:
        # pwd.getpwuid() reports a user ID without a passwd entry this way. Other lookups are bugs.
        if "getpwuid" not in str(error):
            raise
        print("wayslate: the current user ID has no passwd entry. Run as a named user or add one", file=sys.stderr)
        return 1
    except Exception as error:  # noqa: BLE001
        database = sys.modules.get("sqlite3")  # only the commands that use the index load it
        if not isinstance(error, (OSError, ValueError, RuntimeError, *([database.Error] if database else []))):
            raise
        print(f"wayslate: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
