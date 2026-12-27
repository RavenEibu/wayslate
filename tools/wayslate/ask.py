"""Generate a portable evidence pack, or check an answer to the latest pack."""
import argparse
import hashlib
import json
import re
import sys
import time
from collections import Counter
from contextlib import redirect_stdout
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
    """The knowledge roots of a companion context: its own, and those that its [[sources]] point to.

    A source names a folder, and only `config/knowledge.toml` makes one searchable, so nothing new becomes readable here.
    """
    folders = {context, *(path.resolve() for path in declared_sources(context))}
    return [root.name for root in configured if root.path in folders and (not shared or root.visibility == "shared")]


def _project_key(name):
    return re.sub(r"[\W_]+", "-", fold(name)).strip("-")


def handoff_projects(context, configured):
    """The folder names below `handoffs/` that belong to a companion context: its root, its own folder and its code folders."""
    names = {context.name, re.sub(r"-context$", "", context.name, flags=re.IGNORECASE), *(folder.name for folder in companion_code_folders(context)),
             *(root.name for root in configured if root.path == context)}
    return {_project_key(name) for name in names} - {""}


def _foreign_handoff(path, projects):
    """Whether a file of the home is a handoff of another project, or of none that is known."""
    first, _, rest = path.partition("/")
    return first == "handoffs" and not ("/" in rest and _project_key(rest.partition("/")[0]) in projects)


def register(commands):
    parser = commands.add_parser("ask", help="assemble evidence for a BYO model")
    parser.add_argument("question", nargs="?")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", type=Path, metavar="FILE",
                      help="check the citations in an answer file, or in standard input with -, against the last saved pack")
    mode.add_argument("--feedback", choices=["miss"])
    parser.add_argument("--pack", type=Path, metavar="PACK",
                        help="with --check, use this pack and not the last one. Save it with: wayslate ask QUESTION --json > pack.json")
    parser.add_argument("--record-gap", action="store_true", help="with --check, record a retrieval-gap lesson when citations fail")
    parser.add_argument("--budget", type=positive_int,
                        help=f"evidence budget in bytes (default: {DEFAULT_BUDGET}, or {LITE_BUDGET} in a Lite workspace)")
    parser.add_argument("--tokens", type=positive_int, help="approximate token budget (converted at ~4 chars/token; overrides --budget)")
    parser.add_argument("--since", type=since, metavar="WHEN",
                        help="only files changed since then, and always your standing rules: a date (2026-12-01), a date and time, "
                             "or a time back from now (24h, 7d, 4w, 3m)")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--shared", action="store_true", help="use only shared evidence")
    parser.add_argument("--read-only", action="store_true",
                        help="never write the index or the pack receipt, so a later --check command needs --pack; "
                             "fail if the index is missing or needs a rebuild")
    parser.add_argument("--no-auto-update", action="store_true",
                        help="do not refresh the index first; changed files are reported as STALE")
    parser.set_defaults(run=run)


STALE = "Index: STALE. It may lag behind your files, so new or edited text may be missing."

# Packs assembled read-only by this process, so a long-lived server can still check answers.
_read_only_packs = {}


def lesson(question):
    fields = argparse.Namespace(slug="knowledge-gap", provider="wayslate", task="retrieval")
    with redirect_stdout(sys.stderr):
        return learn.capture(fields, "Candidate retrieval gap for review\n\n" + question + "\n")


def load_pack(path):
    """The question and the citations of a pack that somebody saved, from `ask --json` or a copy of a receipt.

    It only says which passages an answer was given. The index decides whether each one exists, is current and may be seen.
    """
    try:
        data = json.loads(path.read_bytes())  # as bytes, because `>` writes UTF-16 in Windows PowerShell 5
        citations = data["citations"] if "citations" in data else [
            chunk["citation"] for chunk in data["chunks"] if chunk["status"] == "CURRENT"]
        if isinstance(data["question"], str) and isinstance(citations, list) and all(isinstance(c, str) for c in citations):
            return {"question": data["question"], "citations": citations}
    except (ValueError, KeyError, TypeError):
        pass
    raise ValueError(f"{path.name} is not an evidence pack. Save one with: wayslate ask \"QUESTION\" --json > pack.json")


def run(args):
    question = args.question
    pack_file = getattr(args, "pack", None)
    if pack_file and not args.check:
        raise ValueError("--pack goes with --check")
    changed_since = getattr(args, "since", None)
    if changed_since is not None and (args.check or args.feedback):
        raise ValueError("--since goes with a question")
    read_only = getattr(args, "read_only", False)
    if read_only and (args.feedback or getattr(args, "record_gap", False)):
        raise ValueError("--read-only cannot record a retrieval gap")
    if args.feedback:
        if not question or not question.strip():
            raise ValueError("provide the question that missed")
        return lesson(question)
    require_home()
    who = index.login()
    audience = None if args.shared else who
    cwd = Path.cwd()
    scoped_context = None
    if not args.shared:
        # Without its companion, this folder would search and cite every other project instead.
        require_working_companion(cwd)
        companion = companion_for(cwd)
        scoped_context = companion[1] if companion else companion_context_root(cwd)
    scope = [who, audience]
    if scoped_context:
        scope.append(str(scoped_context))
    key = hashlib.sha256(json.dumps(scope).encode()).hexdigest()
    receipt = home() / ".wayslate-state" / f"last-pack-{key}.json"
    configured = index.sources()
    scoped = scoped_roots(scoped_context, configured, args.shared) if scoped_context else []
    stale = False
    embedder = provider = None
    if question and not args.check:
        provider = index.embedder_from_config()
        if provider and provider.warning:
            # A shared answer may leave this machine with its warnings, so it says that text does, and not to which host.
            print("warning: the embedding endpoint is outside this machine and gets the question and the visible passages"
                  if args.shared else f"warning: {provider.warning}", file=sys.stderr)
        names = ({r.name for r in configured if r.visibility == "shared"} if args.shared else
                 {"home", *scoped} if scoped_context else None)
        stale = index.refresh(configured, names=names, write=not read_only and index.auto_update()
                              and not getattr(args, "no_auto_update", False), shared=args.shared)
    with database(home(), readonly=True) as db:
        if scoped_context:
            # Keep the full source signature and access policy. Limit both retrieval and citation
            # verification to the companion, its sources and home on this connection only.
            if not any(r.path == scoped_context for r in configured):
                raise ValueError("companion not indexed; rerun wayslate start")
            db.execute("CREATE TEMP TABLE scope(repo TEXT)")
            db.executemany("INSERT INTO scope VALUES (?)", ((name,) for name in ("home", *scoped)))
            # The home also keeps the handoffs of every other project, and those stay out of this one.
            projects = handoff_projects(scoped_context, configured)
            db.execute("CREATE TEMP TABLE elsewhere(path TEXT PRIMARY KEY)")
            db.executemany("INSERT INTO elsewhere VALUES (?)", [
                (path,) for path, in db.execute("SELECT DISTINCT path FROM main.chunks WHERE repo='home'").fetchall()
                if _foreign_handoff(path, projects)])
            db.execute("CREATE TEMP VIEW chunks AS SELECT * FROM main.chunks WHERE repo IN scope "
                       "AND NOT (repo='home' AND path IN elsewhere)")
            for table in word_tables(db) if not args.check else ():
                db.execute(f"CREATE VIRTUAL TABLE temp.{table} USING fts5(text{WORD_TABLES[table]})")
                db.execute(f"INSERT INTO temp.{table}(rowid,text) SELECT id,text FROM chunks")
        if args.check:
            if question:
                raise ValueError("use --check with an answer file only")
            saved = load_pack(pack_file) if pack_file else _read_only_packs.get(receipt) if read_only else None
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
            rows, _ = projection(db, configured, audience)
            by_name = {r.name: r for r in configured}
            revisions = {}
            valid_rows = [
                r for r in rows.values()
                if citation(r) in saved["citations"] and current(r, by_name[r["repo"]], revisions)
            ]
            valid = {citation(r) for r in valid_rows}
            # Also accept unique short_ref handles (ergonomic for local 27B models)
            short_counts = {}
            for r in valid_rows:
                sr = short_citation(r)
                short_counts[sr] = short_counts.get(sr, 0) + 1
            valid.update(sr for sr, count in short_counts.items() if count == 1)
            answer = sys.stdin.read() if str(args.check) == "-" else args.check.read_text(encoding="utf8")
            problem = citation_problem(answer, valid)
        else:
            if not question:
                raise ValueError("provide a question")
            effective_budget = args.tokens * 4 if getattr(args, "tokens", None) else args.budget
            if effective_budget is None:
                searched = [r for r in configured if names is None or r.name in names]
                effective_budget = default_budget(scoped_context or nearest_workspace(cwd), searched)
            if provider:
                embedder = CachedEmbeddings(provider, db, deadline=provider.timeout, max_uncached=provider.max_uncached)
            result = pack(db, configured, audience, question, effective_budget, embedder=embedder, since_ns=changed_since)
            result["index"] = "STALE" if stale else "CURRENT"
            saved = {"question": question, "citations": [c["citation"] for c in result["chunks"]
                                                        if c["status"] == "CURRENT"]}
            if read_only:
                _read_only_packs[receipt] = saved
            else:
                atomic_write(receipt, json.dumps(saved).encode())
    if args.check:
        if problem and getattr(args, "record_gap", False):
            lesson(saved["question"])
        report = {"citations_valid": problem is None, "semantic_support": "NOT_EVALUATED"}
        if problem:
            report["problem"] = problem
        if not args.shared:
            # Which pack this was checked against. A shared report may leave this machine, so it never repeats a question.
            report["question"] = saved.get("question")
        print(json.dumps(report, ensure_ascii=False))
        return 1 if problem else 0
    if embedder and not read_only:
        index.save_vectors(embedder)
    if embedder and embedder.failed:
        print("warning: embedding endpoint did not answer; used word search only", file=sys.stderr)
    if embedder and embedder.partial:
        print("warning: embedding incomplete (deadline or endpoint error); ranked cached passages only "
              "(run wayslate index embed to pre-warm)", file=sys.stderr)
    if stale and args.json:
        print(STALE, file=sys.stderr)
    if args.json:
        print(json.dumps(result, ensure_ascii=False))
    else:
        print(result["question"])
        print(result["instructions"])
        print(result["rules_floor"])
        if stale:
            print(STALE)  # on stdout: a shared MCP server hides stderr from its client
        handles = Counter(chunk["short_ref"] for chunk in result["chunks"] if chunk["status"] == "CURRENT")
        for chunk in result["chunks"]:
            # --check accepts the short tag only when it names one current passage of the pack.
            short = (f" | or [{chunk['short_ref']}]"
                     if chunk["status"] == "CURRENT" and handles[chunk["short_ref"]] == 1 else "")
            print(f"\n[{chunk['citation']}] {chunk['status']} | {chunk['evidence_class']}{short}")
            if "via" in chunk:
                print(f"{'BACKLINK' if chunk['relation'] == 'BACKLINK' else 'EXPLICIT link'} from [{chunk['via']}]")
            print(chunk["text"])
        if result["omitted"]:
            print(f"\nOMITTED: {result['omitted_total']} matching sections did not fit the budget of "
                  f"{result['budget']} bytes. Raise --budget or read them directly:")
            for item in result["omitted"]:
                print(f"- {item['repo']}:{item['path']} lines {item['lines']} "
                      f"({item['bytes']} bytes, {item['evidence_class']})")
            if result["omitted_total"] > len(result["omitted"]):
                print(f"- and {result['omitted_total'] - len(result['omitted'])} more")
    return 0
