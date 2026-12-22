"""Local shadow learning. A decision never applies or moves a lesson."""
import argparse
import hashlib
import json
import re
import sys
from contextlib import nullcontext
from pathlib import Path
from datetime import datetime, timezone

from .common import atomic_write, author, home, locked
from .contracts import encoded, schema, validate
from .lessons import lesson_path, parse as parse_lesson


def _enum(contract, field):
    """Load choices only when this review argument is actually supplied."""
    def parse(value):
        choices = schema(contract)["properties"][field]["enum"]
        if value not in choices:
            raise argparse.ArgumentTypeError(f"expected one of {', '.join(choices)}")
        return value
    return parse


def register(commands):
    p = commands.add_parser("review", help="triage captured lessons")
    p.set_defaults(run=run)
    sub = p.add_subparsers(dest="action", required=True)
    list_cmd = sub.add_parser("list")
    list_cmd.add_argument("--inbox", action="store_true", help="include un-nominated inbox lessons alongside nominated candidates")
    nominate = sub.add_parser("nominate")
    nominate.add_argument("lesson", help="captured inbox filename")
    nominate_help = {
        "origin": "candidate origin (AI_DETECTED, HUMAN_NOMINATED, JOINT_CONFIRMED, REAL_REGRESSION)",
        "ownership_level": "scope level (PROJECT, DOMAIN_GENERAL, FRAMEWORK)",
        "severity": "impact severity (HIGH, LOW)",
    }
    for field in ("origin", "ownership_level", "severity"):
        nominate.add_argument("--" + field.replace("_", "-"), required=True,
                              type=_enum("learning-candidate", field), help=nominate_help[field])
    decide = sub.add_parser("decide")
    decide.add_argument("candidate_id")
    decide.add_argument(
        "decision",
        type=_enum("steward-decision", "decision"),
        help="steward disposition (APPROVE_FOR_PROMOTION, KEEP_LOCAL, DOMAIN_SPECIFIC, ALREADY_SOLVED_UPSTREAM, NEEDS_MORE_EVIDENCE, REWORK_GENERALIZATION, REJECT)",
    )
    decide.add_argument("--patch", type=Path, help="bind this decision to the exact proposal bytes")
    decide.add_argument("--reason", required=True)
    decide.add_argument("--yes", "-y", action="store_true",
                        help="skip the terminal prompt because the human already confirmed this exact decision")
    sub.add_parser("history").add_argument("candidate_id")


def record(path, contract, **fields):
    data = validate(contract, dict(version=1, at=datetime.now(timezone.utc).isoformat(), **fields))
    if path.exists() or path.is_symlink():
        raise ValueError("record already exists")
    atomic_write(path, encoded(data))
    return data


def confirm(chain, args, binding):
    """Ask in the terminal, or trust --yes, like `rules add`. Stdout stays reserved for the JSON record."""
    print(f"Decision: {args.decision}\nCandidate: {args.candidate_id} ({chain['candidate']['lesson']})\n"
          f"Reason: {args.reason}" + (f"\nPatch SHA-256: {binding['patch_sha256']}" if binding else ""),
          file=sys.stderr)
    if getattr(args, "yes", False):
        return True
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        raise ValueError("no terminal to confirm in. Show the human this exact decision, and pass --yes once they agree")
    try:
        answer = input("Record this decision? [y/N]: ").strip().lower()
    except EOFError:
        answer = ""
    if answer in ("y", "yes"):
        return True
    print("aborted: the decision was not recorded", file=sys.stderr)
    return False


def history(root, key):
    if not re.fullmatch("[a-f0-9]{64}", key) or (root / key).is_symlink():
        raise ValueError("invalid candidate ID")
    folder = root / key
    candidate = validate("learning-candidate", json.loads((folder / "candidate.json").read_bytes()))
    decisions = []
    if candidate["candidate_id"] != key or candidate["sha256"] != key:
        raise ValueError("candidate mismatch")
    for path in sorted(folder.glob("receipt-*.json")):
        receipt = validate("steward-decision", json.loads(path.read_bytes()))
        if receipt["candidate_id"] != key or receipt["sequence"] != len(decisions) + 1:
            raise ValueError("broken receipt chain")
        decisions.append(receipt)
    return dict(candidate=candidate, decisions=decisions)


def decisions_root():
    learning = home() / "learning"
    root = learning / "decisions"
    if learning.is_symlink() or root.is_symlink():
        raise ValueError("unsafe learning directory")
    return learning, root


def decide(args):
    """Record one decision. The question comes before the lock, so an open one holds up no other command."""
    learning, root = decisions_root()
    chain = history(root, args.candidate_id)
    proposal = None
    binding = {}
    if getattr(args, "patch", None):
        proposal = args.patch.expanduser()
        if not proposal.is_file():
            proposal = learning / "proposals" / proposal
        binding["patch_sha256"] = hashlib.sha256(proposal.read_bytes()).hexdigest()
    if not confirm(chain, args, binding):
        return None
    with locked(home() / ".wayslate-state/home.lock"):
        if history(root, args.candidate_id) != chain:
            raise ValueError("another decision about this candidate was recorded meanwhile. Nothing was saved. "
                             f"Read it with `wayslate review history {args.candidate_id}`, then decide again")
        if proposal is not None and hashlib.sha256(proposal.read_bytes()).hexdigest() != binding["patch_sha256"]:
            raise ValueError("the patch changed while it was being confirmed. Nothing was saved")
        number = len(chain["decisions"]) + 1
        return record(root / args.candidate_id / f"receipt-{number:08d}.json", "steward-decision",
                      candidate_id=args.candidate_id, sequence=number, decision=args.decision,
                      reason=args.reason, steward=author(), **binding)


def review(args):
    if args.action == "decide":
        return decide(args)
    learning, root = decisions_root()
    if args.action == "nominate":
        lesson = parse_lesson(lesson_path(learning / "inbox", args.lesson).read_bytes())
        if lesson is None or not lesson.body.strip() or not lesson.verified:
            raise ValueError("lesson digest mismatch")
        key = lesson.sha256
        if (root / key).is_symlink():
            raise ValueError("unsafe candidate directory")
        return record(root / key / "candidate.json", "learning-candidate",
                      candidate_id=key, lesson=args.lesson, sha256=key, origin=args.origin,
                      ownership_level=args.ownership_level, severity=args.severity, nominated_by=author())
    if args.action == "list":
        candidates = sorted(
            [history(root, p.parent.name) for p in root.glob("*/candidate.json")],
            key=lambda x: (x["candidate"]["severity"], x["candidate"]["candidate_id"]),
        )
        if not getattr(args, "inbox", False):
            return candidates
        inbox = learning / "inbox"
        if inbox.is_symlink():
            raise ValueError("unsafe inbox directory")
        nominated = {item["candidate"]["candidate_id"] for item in candidates}
        pending = []
        if inbox.is_dir():
            for path in sorted(inbox.glob("*.md")):
                if path.is_symlink():
                    raise ValueError("unsafe inbox lesson symlink")
                if not path.is_file():
                    continue
                raw = path.read_bytes()
                lesson = parse_lesson(raw)
                meta, body = (lesson.meta, lesson.body) if lesson else ({}, raw)
                digest = lesson.sha256 if lesson else hashlib.sha256(raw).hexdigest()
                if digest in nominated:
                    continue
                text_body = body.decode("utf-8", errors="replace")
                summary = ""
                for line in text_body.splitlines():
                    stripped = line.strip()
                    if stripped:
                        summary = stripped[:160]
                        break
                pending.append({
                    "lesson": path.name,
                    "sha256": digest,
                    "verified": bool(lesson and lesson.verified),
                    "observed_at": meta.get("observed_at", ""),
                    "provider": meta.get("provider", ""),
                    "task": meta.get("task", ""),
                    "summary": summary,
                })
        return {"candidates": candidates, "pending": pending}
    return history(root, args.candidate_id)


def run(args):
    # decide() takes the lock itself, after the human answered.
    with nullcontext() if args.action == "decide" else locked(home() / ".wayslate-state/home.lock"):
        result = review(args)
    if result is None:
        return 2
    print(json.dumps(result))
    return 0
