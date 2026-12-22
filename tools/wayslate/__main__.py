"""Entry point for python -m wayslate."""
import argparse
import sqlite3
import subprocess
import sys

from . import _ensure_runtime_paths
from ._version import __version__

EVERYDAY_COMMANDS = ("start", "ask", "learn", "apply", "check", "skills", "goal", "mcp")

HELP_EPILOG = f"""core everyday commands ({len(EVERYDAY_COMMANDS)}):
  start          guided one-command setup for a new user and project
  ask            query your repositories and assemble a cited context pack
  learn          capture a verified lesson (human-approved before becoming a rule)
  apply          preview, confirm, and commit an approved proposal patch
  check          verify repository health (manifest, routing, lint, doctor)
  skills         list, activate, retire, or install skills
  goal           manage long-running stop-hook goals
  mcp            run the stdlib MCP server or install it into your AI client

setup, sync & team:
  upgrade, rollout, rules, sync, index, init-home, init, lang, review, where, gate, fleet, team-status, route, slice, doctor

governance & advanced (also grouped under `wayslate gov <cmd>`):
  gov plan | thread | handoff-check | preflight | onboard | privacy-check | discover | clean | replay | route-log
"""


def build_parser(*, version_only=False):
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
    from . import (
        apply,
        ask,
        check,
        clean,
        discover,
        doctor,
        fleet,
        goal,
        handoff,
        index,
        init_home,
        init_project,
        lang,
        learn,
        mcp_server,
        onboard,
        plan,
        preflight,
        privacy,
        replay,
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
        sync,
        index,
        init_home,
        init_project,
        lang,
        review,
        where,
        write_gate,
        fleet,
        team_status,
        route,
        slice_cmd,
        doctor,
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
    return parser


def _utf8_stdio():
    """Use UTF-8 for redirected streams too, where Windows would pick the legacy code page."""
    for stream, errors in ((sys.stdin, "strict"), (sys.stdout, "replace"), (sys.stderr, "replace")):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors=errors)
        except (OSError, ValueError):
            pass  # closed or already read by an embedding program


def main():
    _utf8_stdio()
    try:
        parser = build_parser(version_only=sys.argv[1:] == ["--version"])
        args = parser.parse_args()
        return args.run(args)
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
    except (OSError, ValueError, RuntimeError, sqlite3.Error) as error:
        print(f"wayslate: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
