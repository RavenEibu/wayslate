"""Generate a portable evidence pack, or check an answer to one of the last packs.

ask_pack() and check_answer() are the library: they print nothing, change nothing of the process and can run at the same time.
"""
import argparse
import hashlib
import io
import itertools
import json
import os
import re
import sys
import threading
import time
from collections import Counter, OrderedDict
from contextlib import suppress
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from . import index, learn
from .common import (atomic_write, companion_code_folders, companion_context_root, companion_for, home, positive_int,
                     require_home, require_working_companion, workspace_profile)
from .standing_rules import nearest_workspace
from modules.knowledge.query import citation, citation_problem, current, declared_sources, pack, projection, short_citation
from modules.knowledge.embeddings import CachedEmbeddings
from modules.knowledge.relations import fold
from modules.knowledge.store import WORD_TABLES, database, word_tables


DEFAULT_BUDGET = 4096
LITE_BUDGET = 2048


def default_budget(workspace, searched):
    """Use the compact budget in a Lite workspace, or outside any workspace when only Lite ones are searched."""
    profiles = ([workspace_profile(workspace)] if workspace else
                [workspace_profile(root.path) for root in searched if root.name != "home"])
    return LITE_BUDGET if profiles and set(profiles) == {"lite"} else DEFAULT_BUDGET


HOURS = {"h": 1, "d": 24, "w": 7 * 24, "m": 30 * 24}


def since(value):
    """The moment that `--since` names, in nanoseconds like the time of a file. A time without a zone is local."""
    if span := re.fullmatch(r"([1-9][0-9]{0,5})([hdwm])", value):
        return time.time_ns() - int(span[1]) * HOURS[span[2]] * 3600 * 10**9
    try:
        moment = datetime.fromisoformat(value)
        return int(moment.replace(microsecond=0).timestamp()) * 10**9 + moment.microsecond * 1000
    except (ValueError, OverflowError, OSError):
        raise argparse.ArgumentTypeError(f"{value!r} is not a date. Use 2026-12-01, 2026-12-01T09:30, or a time back from now "
                                         "such as 24h, 7d, 4w or 3m (months of 30 days)") from None


def scoped_roots(context, configured, shared=False):
    """The knowledge roots of a project: its own, and those that its [[sources]] point to.

    A source names a folder, and only `config/knowledge.toml` makes one searchable, so nothing new becomes readable here.
    """
    folders = {context, *(path.resolve() for path in declared_sources(context))}
    return [root.name for root in configured if root.path in folders and (not shared or root.visibility == "shared")]


def project_key(name):
    return re.sub(r"[\W_]+", "-", fold(name)).strip("-")


def handoff_projects(context, configured):
    """The folder names below `handoffs/` that belong to a companion context: its root, its own folder and its code folders."""
    names = {context.name, re.sub(r"-context$", "", context.name, flags=re.IGNORECASE), *(folder.name for folder in companion_code_folders(context)),
             *(root.name for root in configured if root.path == context)}
    return {project_key(name) for name in names} - {""}


def _foreign_handoff(path, projects):
    """Whether a file of the home is a handoff of another project, or of none that is known."""
    first, _, rest = path.partition("/")
    return first == "handoffs" and not ("/" in rest and project_key(rest.partition("/")[0]) in projects)


@dataclass(frozen=True)
class Scope:
    """What one question may search: its roots by name, or None for every root that its audience may read.

    ``place`` is the folder of its project. Each project has its own last pack.
    """
    names: tuple | None = None
    place: Path | None = None


# One text for a private root and for one that does not exist: a shared client must not learn which private names there are.
NO_SHARED_SCOPE = "that project or workspace is not a knowledge root that a shared answer may use"


def _context_of(folder):
    """The companion context of a folder, or None. Stops when the registered one is gone."""
    # Without its companion, this folder would search and cite every other project instead.
    require_working_companion(folder)
    companion = companion_for(folder)
    return companion[1] if companion else companion_context_root(folder)


def _root_around(folder, configured):
    """The most specific knowledge root that holds a workspace, or its companion context."""
    folder = _context_of(folder) or folder
    return max((root for root in configured if root.name != "home" and folder.is_relative_to(root.path)),
               key=lambda root: len(root.path.parts), default=None)


def resolve_scope(configured, who, *, cwd, workspace=None, project=None, shared=False):
    """Limit a question to one project: the one named, the one around ``workspace``, or the companion of ``cwd``.

    A private answer also gets the home and the sources of the project. A shared one gets that root alone.
    """
    if workspace is None and project is None:
        place = None if shared else _context_of(Path(cwd))
        if place is None:
            return Scope()
        if not any(root.path == place for root in configured):
            raise ValueError("companion not indexed; rerun wayslate start")
        return Scope(("home", *scoped_roots(place, configured)), place)
    if workspace is not None and project is not None:
        raise ValueError("pass workspace or project, not both")
    readable = [root for root in configured
                if root.name != "home" and (root.visibility == "shared" or not shared and root.owner == who)]
    if project is not None:
        root = next((root for root in readable if root.name == project), None)
    else:
        try:
            root = _root_around((Path(cwd) / Path(workspace).expanduser()).resolve(), configured)
        except (OSError, RuntimeError, ValueError):
            if not shared:
                raise
            root = None  # the message would name a private folder
        root = root if root in readable else None
    if root is None and shared:
        raise ValueError(NO_SHARED_SCOPE)
    if root is None and project is not None:
        raise ValueError(f"there is no knowledge root {project!r}. Known roots: {', '.join(r.name for r in readable) or 'none'}")
    if root is None:
        raise ValueError("this workspace is in no knowledge root. Run `wayslate start` there first")
    return Scope((root.name,) if shared else ("home", *scoped_roots(root.path, configured)), root.path)


def _narrow(db, scope, configured, *, words):
    """Put this connection's own `chunks` in front of the index, with nothing else than the scope.

    The source signature and the access policy stay whole. Both retrieval and the check of citations read through this view.
    """
    if scope.names is None:
        return
    db.execute("CREATE TEMP TABLE scope(repo TEXT)")
    db.executemany("INSERT INTO scope VALUES (?)", ((name,) for name in scope.names))
    # The home also keeps the handoffs of every other project, and those stay out of this one.
    projects = handoff_projects(scope.place, configured)
    db.execute("CREATE TEMP TABLE elsewhere(path TEXT PRIMARY KEY)")
    db.executemany("INSERT INTO elsewhere VALUES (?)", [
        (path,) for path, in db.execute("SELECT DISTINCT path FROM main.chunks WHERE repo='home'").fetchall()
        if _foreign_handoff(path, projects)])
    db.execute("CREATE TEMP VIEW chunks AS SELECT * FROM main.chunks WHERE repo IN scope "
               "AND NOT (repo='home' AND path IN elsewhere)")
    for table in word_tables(db) if words else ():
        db.execute(f"CREATE VIRTUAL TABLE temp.{table} USING fts5(text{WORD_TABLES[table]})")
        db.execute(f"INSERT INTO temp.{table}(rowid,text) SELECT id,text FROM chunks")


def register(commands):
    parser = commands.add_parser("ask", help="assemble evidence for a BYO model")
    parser.add_argument("question", nargs="?")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", type=Path, metavar="FILE",
                      help="check the citations in an answer file, or in standard input with -, against the last saved pack")
    mode.add_argument("--feedback", choices=["miss"])
    parser.add_argument("--pack", type=Path, metavar="PACK",
                        help="with --check, use this pack and not the last one. Save it with: wayslate ask QUESTION --json > pack.json")
    parser.add_argument("--pack-id", metavar="ID",
                        help=f"with --check, use the pack with this Pack-ID, which every answer shows. The last {KEPT_PACKS} are kept")
    parser.add_argument("--project", metavar="NAME",
                        help="search or check only this knowledge root of config/knowledge.toml, with its sources and your home. "
                             "With --shared, only the root itself")
    parser.add_argument("--record-gap", action="store_true", help="with --check, record a retrieval-gap lesson when citations fail")
    parser.add_argument("--budget", type=positive_int,
                        help=f"evidence budget in bytes (default: {DEFAULT_BUDGET}, or {LITE_BUDGET} in a Lite workspace)")
    parser.add_argument("--tokens", type=positive_int, help="approximate token budget (converted at ~4 chars/token; overrides --budget)")
    parser.add_argument("--since", type=since, metavar="WHEN",
                        help="only files changed since then, and always your standing rules: a date (2026-12-01), a date and time, "
                             "or a time back from now (24h, 7d, 4w, 3m)")
    parser.add_argument("--include-journal", action="store_true",
                        help="add up to 5 notes of the work journal about this project. They are hints and no evidence, so --check "
                             "accepts none of them. Not with --shared")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--shared", action="store_true", help="use only shared evidence")
    parser.add_argument("--read-only", action="store_true",
                        help="never write the index or the pack receipt, so a later --check command needs --pack; "
                             "fail if the index is missing or needs a rebuild")
    parser.add_argument("--no-auto-update", action="store_true",
                        help="do not refresh the index first; changed files are reported as STALE")
    parser.set_defaults(run=run)


STALE = "Index: STALE. It may lag behind your files, so new or edited text may be missing."

# The last packs of this process, so that a server can check an answer to any of them while other clients go on asking.
# The audience is part of the name: the ID of a private pack means nothing to a shared check.
MAX_PACKS = 64
KEPT_PACKS = 32  # files in .wayslate-state/packs, for other processes. A read-only question writes none
_packs_by_id = OrderedDict()  # (audience, pack ID) -> question, citations, receipt and number
_packs_lock = threading.Lock()  # only around that dictionary
_numbers = itertools.count()


def _remember(audience, pack_id, saved, receipt):
    with _packs_lock:
        _packs_by_id[audience, pack_id] = {**saved, "receipt": receipt, "number": next(_numbers)}
        while len(_packs_by_id) > MAX_PACKS:
            _packs_by_id.popitem(last=False)


def _recall(audience, pack_id):
    with _packs_lock:
        if (audience, pack_id) in _packs_by_id:
            _packs_by_id.move_to_end((audience, pack_id))
        return _packs_by_id.get((audience, pack_id))


def _last_in_memory(receipt):
    with _packs_lock:
        return max((pack for pack in _packs_by_id.values() if pack["receipt"] == receipt),
                   key=lambda pack: pack["number"], default=None)


def _packs_folder():
    return home() / ".wayslate-state" / "packs"


def _write_pack(audience, pack_id, saved):
    """Keep a pack for other processes, and drop the oldest files."""
    folder = _packs_folder()
    atomic_write(folder / f"{pack_id}.json", json.dumps({**saved, "audience": audience}).encode())
    files = []
    for path in folder.glob("*.json"):
        with suppress(OSError):  # another question may have dropped it already
            files.append((path.stem == pack_id, path.stat().st_mtime_ns, path.name))
    for _, _, name in sorted(files)[:-KEPT_PACKS]:
        with suppress(OSError):
            (folder / name).unlink()


def _written_pack(audience, pack_id):
    try:
        data = json.loads((_packs_folder() / f"{pack_id}.json").read_bytes())
        return _fields(data) if data.get("audience") == audience else None
    except (OSError, ValueError, AttributeError):
        return None


def _receipt(who, shared, place):
    """The file of the last pack with this audience and project."""
    scope = [who, None if shared else who]
    if place:
        scope.append(str(place))
    key = hashlib.sha256(json.dumps(scope).encode()).hexdigest()
    return home() / ".wayslate-state" / f"last-pack-{key}.json"


def lesson(question, say):
    """Save the question as a lesson about a retrieval gap. ``say`` gets each line about it."""
    fields = argparse.Namespace(slug="knowledge-gap", provider="wayslate", task="retrieval")
    messages = io.StringIO()
    code = learn.capture(fields, "Candidate retrieval gap for review\n\n" + question + "\n", out=messages, err=messages)
    for line in messages.getvalue().splitlines():
        say(line)
    return code


def _fields(data):
    """The question and the citations of a pack, or None when this is not one."""
    try:
        citations = data["citations"] if "citations" in data else [
            chunk["citation"] for chunk in data["chunks"] if chunk["status"] == "CURRENT"]
        if isinstance(data["question"], str) and isinstance(citations, list) and all(isinstance(c, str) for c in citations):
            return {"question": data["question"], "citations": citations}
    except (KeyError, TypeError):
        pass
    return None


def load_pack(path):
    """The question and the citations of a pack that somebody saved, from `ask --json` or a copy of a receipt.

    It only says which passages an answer was given. The index decides whether each one exists, is current and may be seen.
    """
    try:
        found = _fields(json.loads(path.read_bytes()))  # as bytes, because `>` writes UTF-16 in Windows PowerShell 5
    except ValueError:
        found = None
    if found is None:
        raise ValueError(f"{path.name} is not an evidence pack. Save one with: wayslate ask \"QUESTION\" --json > pack.json")
    return found


def moment(value):
    """`since` as nanoseconds. The command line has parsed it already, and a client sends the text."""
    if not isinstance(value, str):
        return value
    try:
        return since(value.strip())
    except argparse.ArgumentTypeError as error:
        raise ValueError(str(error)) from None


NO_SHARED_JOURNAL = "the journal is private to this computer, so its notes never go into a shared answer"


def _journal_notes(question, scope, since_ns, *, cwd, workspace, project):
    """Notes of the work journal about the project of a question, apart from its evidence."""
    from . import journal
    place = Path(cwd) if workspace is None else Path(cwd) / Path(workspace).expanduser()
    return journal.search(scope.place if project is not None else place, question, since_ns=since_ns)


def ask_pack(*, question, cwd, workspace=None, project=None, budget=None, tokens=None, shared=False, read_only=False,
             no_auto_update=False, since=None, include_journal=False, notify=None):
    """Search and return the evidence pack, with its ``pack_id``, and with every message about the search in ``warnings``.

    With ``include_journal``, the pack also has ``journal_notes``. They stay outside its passages and citations, so a check of an
    answer never accepts one as evidence.

    ``notify`` gets the same messages at once, because a first build can take minutes and because an error leaves no pack.
    A message can name a private file, so whoever asked for a ``shared`` pack keeps them away from its reader.
    """
    warnings = []

    def say(message):
        warnings.append(message)
        if notify:
            notify(message)

    if include_journal and shared:
        raise ValueError(NO_SHARED_JOURNAL)
    changed_since = moment(since)
    require_home()
    who = index.login()
    configured = index.sources()
    scope = resolve_scope(configured, who, cwd=cwd, workspace=workspace, project=project, shared=shared)
    if not question:
        raise ValueError("provide a question")
    names = set(scope.names) if scope.names is not None else (
        {root.name for root in configured if root.visibility == "shared"} if shared else None)
    provider = index.embedder_from_config()
    if provider and provider.warning:
        # A shared answer may leave this machine with its warnings, so it says that text does, and not to which host.
        say("warning: the embedding endpoint is outside this machine and gets the question and the visible passages"
            if shared else f"warning: {provider.warning}")
    stale = index.refresh(configured, names=names, write=not read_only and index.auto_update() and not no_auto_update,
                          shared=shared, say=say)
    if budget is None or tokens:
        budget = tokens * 4 if tokens else default_budget(
            scope.place or nearest_workspace(Path(cwd)), [root for root in configured if names is None or root.name in names])
    embedder = None
    with database(home(), readonly=True) as db:
        _narrow(db, scope, configured, words=True)
        if provider:
            embedder = CachedEmbeddings(provider, db, deadline=provider.timeout, max_uncached=provider.max_uncached)
        result = pack(db, configured, None if shared else who, question, budget, embedder=embedder, since_ns=changed_since)
    receipt = _receipt(who, shared, scope.place)
    unique = [time.time_ns(), os.urandom(8).hex(), receipt.name, question]
    pack_id = hashlib.sha256(json.dumps(unique).encode()).hexdigest()[:16]
    saved = {"question": question, "citations": [c["citation"] for c in result["chunks"] if c["status"] == "CURRENT"]}
    audience = "shared" if shared else "private"
    _remember(audience, pack_id, saved, receipt)
    if not read_only:
        try:
            _write_pack(audience, pack_id, saved)
            atomic_write(receipt, json.dumps(saved).encode())
        except OSError as error:  # a full disk or a home that nobody may write, and the answer is ready
            # Without the path, as in every message that a shared answer can carry.
            say(f"warning: this pack was not saved ({error.strerror or type(error).__name__}), so a later --check does not see it. "
                "To check an answer against this pack, keep it with --json and pass it with --pack")
    if embedder and not read_only:
        index.save_vectors(embedder)
    if embedder and embedder.failed:
        say("warning: embedding endpoint did not answer; used word search only")
    if embedder and embedder.partial:
        say("warning: embedding incomplete (deadline or endpoint error); ranked cached passages only "
            "(run wayslate index embed to pre-warm)")
    notes = {}
    if include_journal:
        from . import journal
        if not journal.enabled():
            say(journal.OFF)
        notes = {"journal_notes": _journal_notes(question, scope, changed_since, cwd=cwd, workspace=workspace, project=project)}
    return {**result, "index": "STALE" if stale else "CURRENT", "pack_id": pack_id, **notes, "warnings": warnings}


def _saved_pack(who, shared, place, pack_id, read_only):
    if pack_id is not None:
        audience = "shared" if shared else "private"
        # The ID becomes the name of a file. The answer is the same for a wrong one and for one of the other audience.
        known = isinstance(pack_id, str) and re.fullmatch(r"[0-9a-f]{16}", pack_id)
        found = (_recall(audience, pack_id) or _written_pack(audience, pack_id)) if known else None
        if found is None:
            raise ValueError("no saved evidence pack for this audience has that ID. Only the last ones are kept, so ask the "
                             "question again and use its new Pack-ID, with the same --shared choice")
        return found
    receipt = _receipt(who, shared, place)
    saved = _last_in_memory(receipt) if read_only else None
    if saved is None:
        try:
            raw = receipt.read_text(encoding="utf8")
        except FileNotFoundError:
            # Without the path: an MCP client sees this message.
            raise ValueError("no saved evidence pack for this audience. Ask the question first, with "
                             "`wayslate ask` or wayslate_ask, and keep the same --shared choice. "
                             "`wayslate ask --read-only` saves none. For a pack that you saved yourself, "
                             "add --pack PACK") from None
        saved = json.loads(raw)
    return saved


def check_answer(*, answer_text, cwd, workspace=None, project=None, pack_file=None, pack_id=None, shared=False,
                 read_only=False, record_gap=False, notify=None):
    """Check the citations of an answer against a pack and the files as they are now. Return the exit code and the report.

    Without ``pack_id`` or ``pack_file``, the pack is the last one with this audience and project. A pack ID names the passages
    by itself, so then only a ``workspace`` or ``project`` that is given limits them further.
    """
    if pack_file is not None and pack_id is not None:
        raise ValueError("use a pack file or a pack ID, not both")
    if read_only and record_gap:
        raise ValueError("--read-only cannot record a retrieval gap")
    require_home()
    who = index.login()
    configured = index.sources()
    named = workspace is not None or project is not None
    scope = Scope() if pack_id is not None and not named else resolve_scope(
        configured, who, cwd=cwd, workspace=workspace, project=project, shared=shared)
    with database(home(), readonly=True) as db:
        _narrow(db, scope, configured, words=False)
        saved = load_pack(pack_file) if pack_file is not None else _saved_pack(who, shared, scope.place, pack_id, read_only)
        rows, _ = projection(db, configured, None if shared else who)
        by_name = {r.name: r for r in configured}
        revisions = {}
        cited = set(saved["citations"])
        valid_rows = [r for r in rows.values() if citation(r) in cited and current(r, by_name[r["repo"]], revisions)]
    valid = {citation(r) for r in valid_rows}
    # Also accept unique short_ref handles (ergonomic for local 27B models)
    valid.update(tag for tag, count in Counter(map(short_citation, valid_rows)).items() if count == 1)
    problem = citation_problem(answer_text, valid)
    if problem and record_gap:
        lesson(saved["question"], notify or (lambda message: None))
    report = {"citations_valid": problem is None, "semantic_support": "NOT_EVALUATED"}
    if problem:
        report["problem"] = problem
    if not shared:
        # Which pack this was checked against. A shared report may leave this machine, so it never repeats a question.
        report["question"] = saved.get("question")
    return (1 if problem else 0), report


JOURNAL_LABEL = ("JOURNAL != CONTEXT. Notes of past work on this computer. They are no evidence, so do not cite them. Read CONTEXT "
                 "and the files first:")


def render(result):
    """The pack as text, for a person or a model."""
    lines = [result["question"], result["instructions"], result["rules_floor"], f"Pack-ID: {result['pack_id']}"]
    if result["index"] == "STALE":
        lines.append(STALE)  # in the text itself: the reader of a shared answer never sees its warnings
    handles = Counter(chunk["short_ref"] for chunk in result["chunks"] if chunk["status"] == "CURRENT")
    for chunk in result["chunks"]:
        # --check accepts the short tag only when it names one current passage of the pack.
        short = (f" | or [{chunk['short_ref']}]"
                 if chunk["status"] == "CURRENT" and handles[chunk["short_ref"]] == 1 else "")
        lines.append(f"\n[{chunk['citation']}] {chunk['status']} | {chunk['evidence_class']}{short}")
        if "via" in chunk:
            lines.append(f"{'BACKLINK' if chunk['relation'] == 'BACKLINK' else 'EXPLICIT link'} from [{chunk['via']}]")
        lines.append(chunk["text"])
    if result["omitted"]:
        lines.append(f"\nOMITTED: {result['omitted_total']} matching sections did not fit the budget of "
                     f"{result['budget']} bytes. Raise --budget or read them directly:")
        lines += [f"- {item['repo']}:{item['path']} lines {item['lines']} ({item['bytes']} bytes, {item['evidence_class']})"
                  for item in result["omitted"]]
        if result["omitted_total"] > len(result["omitted"]):
            lines.append(f"- and {result['omitted_total'] - len(result['omitted'])} more")
    if "journal_notes" in result:
        from .pr_check import visible
        lines.append(f"\n{JOURNAL_LABEL}")
        lines += [visible(f"- {note['t']} {note['s']} {note['at'] or '-'}: {note['text']}") for note in result["journal_notes"]] or [
            "- no note matches"]
    return "\n".join(lines)


def run(args):
    given = {"--pack": args.pack, "--pack-id": args.pack_id}
    for flag, value in given.items():
        if value is not None and not args.check:
            raise ValueError(f"{flag} goes with --check")
    for flag, value in (("--since", args.since is not None), ("--include-journal", args.include_journal)):
        if value and (args.check or args.feedback):
            raise ValueError(f"{flag} goes with a question")
    if args.read_only and (args.feedback or args.record_gap):
        raise ValueError("--read-only cannot record a retrieval gap")
    if args.feedback:
        if args.project:
            raise ValueError("--project goes with a question or with --check")
        if not args.question or not args.question.strip():
            raise ValueError("provide the question that missed")
        return lesson(args.question, index.to_stderr)
    options = {"cwd": Path.cwd(), "project": args.project, "shared": args.shared, "read_only": args.read_only,
               "notify": index.to_stderr}
    if args.check:
        if args.question:
            raise ValueError("use --check with an answer file only")
        require_home()  # before it waits for an answer on standard input
        answer = sys.stdin.read() if str(args.check) == "-" else args.check.read_text(encoding="utf8")
        code, report = check_answer(answer_text=answer, pack_file=args.pack, pack_id=args.pack_id,
                                    record_gap=args.record_gap, **options)
        print(json.dumps(report, ensure_ascii=False))
        return code
    result = ask_pack(question=args.question, budget=args.budget, tokens=args.tokens, since=args.since,
                      no_auto_update=args.no_auto_update, include_journal=args.include_journal, **options)
    if args.json:
        if result["index"] == "STALE":
            print(STALE, file=sys.stderr)
        del result["warnings"]  # already on standard error
        print(json.dumps(result, ensure_ascii=False))
    else:
        print(render(result))
    return 0
