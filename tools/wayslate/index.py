"""CLI adapter for the disposable knowledge index."""
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

from .common import home, positive_int, read_config, require_home

# The CLI also runs with only tools/ on PYTHONPATH from a checkout.
_checkout_root = Path(__file__).resolve().parents[2]
if (_checkout_root / "modules" / "knowledge").is_dir() and str(_checkout_root) not in sys.path:
    sys.path.insert(0, str(_checkout_root))
from modules.knowledge import embeddings
from modules.knowledge.query import projection
from modules.knowledge.store import (DamagedIndex, available, built, database, discard_damaged, policy_outdated, roots, scan,
                                     to_stderr, unbuilt, update)

LOCK_WAIT = 5.0  # seconds another refresh may hold the index before this one answers from the last commit
EMBED_BATCH = 32
EMBED_TIMEOUT = 30.0  # seconds for one batch. A model that has to load first can need many
FIRST_BUILD_WAIT = 60  # there is nothing to answer from yet


def _account(uid):
    import pwd
    try:
        return pwd.getpwuid(uid).pw_name
    except KeyError:
        # Minimal containers can run under a user ID that has no passwd entry. The ID still identifies it.
        return f"uid-{uid}"


def login():
    """The operating system's identity for the requester. Never a name the session can choose."""
    if hasattr(os, "getuid"):
        return _account(os.getuid())
    import ctypes
    from ctypes import wintypes
    size = wintypes.DWORD(257)
    name = ctypes.create_unicode_buffer(size.value)
    if not ctypes.windll.advapi32.GetUserNameW(name, ctypes.byref(size)):
        raise OSError("cannot identify requester")
    return name.value


def sources():
    root = home()
    config = read_config("knowledge")
    owner = _account(root.stat().st_uid) if os.name == "posix" else login()
    tables = config.get("roots", {})
    if isinstance(tables, dict) and any(isinstance(spec, dict) and "auto_update" in spec for spec in tables.values()):
        raise ValueError("auto_update belongs above the first [roots.*] table in config/knowledge.toml")
    return roots(root, config, owner)


def auto_update():
    value = read_config("knowledge").get("auto_update", True)
    if not isinstance(value, bool):
        raise ValueError("auto_update in config/knowledge.toml must be true or false")
    return value


def embedder_from_config():
    """The endpoint that [embeddings] and the WAYSLATE_EMBED_* variables name, or None. It prints nothing."""
    return embeddings.from_config(read_config("knowledge"))


def announce(result, say=to_stderr):
    """Say how many passages were left out as possible secrets, never what they contain or where they are, and which notes
    were left out because nobody can tell their tags, or because their name is not UTF-8."""
    count = result["withheld_passages"]
    if count:
        say(f"knowledge: {count} {'passage looks' if count == 1 else 'passages look'} like a secret and "
            f"{'was' if count == 1 else 'were'} not indexed")
    if unclear := result["unclear_files"]:
        more = f" and {len(unclear) - 3} more" if len(unclear) > 3 else ""
        say(f"knowledge: not indexed, because exclude_tags is set and the frontmatter could not be read in full: "
            f"{', '.join(unclear[:3])}{more}")
    announce_unnamed(result["unnamed_files"], say)


def announce_unnamed(files, say=to_stderr):
    """Name the files that stay out of the index until somebody renames them."""
    if files:
        more = f" and {len(files) - 3} more" if len(files) > 3 else ""
        say(f"warning: not indexed, because the name is not valid UTF-8: {', '.join(sorted(files)[:3])}{more}. "
            "Rename them to include them")


def warn_unavailable(configured, say=to_stderr):
    for root in configured:
        if not available(root):
            say(f"warning: knowledge root [roots.{root.name}] is unavailable and was skipped: {root.path}. Restore "
                "the folder, or remove that table from config/knowledge.toml")


def refresh(configured, *, names=None, write=True, shared=False, say=to_stderr):
    """Bring the index up to date before a question. Returns True when it may lag behind the files.

    ``names`` limits the comparison to the roots this question may use. Without ``write`` nothing
    is created or changed; the comparison only reports. A failed refresh keeps the previous
    complete index, so a question never breaks because of it. ``say`` gets each message, and a ``shared`` answer no notices.
    """
    path = home() / ".wayslate-state" / "index.sqlite"
    unavailable = any(not available(root) for root in configured if names is None or root.name in names)
    if not write:
        if not path.is_file():
            return False  # the caller reports the missing index
        with database(home(), readonly=True) as db:
            try:
                return built(db, configured) and (unavailable or any(
                    delta or delta.unread for delta in scan(db, configured, names=names, lenient=True)))
            except (OSError, ValueError, subprocess.SubprocessError):
                return True  # freshness could not be proved
    missing = not path.is_file()
    try:
        with database(home(), timeout=LOCK_WAIT) as db:
            missing = unbuilt(db)
            if missing:
                db.execute(f"PRAGMA busy_timeout={FIRST_BUILD_WAIT * 1000}")
                say("knowledge: building the index (first use)")
            elif built(db, configured):
                deltas = scan(db, configured, names=names, lenient=True)
                if not any(deltas):
                    unread = [delta for delta in deltas if delta.unread]
                    for delta in unread if not shared else ():
                        say(delta.warning())
                    if not shared:
                        announce_unnamed([f"{delta.root.name}:{path}" for delta in deltas for path in delta.unnamed], say)
                    return unavailable or bool(unread)
            elif policy_outdated(db, configured):
                say("knowledge: index rebuilt for the current retrieval policy")
            else:
                return False  # the owner changed the roots; projection() explains the next step
            db.commit()  # end the read before asking for the write lock
            result = update(db, configured, names=names, lenient=True, say=say)
        if not shared:
            announce(result, say)
        return unavailable or bool(result["unread_files"])
    except DamagedIndex:
        raise  # there is no last index to answer from, and the message names the way out
    except (OSError, ValueError, sqlite3.Error, subprocess.SubprocessError) as error:
        # Only the type: a message can carry a private path into a shared answer.
        reason = type(error).__name__
        if missing:
            raise ValueError(f"the knowledge index could not be built ({reason}); "
                             "run wayslate index build to see why") from error
        say(f"warning: knowledge index not refreshed ({reason}); using the last one")
        return True


def save_vectors(cache):
    """Keep new vectors for the next question. Losing them only costs time, never an answer."""
    if not cache.new:
        return
    try:
        with database(home(), timeout=1.0) as db:
            db.executemany("INSERT OR REPLACE INTO vectors VALUES(?,?,?)",
                           ((key, cache.space, vector) for key, vector in cache.new.items()))
    except (OSError, sqlite3.Error):
        pass


def embed(root=None, batch=EMBED_BATCH, timeout=EMBED_TIMEOUT):
    """Embed every visible passage that has no vector yet, so that questions find them ranked.

    The passages come from a copy in memory, and no lock is held while the model works. Each finished batch is saved at
    once, so an interrupted run goes on where it stopped.
    """
    provider = embedder_from_config()
    if provider is None:
        raise ValueError("no embedding endpoint is configured. Add an [embeddings] table with a url to config/knowledge.toml, "
                         "or set WAYSLATE_EMBED_URL")
    configured = sources()
    names = [source.name for source in configured]
    if root is not None and root not in names:
        raise ValueError(f"there is no knowledge root {root!r}. Known roots: {', '.join(names)}")
    if provider.warning:
        print(f"warning: {provider.warning}", file=sys.stderr)
    warn_unavailable(configured)
    if refresh(configured, names=None if root is None else {root}):
        print("warning: the index may lag behind your files", file=sys.stderr)
    space = embeddings.vector_space(provider)
    with database(home(), readonly=True) as db:
        rows, _ = projection(db, configured, login())
        stored = {row[0] for row in db.execute("SELECT key FROM vectors WHERE space=?", (space,))}
    chosen = sorted((row for row in rows.values() if root in (None, row["repo"])), key=lambda row: (row["repo"] == "home", row["id"]))
    texts = [row["text"][:embeddings.EMBED_CHARS] for row in chosen]
    passages = {embeddings.text_key(text): text for text in texts}
    missing = [(key, text) for key, text in passages.items() if key not in stored]
    print(f"knowledge: {len(missing)} of {len(passages)} passages need a vector", file=sys.stderr)
    saved, waiting, failures = 0, [], 0
    for start in range(0, len(missing), batch):
        part = missing[start:start + batch]
        try:
            vectors = embeddings.request(provider, [text for _, text in part], timeout)
            waiting += [(key, space, embeddings.pack_vector(vector)) for (key, _), vector in zip(part, vectors)]
        except Exception as error:  # only the kind: a message can repeat the address, and with it a password
            kind = f"{type(error).__name__} {getattr(error, 'code', '')}".strip()
            print(f"warning: {len(part)} passages could not be embedded ({kind})", file=sys.stderr)
            failures += 1
            if failures == 2:  # one bad passage must not stop the others, but an endpoint that is down should
                print("warning: stopped after two failures in a row", file=sys.stderr)
                break
            continue
        failures = 0
        try:
            with database(home(), timeout=LOCK_WAIT) as db:
                db.executemany("INSERT OR REPLACE INTO vectors VALUES(?,?,?)", waiting)
        except sqlite3.OperationalError as error:  # another refresh holds the index. The next batch tries again
            print(f"warning: {len(waiting)} vectors could not be saved yet ({type(error).__name__})", file=sys.stderr)
            continue
        saved, waiting = saved + len(waiting), []
        print(f"knowledge: embedded {saved} of {len(missing)} passages", file=sys.stderr)
    left = len(missing) - saved
    print(json.dumps({"embedded": saved, "cached": len(passages) - len(missing), "missing": left}))
    if left:
        print(f"warning: {left} passages have no vector yet. Run `wayslate index embed` again to go on", file=sys.stderr)
    return 1 if left else 0


def positive_seconds(value):
    number = float(value)
    if not 0 < number <= embeddings.MAX_SECONDS:
        raise ValueError("expected a number of seconds")
    return number


def register(commands):
    parser = commands.add_parser("index", help="maintain the local knowledge index")
    parser.add_argument("action", choices=("build", "rebuild", "update", "embed", "stats"),
                        help="build: read every file again; rebuild: the same, and replace an index file that is damaged; "
                             "update: read what changed and accept new roots; embed: prepare the optional semantic ranking for "
                             "every passage; stats: show counts")
    parser.add_argument("--root", metavar="NAME", help="with embed, only the passages of this knowledge root")
    parser.add_argument("--batch", type=positive_int, help=f"with embed, passages in one request (default: {EMBED_BATCH})")
    parser.add_argument("--timeout", type=positive_seconds,
                        help=f"with embed, seconds to wait for one request (default: {EMBED_TIMEOUT:g})")
    parser.set_defaults(run=run)


def run(args):
    lenient = getattr(args, "lenient", False)
    options = {name: value for name in ("root", "batch", "timeout") if (value := getattr(args, name, None)) is not None}
    if options and args.action != "embed":
        raise ValueError(f"--{next(iter(options))} goes with `wayslate index embed`")
    require_home()
    if args.action == "embed":
        return embed(**options)
    if args.action == "rebuild" and discard_damaged(home()):
        print("knowledge: the index file was damaged, so a new one takes its place", file=sys.stderr)
    with database(home()) as db:
        configured = sources()
        if args.action == "stats":
            rows, backend = projection(db, configured, login())
            provider = embedder_from_config()
            space = embeddings.vector_space(provider) if provider else None
            result = {"backend": backend, "chunks": len(rows),
                      "files": len({(r["repo"], r["path"]) for r in rows.values()}),
                      "vectors": db.execute("SELECT count(*) FROM vectors WHERE space=?", (space,)).fetchone()[0]}
        else:
            if lenient:
                warn_unavailable(configured)
            result = update(db, configured, full=args.action != "update", lenient=lenient)
            announce(result)
    print(json.dumps(result))
    return 0


def after_change(paths=None, say=to_stderr):
    """Refresh after a home change; without paths, compare every source incrementally.

    Roots that the owner edited since the last build wait for `wayslate index update`, as they do in `ask`.
    """
    try:
        configured = sources()
        with database(home()) as db:
            if not (unbuilt(db) or built(db, configured) or policy_outdated(db, configured)):
                say("warning: the roots in config/knowledge.toml changed; run `wayslate index update` to use them")
                return
            db.commit()  # end the read before asking for the write lock
            warn_unavailable(configured, say)
            announce(update(db, configured, home_paths=None if paths is None else set(paths), lenient=True, say=say), say)
    except Exception:
        say("warning: knowledge index needs an update")
