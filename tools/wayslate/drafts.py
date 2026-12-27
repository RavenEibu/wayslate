"""Review a draft for terms a person or an audience must not see, without ever printing a term.

Terms come from the merged hardening controls (personal and project). Matching folds case and accents and needs
whole words. Card numbers, private keys, tokens and literal passwords are found without any setup. A hook may block a
draft, but at most once per turn, so a reply is never held in a loop.
"""
from contextlib import suppress
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re
import sys
import time

from . import controls
from .common import event_folder, tools_dir
from .hook_clients import STOP_DECISIONS as DECISIONS, canonical

DRAFT_KEYS = ("last_assistant_message", "lastAssistantMessage", "prompt_response", "draft", "message", "text")
TURN_KEYS = ("session_id", "sessionId", "conversationId", "turn_id", "turnId", "transcript_path", "transcriptPath")
MAX_DRAFT = 1_000_000
TRANSCRIPT_KEYS = ("transcript_path", "transcriptPath")
MAX_TRANSCRIPT = 20_000_000


@lru_cache(maxsize=1)  # a scan asks once for every line
def _router():
    folder = str(tools_dir())
    if folder not in sys.path:
        sys.path.insert(0, folder)
    import route_context
    return route_context


def hits(text, terms):
    """Return [(fingerprint, line number)] for every term present, never the term itself."""
    if len(text) > MAX_DRAFT:
        raise ValueError("Draft is too large to review")
    router = _router()
    patterns = [(controls.fingerprint(t), re.compile(router.phrase_pattern(router.normalize(t))))
                for t in terms if router.normalize(t)]
    found = []
    for number, line in enumerate(text.splitlines(), 1):
        folded = router.normalize(line)
        found += [(fp, number) for fp, pattern in patterns if pattern.search(folded)]
    return found


def terms_for(project, audience, home=None):
    merged = controls.effective(project, home)
    return sorted({*merged["deny_terms"], *merged["audience"].get(audience, [])}) if audience else merged["deny_terms"]


def require_layer(project, audience):
    """A file or audience a person named must exist: a typing mistake must not pass for a clean draft."""
    if project is None:
        return
    if not Path(project).is_file():
        raise ValueError("The --project file does not exist")
    if audience and audience not in controls.effective(project)["audience"]:
        raise ValueError("No controls define this --audience")


def _read(args):
    """Return (draft text, hook event or {}). Only standard input can carry an event; a file is always the draft."""
    if args.file:
        return args.file.read_text(encoding="utf-8"), {}
    raw = sys.stdin.read()
    event = {}
    if raw.lstrip().startswith("{"):
        try:
            event = json.loads(raw)
        except ValueError:
            event = {}
    if isinstance(event, dict) and event:
        draft = next((event[k] for k in DRAFT_KEYS if isinstance(event.get(k), str)), "")
        return draft or _last_reply(event), event
    return raw, {}


def _last_reply(event):
    """When the event names a transcript instead of carrying the reply, read the last assistant message from it."""
    name = next((event[k] for k in TRANSCRIPT_KEYS if isinstance(event.get(k), str)), None)
    try:
        path = Path(name) if name else None
        if path is None or not path.is_file() or path.stat().st_size > MAX_TRANSCRIPT:
            return ""
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    for line in reversed(lines):
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if not isinstance(record, dict):
            continue
        message = record.get("message") if isinstance(record.get("message"), dict) else record
        if record.get("type") in ("user", "USER_INPUT") or message.get("role") == "user":
            break  # do not cross into an earlier turn when this turn has no reply text
        if record.get("type") in ("assistant", "PLANNER_RESPONSE") or message.get("role") == "assistant":
            content = message.get("content")
            if isinstance(content, str) and content.strip():
                return content
            if isinstance(content, list):
                joined = "\n".join(part["text"] for part in content
                                   if isinstance(part, dict) and isinstance(part.get("text"), str))
                if joined.strip():
                    return joined
    return ""


def _marker(event, text, home):
    """The file that says that this turn was held, named after what the client tells about the turn."""
    keys = [str(event[k]) for k in TURN_KEYS if event.get(k)]
    basis = ("|".join(keys) or text).encode("utf-8", "replace")  # a client can cut an emoji in half
    return home / ".wayslate-state" / "draft-review" / hashlib.sha256(basis).hexdigest()[:32]


def _stop_active(event):
    if "continuationActive" in event:
        return event.get("continuationActive")
    return event.get("stop_hook_active")


def _begin_turn(event, text, home):
    """Forget the hold of the turn before. Without a turn ID, only `stop_hook_active`/`continuationActive: false` tells that a new one began."""
    if _stop_active(event) is False and not (event.get("turn_id") or event.get("turnId")):
        with suppress(OSError):
            _marker(event, text, home).unlink(missing_ok=True)


def _already_blocked(event, text, home):
    """Record that this turn was held. Return True when it already had been.

    `stop_hook_active`/`continuationActive: true` says that some hook made the model go on, and it can have been another one than this.
    """
    active = _stop_active(event)
    if active is True and not any(event.get(k) for k in TURN_KEYS):
        return True  # nothing tells one turn from the next
    marker = _marker(event, text, home)
    try:
        marker.parent.mkdir(parents=True, exist_ok=True)
        for old in marker.parent.iterdir():
            if time.time() - old.stat().st_mtime > 86_400:
                old.unlink(missing_ok=True)
        marker.touch(exist_ok=False)
    except FileExistsError:
        return True
    except OSError:
        return active is not False  # it cannot remember, so it holds only the first reply of a turn
    return False


def _allow(args):
    if DECISIONS.get(args.format) == "continue":
        print("{}")
    return 0


def _hold(args, event, text, reason):
    """Hold a reply in the client's own format, once per turn. A client reads exit 2 as "do not stop", with no end to it."""
    from .common import home
    if args.mode == "warn" or _already_blocked(event, text, home()):
        print(f"warning: {reason}", file=sys.stderr)
        return _allow(args)
    print(json.dumps({"decision": DECISIONS[args.format], "reason": reason}))
    return 0


def run(args):
    from .common import home as wayslate_home
    from .outputscan import builtin_hits  # that module imports this one
    text, event = "", {}
    try:
        text, event = _read(args)
        if event.get("terminationReason") in ("USER_CANCELED", "ERROR"):
            return _allow(args)
        _begin_turn(event, text, wayslate_home())
        require_layer(args.project, args.audience)
        terms = terms_for(args.project or controls.project_files(event_folder(event), None), args.audience)
        listed = hits(text, terms) if terms else []
        secret = builtin_hits(text)
    except (ValueError, OSError) as error:
        if args.format == "plain":
            print(f"error: {error}", file=sys.stderr)
            return 2
        return _hold(args, event, text, f"The draft was not reviewed. {error}. Tell the person")
    if not listed and not secret:
        return _allow(args)
    lines = sorted({n for _, n in listed + secret})
    shown = ", ".join(map(str, lines[:10])) + (" and more" if len(lines) > 10 else "")
    parts = [f"{len(listed)} forbidden term(s)"] if listed else []
    if secret:
        parts.append(f"{len(secret)} secret or card value(s) ({', '.join(sorted({fp.split(':')[0] for fp, _ in secret}))})")
    reason = (f"{' and '.join(parts)} found on line(s) {shown}"
              + (f" for audience {args.audience}" if args.audience else "")
              + ". Rephrase without them; do not repeat them.")
    if args.format == "plain" and args.mode != "warn":
        print(reason, file=sys.stderr)
        return 1
    return _hold(args, event, text, reason)


def add_arguments(parser):
    parser.add_argument("--file", type=Path, help="draft to review; without it a hook event or text is read from stdin")
    parser.add_argument("--audience", help="also refuse the terms listed for this audience")
    parser.add_argument("--project", type=Path, help="CONTEXT.toml with [controls] (default: the workspace's)")
    parser.add_argument("--mode", choices=("warn", "block"), default="block")
    parser.add_argument("--format", type=canonical, choices=("plain", *DECISIONS), default="plain",
                        help="plain exits 1 on a hit; a client name prints that client's block decision")
