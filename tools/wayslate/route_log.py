"""Record and summarize model-routing decisions."""
import json
import math
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

from .common import author, home, locked, positive_int
from .learn import has_secret

TYPES = ("mechanical", "explore", "multimodal-web", "impl-scoped", "debug", "impl-broad", "design-risk", "review")
VERDICTS = ("ok", "oversized", "undersized")
MODEL = re.compile(r"[A-Za-z0-9_.-]+:[A-Za-z0-9_.-]+:[A-Za-z0-9_-]+")
INSTANCE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,30}:[a-z0-9][a-z0-9._-]{0,30}$")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def register(commands):
    parser = commands.add_parser("route-log", help="record and summarize model routing")
    subcommands = parser.add_subparsers(required=True)
    log = subcommands.add_parser("log")
    log.add_argument("--model", required=True)
    log.add_argument("--type", choices=TYPES, required=True)
    log.add_argument("--risk", choices=("low", "high"), required=True)
    log.add_argument("--first-try", choices=("yes", "no"), required=True)
    log.add_argument("--verdict", choices=VERDICTS, required=True)
    log.add_argument("--instance", default="")
    log.add_argument("--quota-5h", dest="quota_5h", type=float)
    log.add_argument("--quota-7d", dest="quota_7d", type=float)
    log.add_argument("--rerouted-from", dest="rerouted_from", default="")
    log.add_argument("--settle-quota", dest="settle_quota", action="store_true")
    log.add_argument("--quota-bucket", dest="quota_bucket", choices=("default", "3p"), default="default")
    log.add_argument("--task-id", dest="task_id", default="")
    log.add_argument("--quota-config", dest="quota_config")
    log.add_argument("--escalation", default="")
    log.add_argument("--note", default="")
    log.set_defaults(run=record)
    summary = subcommands.add_parser("summary")
    summary.add_argument("--days", type=positive_int, default=14)
    summary.add_argument("--by-instance", dest="by_instance", action="store_true")
    summary.set_defaults(run=summarize)


def _check_pct(name, val):
    if val is not None and (not math.isfinite(val) or val < 0 or val > 100):
        raise ValueError(f"{name} must be in [0, 100]")


def record(args):
    task_id = getattr(args, "task_id", "") or ""
    quota_bucket = getattr(args, "quota_bucket", "default") or "default"
    fields = (args.note, args.escalation, args.model, args.instance, args.rerouted_from, task_id)
    if any(value and has_secret(value) for value in fields):
        print("REJECTED: possible secret value in routing metadata (value omitted).", file=sys.stderr)
        return 3
    if any(value and EMAIL.search(value) for value in fields):
        print("REJECTED: possible email address in routing metadata (value omitted).", file=sys.stderr)
        return 3
    if not MODEL.fullmatch(args.model):
        raise ValueError("--model must be provider:model:level")
    if args.instance and (not INSTANCE.fullmatch(args.instance) or ".." in args.instance):
        raise ValueError("--instance must be provider:label, e.g. claude:primary")
    if args.rerouted_from and (not INSTANCE.fullmatch(args.rerouted_from) or ".." in args.rerouted_from):
        raise ValueError("--rerouted-from must be provider:label, e.g. claude:primary")
    if args.settle_quota and not args.instance:
        raise ValueError("--settle-quota requires --instance")
    _check_pct("--quota-5h", args.quota_5h)
    _check_pct("--quota-7d", args.quota_7d)

    root = home()
    path = root / "learning" / "routing.jsonl"
    row = {
        "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "user": author(), "model": args.model, "type": args.type, "risk": args.risk,
        "first_try": args.first_try == "yes", "verdict": args.verdict,
        "escalation": args.escalation, "note": args.note[:200],
    }
    if args.instance:
        row["instance"] = args.instance
    if args.quota_5h is not None:
        row["quota_5h"] = round(args.quota_5h, 2)
    if args.quota_7d is not None:
        row["quota_7d"] = round(args.quota_7d, 2)
    if args.rerouted_from:
        row["rerouted_from"] = args.rerouted_from
    with locked(root / ".wayslate-state" / "home.lock"):
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
    extra = f" · {args.instance}" if args.instance else ""
    print(f"routing logged: {args.type} · {args.model}{extra} · {args.verdict}")
    if args.settle_quota:
        import io
        from . import quota

        q_out, q_err = io.StringIO(), io.StringIO()
        try:
            rc = quota.settle_instance(
                args.instance,
                task_id=task_id,
                bucket=quota_bucket,
                config_path=args.quota_config,
                out=q_out,
                err=q_err,
            )
        except Exception as exc:  # noqa: BLE001
            print(f"warning: routing logged, but quota settlement failed: {exc}", file=sys.stderr)
            return 1
        if rc != 0:
            detail = (q_err.getvalue() or q_out.getvalue()).strip().splitlines()[:1]
            msg = detail[0] if detail else f"exit {rc}"
            print(f"warning: routing logged, but quota settlement failed: {msg}", file=sys.stderr)
            return 1
    return 0


def _collect_details(since, *, by_instance=False):
    """Internal collector returning (groups, totals, unreadable, rerouted) or None."""
    groups, totals, unreadable, rerouted = defaultdict(Counter), Counter(), [], 0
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
                inst = row.get("instance") or "-"
                key = (kind, inst, model) if by_instance else (kind, model)
                counts = groups[key]
                counts["n"] += 1
                counts["first"] += first
                counts[verdict] += 1
                totals[verdict] += 1
                if row.get("rerouted_from"):
                    rerouted += 1
    return groups, totals, unreadable, rerouted


def collect(since):
    """The records since a moment, as ({(type, model): counts}, all verdicts, the numbers of unreadable rows), or None without
    a log. It prints nothing."""
    found = _collect_details(since, by_instance=False)
    if found is None:
        return None
    groups, totals, unreadable, _ = found
    return groups, totals, unreadable


def summarize(args):
    by_instance = bool(getattr(args, "by_instance", False))
    found = _collect_details(datetime.now(timezone.utc) - timedelta(days=args.days), by_instance=by_instance)
    if found is None:
        print("no records yet")
        return
    groups, totals, unreadable, rerouted = found
    for number in unreadable:
        print(f"warning: unreadable routing row {number}, skipped", file=sys.stderr)
    total = totals.total()
    if not total:
        print(f"no records in the last {args.days} days")
        return
    rr_note = f" · rerouted {rerouted}" if rerouted else ""
    print(f"Last {args.days} days: {total} tasks · "
          + " · ".join(f"{verdict} {totals[verdict]} ({100 * totals[verdict] // total}%)" for verdict in VERDICTS)
          + rr_note)
    if by_instance:
        print(f"\n{'type':<17} {'instance':<16} {'model':<26} {'n':>3} {'1st try':>8} {'over':>5} {'under':>6}")
        for (kind, inst, model), counts in sorted(groups.items()):
            print(f"{kind:<17} {inst:<16} {model:<26} {counts['n']:>3} {100 * counts['first'] // counts['n']:>7}% "
                  f"{counts['oversized']:>5} {counts['undersized']:>6}")
    else:
        print(f"\n{'type':<17} {'model':<26} {'n':>3} {'1st try':>8} {'over':>5} {'under':>6}")
        for (kind, model), counts in sorted(groups.items()):
            print(f"{kind:<17} {model:<26} {counts['n']:>3} {100 * counts['first'] // counts['n']:>7}% "
                  f"{counts['oversized']:>5} {counts['undersized']:>6}")
