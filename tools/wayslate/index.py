"""CLI adapter for the disposable knowledge index."""
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

from .common import home, read_config, require_home

# The CLI also runs with only tools/ on PYTHONPATH from a checkout.
_checkout_root = Path(__file__).resolve().parents[2]
if (_checkout_root / "modules" / "knowledge").is_dir() and str(_checkout_root) not in sys.path:
    sys.path.insert(0, str(_checkout_root))
from modules.knowledge.query import projection
from modules.knowledge.store import (DamagedIndex, available, built, database, discard_damaged, policy_outdated, roots, scan,
                                     unbuilt, update)

LOCK_WAIT = 5.0  # seconds another refresh may hold the index before this one answers from the last commit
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


def announce(result):
    """Say how many passages were left out as possible secrets. Never what they contain or where they are."""
    count = result["withheld_passages"]
    if count:
        print(f"knowledge: {count} {'passage looks' if count == 1 else 'passages look'} like a secret and "
              f"{'was' if count == 1 else 'were'} not indexed", file=sys.stderr)


def warn_unavailable(configured):
    for root in configured:
        if not available(root):
            print(f"warning: knowledge root [roots.{root.name}] is unavailable and was skipped: {root.path}. Restore "
                  "the folder, or remove that table from config/knowledge.toml", file=sys.stderr)


def refresh(configured, *, names=None, write=True, shared=False):
    """Bring the index up to date before a question. Returns True when it may lag behind the files.

    ``names`` limits the comparison to the roots this question may use. Without ``write`` nothing
    is created or changed; the comparison only reports. A failed refresh keeps the previous
    complete index, so a question never breaks because of it. A ``shared`` answer prints no notices.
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
                print("knowledge: building the index (first use)", file=sys.stderr)
            elif built(db, configured):
                deltas = scan(db, configured, names=names, lenient=True)
                if not any(deltas):
                    unread = [delta for delta in deltas if delta.unread]
                    for delta in unread if not shared else ():
                        print(delta.warning(), file=sys.stderr)
                    return unavailable or bool(unread)
            elif policy_outdated(db, configured):
                print("knowledge: index rebuilt for the current retrieval policy", file=sys.stderr)
            else:
                return False  # the owner changed the roots; projection() explains the next step
            db.commit()  # end the read before asking for the write lock
            result = update(db, configured, names=names, lenient=True)
        if not shared:
            announce(result)
        return unavailable or bool(result["unread_files"])
    except DamagedIndex:
        raise  # there is no last index to answer from, and the message names the way out
    except (OSError, ValueError, sqlite3.Error, subprocess.SubprocessError) as error:
        # Only the type: a message can carry a private path into a shared answer.
        reason = type(error).__name__
        if missing:
            raise ValueError(f"the knowledge index could not be built ({reason}); "
                             "run wayslate index build to see why") from error
        print(f"warning: knowledge index not refreshed ({reason}); using the last one", file=sys.stderr)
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


def register(commands):
    parser = commands.add_parser("index", help="maintain the local knowledge index")
    parser.add_argument("action", choices=("build", "rebuild", "update", "stats"),
                        help="build: read every file again; rebuild: the same, and replace an index file that is damaged; "
                             "update: read what changed and accept new roots; stats: show counts")
    parser.set_defaults(run=run)


def run(args):
    lenient = getattr(args, "lenient", False)
    require_home()
    if args.action == "rebuild" and discard_damaged(home()):
        print("knowledge: the index file was damaged, so a new one takes its place", file=sys.stderr)
    with database(home()) as db:
        configured = sources()
        if args.action == "stats":
            rows, backend = projection(db, configured, login())
            result = {"backend": backend, "chunks": len(rows),
                      "files": len({(r["repo"], r["path"]) for r in rows.values()})}
        else:
            if lenient:
                warn_unavailable(configured)
            result = update(db, configured, full=args.action != "update", lenient=lenient)
            announce(result)
    print(json.dumps(result))
    return 0


def after_change(paths=None):
    """Refresh after a home change; without paths, compare every source incrementally.

    Roots that the owner edited since the last build wait for `wayslate index update`, as they do in `ask`.
    """
    try:
        configured = sources()
        with database(home()) as db:
            if not (unbuilt(db) or built(db, configured) or policy_outdated(db, configured)):
                print("warning: the roots in config/knowledge.toml changed; run `wayslate index update` to use them",
                      file=sys.stderr)
                return
            db.commit()  # end the read before asking for the write lock
            warn_unavailable(configured)
            announce(update(db, configured, home_paths=None if paths is None else set(paths), lenient=True))
    except Exception:
        print("warning: knowledge index needs an update", file=sys.stderr)
