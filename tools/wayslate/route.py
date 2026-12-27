"""CLI wrapper for deterministic CONTEXT.toml project/task routing."""
import json
import sys
from pathlib import Path

from .command_index import commands_for
from .common import tools_dir, workspace_root


def _load_router():
    td = str(tools_dir())
    if td not in sys.path:
        sys.path.insert(0, td)
    import route_context
    return route_context


def register(commands):
    p = commands.add_parser("route", help="route a project or query using CONTEXT.toml")
    p.add_argument("--root", type=Path, default=Path.cwd(), help="workspace containing CONTEXT.toml")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--query", help="natural-language request to route")
    group.add_argument("--project", help="explicit registered project id")
    p.add_argument("--check", action="store_true", help="validate routing metadata and exit")
    p.add_argument("--json", action="store_true", help="emit JSON")
    p.set_defaults(run=run)


def _commands(args):
    return [{"command": command, "why": why} for command, why in commands_for(args.query or "")]


def _hint(args, err):
    """When a request names no known project, point at the documented command for the need."""
    for item in _commands(args):
        print(f"Try: {item['command']}  ({item['why']})", file=err)


def run(args, out=None, err=None):
    err = sys.stderr if err is None else err
    rc = _load_router()
    root = workspace_root(args.root)
    try:
        registry = rc.load_registry(root)
    except RuntimeError as exc:
        print(str(exc), file=err)
        _hint(args, err)
        return 2

    if args.check:
        errors = rc.check_registry(registry, root=root)
        if args.json:
            print(json.dumps({"status": "PASS" if not errors else "FAIL", "errors": errors}, indent=2), file=out)
        elif errors:
            print("ROUTING_CHECK=FAIL", file=out)
            for error in errors:
                print(f"ERROR: {error}", file=out)
        else:
            print("ROUTING_CHECK=PASS", file=out)
        return 0 if not errors else 1

    if not args.query and not args.project:
        print("wayslate route: one of --query, --project or --check is required", file=err)
        return 2

    query = args.query or args.project or ""
    try:
        if args.project:
            project_id, meta, matches = rc.explicit_project(registry, args.project)
        else:
            project_id, meta, matches = rc.resolve_project(registry, query, root=root)
        result = rc.result_for(registry, project_id, meta, matches, query, root=root)
    except (LookupError, RuntimeError) as exc:
        result = rc.unresolved_result(registry, query, exc)
        if args.json:
            print(json.dumps({**result, "commands": _commands(args)}, indent=2), file=out)
        else:
            print(str(exc), file=err)
            rc.print_specialists(result, stream=err)
            _hint(args, err)
        return 3

    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True, default=str), file=out)
    else:
        rc.print_human(result, stream=out)
    return 0
