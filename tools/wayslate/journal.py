"""A local note of each turn, so that work cut off by a crash, a restart or a quota can be picked up again.

One line is written before the model starts and one when it ends. It is a hint for recovery, never state: CONTEXT stays
the only record of where a project is. The lines stay on this computer, readable only by their owner, and a text that
could hold a secret is left out whole. The journal is off until a person turns it on: its folder is the switch.
"""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import time

from .common import git, git_root, home, positive_int

from modules.knowledge.secrets import has_secret

OPEN, DONE = "IN_PROGRESS", "DONE"
KEEP_DAYS, EXCERPT, MAX_TEXT = 14, 240, 200_000
NO_TEXT = "no-text"  # a file with this name in the folder: note times and branches only
# A value next to the name of a secret, whatever it looks like. Other checks let `password = settings.value` pass, because
# they read code. Here a note that is left out costs nothing.
NAMED_VALUE = re.compile(
    r"(?:passw(?:or)?d|pwd|passphrase|contrase(?:ñ|n)a|secret|credentials?|(?:api|access|private)[_ -]?key)"
    r"""[\w-]{0,20}[*"'`]{0,3}[ \t]{0,9}(?:[=:][* \t]{0,9}(?:(?P<q1>["'`])(?!(?P=q1))[^\s\n](?:(?!(?P=q1))[^\n]){3}"""
    r"""|[^\s"'`][^"'`\n]{3})"""  # a passphrase has spaces, and may hold an apostrophe inside double quotes
    r"""|(?:is|es)\b[ \t]{0,9}:?[* \t]{0,9}(?:(?P<q2>["'`])(?!(?P=q2))[^\s\n](?:(?!(?P=q2))[^\n]){3}"""
    r"""|[^\s"'`]{4}))""", re.IGNORECASE)
LOG_LINE = re.compile(r"^\W*\[LOG\][ \t]*(?!DONE\b)(\S.*)$", re.M)
NOTICE = ("JOURNAL != CONTEXT. JOURNAL != ACCEPTED_DECISION. These are notes of work, not proof that anything was saved.\n"
          "Before you continue: read CONTEXT, run `git status`, open the files, and redo only what is missing.\n")
OFF = "The journal is off. Turn it on with: wayslate journal on"


def folder():
    return home() / ".wayslate-state" / "journal"


def enabled():
    return folder().is_dir()


def workspace(directory):
    """The folder that the work is about: a code repository's companion, the nearest workspace or the Git root."""
    from .standing_rules import advising_workspace
    directory = Path(directory).expanduser().resolve()
    return advising_workspace(directory) or git_root(directory) or directory


# ---- Writing ----

def excerpt(text, directory, part=None):
    """One short line of a text, or of a part of it. None when anything in the whole text could be a secret, a card number or a
    term you listed."""
    from . import controls, drafts, outputscan
    if (folder() / NO_TEXT).exists() or len(text) > MAX_TEXT:
        return None
    line = " ".join(text.split())
    try:
        listed = controls.effective(controls.project_files(directory))
        terms = {*listed["deny_terms"], *(term for terms in listed["audience"].values() for term in terms)}
        for form in (text, line):  # joined into one line, a value that a line break split becomes whole
            if (NAMED_VALUE.search(form) or has_secret(form) or outputscan.builtin_hits(form)
                    or terms and drafts.hits(form, terms)):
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


def _expired(path):
    try:
        return time.time() - path.stat().st_mtime > KEEP_DAYS * 86_400
    except FileNotFoundError:  # another session removed it just now
        return True


def _prune():
    for old in folder().glob("*.jsonl"):
        if _expired(old):
            old.unlink(missing_ok=True)


def append(directory, state, text, session, where=None, part=None):
    """Add one line to this session's file and wait until it is on the disk. `part` is what to keep of the text.

    Each session has its own file, so a session that moves to another folder still closes the turn that it opened.
    """
    now = datetime.now(timezone.utc)
    entry = {"v": 1, "t": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "s": state, "at": _revision(where or directory),
             "text": excerpt(text, where or directory, part), "ws": str(directory)}
    path = folder() / f"{session}.jsonl"
    new = _expired(path)  # also one that is due to go: a session that comes back would show its old turns again
    if new:
        _prune()
    with open(path, "a+b", opener=lambda name, flags: os.open(name, flags, 0o600)) as stream:
        # A power cut can leave half a line. Start a new one, so that it costs one entry and not two.
        if stream.tell() and (stream.seek(-1, os.SEEK_END), stream.read(1))[1] != b"\n":
            stream.write(b"\n")
        stream.write((json.dumps(entry, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8", "replace"))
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
        session = event.get("session_id") or event.get("sessionId")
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

def sessions():
    """The readable lines of each session, oldest first. A damaged line is skipped, and so is a session that is due to go."""
    for path in sorted(folder().glob("*.jsonl")):
        if _expired(path):
            continue
        rows = []
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict) and all(isinstance(row.get(key), str) for key in ("t", "s", "ws")):
                rows.append(row)
        if rows:
            yield rows


def unfinished():
    """The last line of each session that was opened and not closed. A session that is still running looks the same."""
    return sorted((rows[-1] for rows in sessions() if rows[-1]["s"] == OPEN), key=lambda row: row["t"])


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


# ---- The command ----

def _shown(row):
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


def _turn_on(args):
    kept = ("the time, the branch and the folder, and no text." if args.no_text else
            f"the time, the branch, the folder, and the first {EXCERPT} characters of your request\nand of the reply. A text "
            "that could hold a secret, a card number or a term from your controls is left out whole.")
    print(f"Each turn adds two lines to {folder()}:\n{kept}\n"
          f"Only your account can read them, and a session's lines go {KEEP_DAYS} days after its last turn. Any AI that you\n"
          "open in the same workspace runs as you, so it can read them too, also a cloud one."
          + ("" if args.no_text else " Use --no-text to keep only times and branches."), flush=True)
    if not _confirm(args, "Turn the journal on?"):
        return 2
    folder().mkdir(mode=0o700, parents=True, exist_ok=True)
    if os.name == "posix":
        folder().chmod(0o700)
    marker = folder() / NO_TEXT
    marker.touch() if args.no_text else marker.unlink(missing_ok=True)
    print("\n".join(filter(None, ["The journal is on.", _no_hooks()])))
    return 0


def _turn_off(args):
    if enabled():
        if not _confirm(args, f"Turn the journal off and delete its notes in {folder()}?"):
            return 2
        shutil.rmtree(folder())
    print("The journal is off, and it holds no notes.")
    return 0


def _status():
    count = sum(1 for _ in sessions())
    text = "times and branches, and no text" if (folder() / NO_TEXT).exists() else "short excerpts of requests and replies"
    print("\n".join(filter(None, [
        f"The journal is on. It keeps {text}.",
        f"{folder()}: {count} session(s), each kept {KEEP_DAYS} days after its last turn", _no_hooks()])))
    return 0


def _add(args, where):
    """Note a line about the work in a folder. Its own controls say what is private, and not only the ones of its companion."""
    directory, state = workspace(where), DONE if re.match(r"\W*(?:\[LOG\]\s*)?DONE\b", args.text) else OPEN
    if excerpt(args.text, where) is None and not (folder() / NO_TEXT).exists():
        print("REJECTED: possible secret or private term. Remove it and retry.", file=sys.stderr)
        return 3
    append(directory, state, args.text, "manual-" + _key(directory), where)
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
    directory = workspace(where)
    here = [row for rows in sessions() for row in rows if row["ws"] == str(directory)]
    rows = unfinished() if args.open else sorted(here, key=lambda row: row["t"])[-args.last:]
    if args.json:
        print(json.dumps(rows, indent=2, ensure_ascii=False))
        return 0
    print(NOTICE)
    print("\n".join(_shown(row) + (f"\n  in {row['ws']}" if args.open else "") for row in rows)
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
