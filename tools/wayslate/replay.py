"""CLI subcommand `wayslate replay` for F-029 behavioral regression harness."""
from __future__ import annotations

import json
import sys
from pathlib import Path

if __package__ == "wayslate":
    import replay_harness
else:
    from .. import replay_harness


FIXTURES = replay_harness.ROOT / "tests" / "replay_fixtures"


def register(commands):
    parser = commands.add_parser("replay", help="run behavioral replay regression fixtures")
    parser.add_argument(
        "dir",
        nargs="?",
        type=Path,
        default=FIXTURES,
        help="directory containing *.json replay fixture cases",
    )
    parser.add_argument("--json", action="store_true", dest="as_json", help="emit JSON output")
    parser.set_defaults(run=run)


def run(args, out=None, err=None):
    summary = replay_harness.run_replay_suite(args.dir)
    if args.as_json:
        print(json.dumps(summary, indent=2), file=out)
    else:
        status = "OK" if summary["ok"] else "FAIL"
        print(f"{status}: {summary['passed']}/{summary['total']} replay cases passed", file=out)
        for item in summary["results"]:
            if not item["ok"]:
                print(f"replay: {item['case_id']}: {'; '.join(item['errors'])}", file=sys.stderr if err is None else err)
    return 0 if summary["ok"] else 1
