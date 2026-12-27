"""CLI adapter for optional host observations."""
from pathlib import Path

import host_awareness

from .common import home


def register(commands):
    parser = commands.add_parser("where", help="report configured host and peer observations")
    parser.add_argument("--config", type=Path)
    parser.add_argument("--no-network", action="store_true", help="skip all peer probes")
    parser.add_argument("--json", action="store_true")
    parser.set_defaults(run=run)


def run(args, out=None, err=None):
    return host_awareness.run(args.config, default_path=home() / "config" / "hosts.toml",
                              no_network=args.no_network, as_json=args.json, out=out, err=err)
