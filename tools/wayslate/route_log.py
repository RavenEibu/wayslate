"""Record and summarize model-routing decisions."""
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

from .common import author, home, locked, positive_int
from .learn import has_secret

TYPES = ("mechanical", "explore", "multimodal-web", "impl-scoped", "debug", "impl-broad", "design-risk", "review")
VERDICTS = ("ok", "oversized", "undersized")
MODEL = re.compile(r"[A-Za-z0-9_.-]+:[A-Za-z0-9_.-]+:[A-Za-z0-9_-]+")


def register(commands):
    parser = commands.add_parser("route-log", help="record and summarize model routing")
    subcommands = parser.add_subparsers(required=True)
    log = subcommands.add_parser("log")
    log.add_argument("--model", required=True)
    log.add_argument("--type", choices=TYPES, required=True)
    log.add_argument("--risk", choices=("low", "high"), required=True)
    log.add_argument("--first-try", choices=("yes", "no"), required=True)
    log.add_argument("--verdict", choices=VERDICTS, required=True)
    log.add_argument("--escalation", default="")
    log.add_argument("--note", default="")
    log.set_defaults(run=record)
    summary = subcommands.add_parser("summary")
    summary.add_argument("--days", type=positive_int, default=14)
    summary.set_defaults(run=summarize)


def record(args):
    if any(has_secret(value) for value in (args.note, args.escalation, args.model)):
        print("REJECTED: possible secret value in routing metadata.", file=sys.stderr)
        return 3
    if not MODEL.fullmatch(args.model):
        raise ValueError("--model must be provider:model:level")
    root = home()
    path = root / "learning" / "routing.jsonl"
    row = {
        "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "user": author(), "model": args.model, "type": args.type, "risk": args.risk,
        "first_try": args.first_try == "yes", "verdict": args.verdict,
        "escalation": args.escalation, "note": args.note[:200],
    }
    with locked(root / ".wayslate-state" / "home.lock"):
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"routing logged: {args.type} · {args.model} · {args.verdict}")
    return 0


def collect(since):
    """The records since a moment, as ({(type, model): counts}, all verdicts, the numbers of unreadable rows), or None without
    a log. It prints nothing."""
    groups, totals, unreadable = defaultdict(Counter), Counter(), []
    path = home() / "learning" / "routing.jsonl"
    if not path.is_file():
        return None
    with path.open(encoding="utf-8", errors="replace") as stream:
        for number, line in enumerate(stream, 1):
            try:
                row = json.loads(line)
                timestamp = datetime.fromisoformat(row["ts"])
                kind, model, first, verdict = (row[key] for key in ("type", "model", "first_try", "verdict"))
                if (timestamp.tzinfo is None or kind not in TYPES or verdict not in VERDICTS
                        or not MODEL.fullmatch(model) or not isinstance(first, bool)):
                    raise ValueError("unexpected routing values")
            except (KeyError, TypeError, ValueError):
                unreadable.append(number)
                continue
            if timestamp >= since:
                counts = groups[kind, model]
                counts["n"] += 1
                counts["first"] += first
                counts[verdict] += 1
                totals[verdict] += 1
    return groups, totals, unreadable


def summarize(args):
    found = collect(datetime.now(timezone.utc) - timedelta(days=args.days))
    if found is None:
        print("no records yet")
        return
    groups, totals, unreadable = found
    for number in unreadable:
        print(f"warning: unreadable routing row {number}, skipped", file=sys.stderr)
    total = totals.total()
    if not total:
        print(f"no records in the last {args.days} days")
        return
    print(f"Last {args.days} days: {total} tasks · "
          + " · ".join(f"{verdict} {totals[verdict]} ({100 * totals[verdict] // total}%)" for verdict in VERDICTS))
    print(f"\n{'type':<17} {'model':<26} {'n':>3} {'1st try':>8} {'over':>5} {'under':>6}")
    for (kind, model), counts in sorted(groups.items()):
        print(f"{kind:<17} {model:<26} {counts['n']:>3} {100 * counts['first'] // counts['n']:>7}% "
              f"{counts['oversized']:>5} {counts['undersized']:>6}")
