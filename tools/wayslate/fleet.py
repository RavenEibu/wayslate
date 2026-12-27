"""CLI adapter for the local Git fleet dashboard."""
import json
from pathlib import Path

import fleet_dashboard

from .common import home


def register(commands):
    parser = commands.add_parser("fleet", help="inspect the registered local Git repositories")
    parser.add_argument("--registry", "--config", dest="registry", type=Path, help="projects.toml path")
    parser.add_argument("--check", action="store_true", help="check coverage under git_root")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--json", action="store_true")
    output.add_argument("--markdown", action="store_true")
    parser.set_defaults(run=run)


def inventory(registry=None, *, check=False):
    """The report on the repositories of one registry, or of the usual one: ./projects.toml, then the one in the home."""
    if registry is None:
        candidate = Path.cwd() / "projects.toml"
        registry = candidate if candidate.is_file() else home() / "config" / "projects.toml"
    return fleet_dashboard.dashboard(registry.expanduser(), check=check)


def run(args):
    report = inventory(args.registry, check=args.check)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
    else:
        fleet_dashboard.print_report(report, markdown=args.markdown)
    return 0 if report.get("coverage", {}).get("ok", True) else 1
