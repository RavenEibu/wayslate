"""A local note of each turn, so that work cut off by a crash, a restart or a quota can be picked up again.

One line is written before the model starts and one when it ends. It is a hint for recovery, never state: CONTEXT stays
the only record of where a project is. The lines stay on this computer, readable only by their owner, and a text that
could hold a secret is left out whole. The journal is off until a person turns it on: its folder is the switch.
"""
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
import errno
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import sys
import threading
import time
import unicodedata

from .common import git, git_root, home, locked, positive_int, read_config

from modules.knowledge.secrets import has_secret, shapes

OPEN, DONE = "IN_PROGRESS", "DONE"
_WRITE_LOCK = threading.Lock()
LOCK_WAIT = 2.0
KEEP_DAYS, MAX_KEEP_DAYS, EXCERPT, MAX_TEXT = 14, 90, 240, 200_000
NO_TEXT = "no-text"  # a file with this name in the folder: note times and branches only
# Wider than the other checks, which let `password = settings.value` pass because they read code.
NAMED_VALUE = re.compile(shapes.SPOKEN_VALUE)
LOG_LINE = re.compile(r"^\W*\[LOG\][ \t]*(?!DONE\b)(\S.*)$", re.M)
NOTICE = ("JOURNAL != CONTEXT. JOURNAL != ACCEPTED_DECISION. These are notes of work, not proof that anything was saved.\n"
          "Before you continue: read CONTEXT, run `git status`, open the files, and redo only what is missing.\n")
OFF = "The journal is off. Turn it on with: wayslate journal on"


def folder():
    return home() / ".wayslate-state" / "journal"


def enabled():
    return folder().is_dir()


def workspace(directory, err=None):
    """The folder that the work is about: a code repository's companion, the nearest workspace or the Git root."""
    from .standing_rules import advising_workspace
    directory = Path(directory).expanduser().resolve()
    return advising_workspace(directory, err) or git_root(directory) or directory


# ---- config/journal.toml. A hook reads it with every prompt, so a mistake in it must never stop one ----

def _days(value):
    return type(value) is int and 1 <= value <= MAX_KEEP_DAYS


def config_problems(config):
    """What is wrong in config/journal.toml, for `doctor --home`. The journal itself goes on with the default."""
    problems = [f"unknown key {name!r}: the only one is keep_days" for name in sorted(config) if name != "keep_days"]
    if not _days(config.get("keep_days", KEEP_DAYS)):
        problems.append(f"keep_days must be a whole number from 1 to {MAX_KEEP_DAYS}, so {KEEP_DAYS} days count")
    return problems


def keep_days():
    """How many days a session's notes stay after its last turn."""
    try:
        value = read_config("journal").get("keep_days", KEEP_DAYS)
    except (OSError, ValueError, RecursionError):
        return KEEP_DAYS
    return value if _days(value) else KEEP_DAYS


# ---- Writing ----

def private_terms(*folders):
    """Every term that somebody listed as private for these folders. A ValueError says that their controls cannot tell."""
    from . import controls
    listed = controls.effective(controls.project_files(*folders))
    return {*listed["deny_terms"], *(term for terms in listed["audience"].values() for term in terms)}


def _private(text, terms):
    """Whether anything in a text could be a secret, a card number or one of these terms."""
    from . import drafts
    from .outputscan import builtin_hits
    return any(NAMED_VALUE.search(form) or has_secret(form) or builtin_hits(form) or terms and drafts.hits(form, terms)
               for form in (text, " ".join(text.split())))  # joined into one line, a value that a line break split becomes whole


def excerpt(text, directory, part=None, *, terms=None):
    """One short line of a text, or of a part of it. None when anything in the whole text could be a secret, a card number or a
    term you listed. ``terms`` are the listed ones, for a caller that has them already."""
    if (folder() / NO_TEXT).exists() or len(text) > MAX_TEXT:
        return None
    try:
        if _private(text, private_terms(directory) if terms is None else terms):
            return None
    except ValueError:  # controls with a mistake, or a companion folder that is gone, cannot say which terms are private
        return None
    line = " ".join((part or text).split())
    return line if len(line) <= EXCERPT else line[:EXCERPT - 1] + "\u2026"


def _revision(directory):
    """Branch and commit, or nothing outside a repository or without Git."""
    try:
        commit = git(directory, "rev-parse", "--short", "HEAD", check=False)
        branch = git(directory, "symbolic-ref", "--short", "-q", "HEAD", check=False)
    except OSError:
        return ""
    name = branch.stdout.decode("utf-8", "replace").strip() or "detached"
    return f"{name}@{commit.stdout.decode().strip()}" if not commit.returncode else ""


def _key(text):
    return hashlib.sha256(str(text).encode("utf-8")).hexdigest()[:16]


def _expired(path, days=None):
    try:
        return time.time() - path.stat().st_mtime > (keep_days() if days is None else days) * 86_400
    except FileNotFoundError:  # another session removed it just now
        return True


def _prune():
    days = keep_days()
    for old in folder().glob("*.jsonl"):
        if _expired(old, days):
            old.unlink(missing_ok=True)


@contextmanager
def _journal_lock(wait=None):
    limit = max(0.0, float(LOCK_WAIT if wait is None else wait))
    deadline = time.monotonic() + limit
    if not _WRITE_LOCK.acquire(timeout=limit):
        raise TimeoutError("timed out waiting for journal lock")
    try:
        remaining = max(0.0, deadline - time.monotonic())
        with locked(folder().parent / "journal.lock", wait=remaining, mode=0o600):
            yield
    finally:
        _WRITE_LOCK.release()


def append(directory, state, text, session, where=None, part=None):
    """Add one line to this session's file and wait until it is on the disk. `part` is what to keep of the text.

    Each session has its own file, so a session that moves to another folder still closes the turn that it opened.
    """
    now = datetime.now(timezone.utc)
    entry = {"v": 1, "t": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "s": state, "at": _revision(where or directory),
             "text": excerpt(text, where or directory, part), "ws": str(directory)}
    path = folder() / f"{session}.jsonl"
    if not path.parent.is_dir():
        raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), str(path.parent))
    with _journal_lock():
        if not path.parent.is_dir():
            raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), str(path.parent))
        new = _expired(path)  # also one that is due to go: a session that comes back would show its old turns again
        if new:
            _prune()
        with open(path, "a+b", opener=lambda name, flags: os.open(name, flags, 0o600)) as stream:
            # A power cut can leave half a line. Start a new one, so that it costs one entry and not two.
            prefix = b"\n" if stream.seek(0, os.SEEK_END) and (stream.seek(-1, os.SEEK_END), stream.read(1))[1] != b"\n" else b""
            stream.seek(0, os.SEEK_END)
            stream.write(prefix + (json.dumps(entry, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8", "replace"))
            stream.flush()
            os.fsync(stream.fileno())
        if new and os.name == "posix":  # the name of a new file is on the disk only when its folder is
            handle = os.open(folder(), os.O_RDONLY)
            try:
                os.fsync(handle)
            finally:
                os.close(handle)
    return entry


def note(state, raw):
    """Record a hook event. It never raises and never blocks: a missing note costs less than a lost request."""
    from .cards import request_text
    from .common import event_folder
    from .drafts import DRAFT_KEYS, _last_reply
    try:
        event = json.loads(raw)
        session = event.get("session_id") or event.get("sessionId") or event.get("conversationId")
        if not isinstance(session, str) or not session:
            return  # without a session, nothing could tell which start an end belongs to
        part = None
        if state == OPEN:
            text = request_text(event)
        else:
            text = next((event[k] for k in DRAFT_KEYS if isinstance(event.get(k), str)), "") or _last_reply(event)
            part = (LOG_LINE.findall(text) or [None])[-1]
        where = event_folder(event) or Path.cwd()
        append(workspace(where), state, text, _key(session), where, part)
    except Exception as error:  # noqa: BLE001 - whatever happens here, the person's prompt goes on
        print(f"warning: this turn was not noted in the journal ({type(error).__name__})", file=sys.stderr)


# ---- Reading ----

def sessions(unread=None):
    """The readable lines of each session, oldest first. A damaged line is skipped, and so is a session that is due to go.

    A file that this account cannot read is skipped as well. Its path goes into the list ``unread``, for a caller that tells.
    """
    days = keep_days()
    for path in sorted(folder().glob("*.jsonl")):
        if _expired(path, days):
            continue
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except FileNotFoundError:  # another session removed it just now
            continue
        except OSError:
            if unread is not None:
                unread.append(path)
            continue
        rows = []
        for line in lines:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict) and all(isinstance(row.get(key), str) for key in ("t", "s", "ws")):
                rows.append(row)
        if rows:
            yield rows


def unread_note(unread):
    """What to tell about the sessions that `sessions` could not read, or an empty text."""
    if not unread:
        return ""
    count, one = len(unread), len(unread) == 1
    return f"warning: {count} {'session' if one else 'sessions'} of the journal cannot be read and {'is' if one else 'are'} left out"


def unfinished(unread=None):
    """The last line of each session that was opened and not closed. A session that is still running looks the same."""
    return sorted((rows[-1] for rows in sessions(unread) if rows[-1]["s"] == OPEN), key=lambda row: row["t"])


def pending(directory):
    """Whether to tell a new session about an unfinished turn here. It must not fail: a session start waits for it.

    Once a session that began later has finished a turn here, it has been told, and the note is left to `--open`.
    """
    try:
        everyone = list(sessions()) if enabled() else []
    except OSError:
        return False
    here = str(directory)
    told = [rows[0]["t"] for rows in everyone if any(row["s"] == DONE and row["ws"] == here for row in rows)]
    return any(last["s"] == OPEN and last["ws"] == here and not any(start > last["t"] for start in told)
               for last in (rows[-1] for rows in everyone))


def _screened(directory, since_ns, unread=None):
    """The notes of the workspace around a folder, oldest first, each checked again as if it were written now.

    A term that somebody listed since then, or the wish to keep no text, counts for the older notes too. It reads and prints
    nothing else.
    """
    from .common import companion_code_folders
    place = workspace(directory, err=io.StringIO())
    try:
        terms = private_terms(directory, place, *(code for code in companion_code_folders(place) if code.is_dir()))
    except (OSError, ValueError):
        terms = None  # nobody knows what is private there, so only times and states are left
    for row in sorted((row for rows in sessions(unread) for row in rows if row["ws"] == str(place)), key=lambda row: row["t"]):
        try:
            moment = datetime.fromisoformat(row["t"])
            if moment.tzinfo is None or since_ns is not None and moment.timestamp() * 1e9 < since_ns:
                continue
        except (ValueError, OverflowError):
            continue
        branch, text = (value if isinstance(value, str) and terms is not None else "" for value in (row.get("at"), row.get("text")))
        yield {"t": row["t"], "s": row["s"], "at": "" if _private(branch, terms) else branch[:EXCERPT],
               "text": excerpt(text, place, terms=terms) or None if text else None}


def recent(directory, *, since_ns=None, limit=6, unread=None):
    """The last notes about a folder, oldest first. A text that is not to be shown is None."""
    return list(_screened(directory, since_ns, unread))[-limit:] if enabled() else []


def _words(text):
    """The words of a text for a comparison, without case and accents."""
    plain = "".join(char for char in unicodedata.normalize("NFKD", text) if not unicodedata.combining(char)).casefold()
    return set(re.findall(r"\w+", plain)), plain


def _hits(wanted, grams, text):
    words, plain = _words(text)
    found = {word for word in wanted if word in words or len(word) > 3 and any(
        len(other) > 3 and (other.startswith(word) or word.startswith(other)) for other in words)}
    return found | {gram for gram in grams if gram in plain}


def search(directory, terms, *, since_ns=None, limit=5, unread=None):
    """The notes about a folder that share words with ``terms``, a text or a list of them, best first. Without words, the newest.

    Only notes with a text that may be shown count, see `_screened`. A note is a hint for the person and never evidence.
    """
    from modules.knowledge.query import cjk_grams
    if not enabled():
        return []
    notes = [note for note in _screened(directory, since_ns, unread) if note["text"]][::-1]
    asked = terms if isinstance(terms, str) else " ".join(terms)
    words, grams = _words(asked)[0], cjk_grams(asked)
    if not words:
        return notes[:limit]
    # A short word such as "the" or "de" says little, unless there is nothing else.
    wanted = {word for word in words if len(word) > 3 or not word.isalpha()} or words
    hits = [_hits(wanted, grams, note["text"]) for note in notes]
    common = Counter(word for found in hits for word in found)  # a word that many notes share counts less
    ranked = sorted((-sum(1 / common[word] for word in sorted(found)), number) for number, found in enumerate(hits) if found)
    return [notes[number] for _, number in ranked[:limit]]


# ---- The command ----

def shown(row):
    from .pr_check import visible
    place, text = visible(str(row.get("at") or "-")), visible(str(row.get("text") or "(text left out)"))
    return f"{row['s']:<11} {row['t']} {place}  {text}"


def _no_hooks():
    from .hooks import clients_with
    return "" if clients_with("prompt-cards", "draft-review") else (
        "No client writes to it yet. It needs two hooks: wayslate hooks install --client CLIENT --dry-run\n"
        "The pi extension writes to it too, and does not show here.\n"
        "Without hooks, add a line by hand: wayslate journal add \"[LOG] IN_PROGRESS: task; done: facts; next: step\"")


def _confirm(args, question):
    if args.yes:
        return True
    if not sys.stdin.isatty():
        raise ValueError(f"no terminal to confirm in. Show the person this, and pass --yes once they agree: {question}")
    try:
        answer = input(f"{question} [y/N]: ").strip().lower()
    except EOFError:
        answer = ""
    if answer not in ("y", "yes"):
        print("aborted: nothing changed", file=sys.stderr)
        return False
    return True


def start(*, no_text=False):
    """Turn the journal on. Whoever calls this has told the person what it keeps, and has their yes."""
    folder().mkdir(mode=0o700, parents=True, exist_ok=True)
    if os.name == "posix":
        folder().chmod(0o700)
    marker = folder() / NO_TEXT
    marker.touch() if no_text else marker.unlink(missing_ok=True)


def _turn_on(args):
    kept = ("the time, the branch and the folder, and no text." if args.no_text else
            f"the time, the branch, the folder, and the first {EXCERPT} characters of your request\nand of the reply. A text "
            "that could hold a secret, a card number or a term from your controls is left out whole.")
    print(f"Each turn adds two lines to {folder()}:\n{kept}\n"
          f"Only your account can read them, and a session's lines go {keep_days()} days after its last turn. Any AI that you\n"
          "open in the same workspace runs as you, so it can read them too, also a cloud one."
          + ("" if args.no_text else " Use --no-text to keep only times and branches."), flush=True)
    if not _confirm(args, "Turn the journal on?"):
        return 2
    start(no_text=args.no_text)
    print("\n".join(filter(None, ["The journal is on.", _no_hooks()])))
    return 0


def _turn_off(args):
    if enabled():
        if not _confirm(args, f"Turn the journal off and delete its notes in {folder()}?"):
            return 2
        with _journal_lock():
            if enabled():
                shutil.rmtree(folder())
    print("The journal is off, and it holds no notes.")
    return 0


def _warn_unread(unread):
    if unread:
        print(unread_note(unread), file=sys.stderr)


def _status():
    unread = []
    count = sum(1 for _ in sessions(unread))
    _warn_unread(unread)
    text = "times and branches, and no text" if (folder() / NO_TEXT).exists() else "short excerpts of requests and replies"
    print("\n".join(filter(None, [
        f"The journal is on. It keeps {text}.",
        f"{folder()}: {count} session(s), each kept {keep_days()} days after its last turn", _no_hooks()])))
    return 0


REJECTED = "REJECTED: possible secret or private term. Remove it and retry."


def add(text, where, err=None):
    """Note a line about the work in a folder, and return its state, or None when the text could hold something private.

    The folder's own controls say what is private, and not only the ones of its companion.
    """
    directory, state = workspace(where, err), DONE if re.match(r"\W*(?:\[LOG\]\s*)?DONE\b", text) else OPEN
    if excerpt(text, where) is None and not (folder() / NO_TEXT).exists():
        return None
    append(directory, state, text, "manual-" + _key(directory), where)
    return state


def _add(args, where):
    state = add(args.text, where)
    if state is None:
        print(REJECTED, file=sys.stderr)
        return 3
    print(f"noted: {state}")
    return 0


def run(args):
    if args.action in ("on", "off"):
        return _turn_on(args) if args.action == "on" else _turn_off(args)
    if not enabled():
        print(OFF, file=sys.stderr if args.action == "add" else sys.stdout)
        return int(args.action == "add")
    _prune()
    if args.action == "status":
        return _status()
    where = args.workspace or Path.cwd()
    if args.action == "add":
        return _add(args, where)
    directory, unread = workspace(where), []
    here = [] if args.open else [row for rows in sessions(unread) for row in rows if row["ws"] == str(directory)]
    rows = unfinished(unread) if args.open else sorted(here, key=lambda row: row["t"])[-args.last:]
    _warn_unread(unread)
    if args.json:
        print(json.dumps(rows, indent=2, ensure_ascii=False))
        return 0
    print(NOTICE)
    print("\n".join(shown(row) + (f"\n  in {row['ws']}" if args.open else "") for row in rows)
          or ("No unfinished turns." if args.open else "No turns noted here."))
    return 0


def register(commands):
    parser = commands.add_parser("journal", help="note each turn on this computer, to pick up work that was cut off")
    parser.set_defaults(run=run, action="show", workspace=None, last=6, open=False, json=False)
    actions = parser.add_subparsers(dest="action", metavar="{show,on,off,status,add}")
    show = actions.add_parser("show", help="print the last turns noted in this workspace (the default)")
    show.add_argument("--last", type=positive_int, default=6)
    show.add_argument("--open", action="store_true", help="only unfinished turns, in every workspace")
    show.add_argument("--json", action="store_true")
    show.add_argument("--workspace", type=Path)
    on = actions.add_parser("on", help="say what it keeps, ask, and start")
    on.add_argument("--no-text", action="store_true", help="keep only times, states, branches and folders")
    off = actions.add_parser("off", help="ask, stop, and delete the notes")
    for action in (on, off):
        action.add_argument("--yes", "-y", action="store_true", help="the person already agreed to this")
    status = actions.add_parser("status", help="say whether it is on, what it keeps and whether a client writes to it")
    add = actions.add_parser("add", help="note one line by hand, for a client without hooks")
    add.add_argument("text")
    add.add_argument("--workspace", type=Path)
    for name, action in (("show", show), ("on", on), ("off", off), ("status", status), ("add", add)):
        action.set_defaults(run=run, action=name)
