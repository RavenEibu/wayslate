"""CLI adapter for the disposable knowledge index."""
import json
import os
import sys
from pathlib import Path

from .common import home, read_config

# The CLI also runs with only tools/ on PYTHONPATH from a checkout.
_checkout_root = Path(__file__).resolve().parents[2]
if (_checkout_root / "modules" / "knowledge").is_dir() and str(_checkout_root) not in sys.path:
    sys.path.insert(0, str(_checkout_root))
from modules.knowledge.query import projection
from modules.knowledge.store import database, policy_outdated, roots, update


def login():
    if hasattr(os, "getuid"):
        import pwd
        return pwd.getpwuid(os.getuid()).pw_name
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
    owner = root.owner() if os.name == "posix" else login()
    return roots(root, config, owner)


def refresh_policy(configured, *, read_only=False):
    """Rebuild an index made under an older kit policy; owner configuration changes still ask first."""
    path = home() / ".wayslate-state" / "index.sqlite"
    if read_only or not path.is_file():
        return False
    with database(home(), readonly=True) as db:
        if not policy_outdated(db, configured):
            return False
    with database(home()) as db:
        update(db, configured)
    print("knowledge: index rebuilt for the current retrieval policy", file=sys.stderr)
    return True


def register(commands):
    parser = commands.add_parser("index", help="maintain the local knowledge index")
    parser.add_argument("action", choices=("build", "update", "stats"))
    parser.set_defaults(run=run)


def run(args):
    with database(home()) as db:
        configured = sources()
        if args.action == "stats":
            rows, backend = projection(db, configured, login())
            result = {"backend": backend, "chunks": len(rows),
                      "files": len({(r["repo"], r["path"]) for r in rows.values()})}
        else:
            result = update(db, configured, full=args.action == "build")
    print(json.dumps(result))
    return 0


def after_change(paths=None):
    """Refresh after a home change; without paths, compare every source incrementally."""
    try:
        with database(home()) as db:
            update(db, sources(), home_paths=None if paths is None else set(paths))
    except Exception:
        print("warning: knowledge index needs an update", file=sys.stderr)
