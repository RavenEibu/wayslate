"""Source selection, byte provenance and transactional indexing."""
import fnmatch
import hashlib
import json
import os
import re
import sqlite3
import stat
import subprocess
import sys
import threading
import unicodedata
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

try:
    from tools.synthetic_answer_citation_gate import MAX_BYTES, _read
    from tools.text_files import BOM, as_list, read_frontmatter, read_utf8_bom_safe
except ModuleNotFoundError:
    from synthetic_answer_citation_gate import MAX_BYTES, _read
    from text_files import BOM, as_list, read_frontmatter, read_utf8_bom_safe

from .embeddings import EMBED_CHARS, text_key
from .relations import extract, fold, rebuild_edges
from .secrets import has_secret, overlaps, private_key_ranges, screening

DEFAULT_EXCLUDED_DIRS = frozenset({
    "node_modules",
    "venv",
    "dist",
    "build",
    "target",
    "vendor",
    "__pycache__",
    "site-packages",
})
HOME_INCLUDE = ("library.md", "rules/core.md", "rules/user.md", "skills/*", "learning/applied/*", "handoffs/*")
HOME_FOLDERS = frozenset(glob.partition("/")[0] for glob in HOME_INCLUDE if "/" in glob)
# Bump when the built-in include, exclude or evidence rules change.
INDEX_POLICY = 7
# The full-text tables and what they need after the column. The first compares whole words in any language. The second one
# compares English word stems, so that "commits" finds "commit".
WORD_TABLES = {"lexical": "", "lexical_stem": ", tokenize='porter unicode61'"}
_META = {"aliases": "alias", "alias": "alias", "tags": "tag", "tag": "tag"}
# A changed rule about secrets, private keys or cards rebuilds the index without anyone remembering to bump the number above.
SCREENING = screening()
# Git exports these to hooks, where they override `git -C <root>`. See clean_git_env() in the CLI.
_GIT_LOCATION = frozenset({"GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY",
                           "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_INDEX_FILE", "GIT_NAMESPACE",
                           "GIT_PREFIX", "GIT_QUARANTINE_PATH", "GIT_SUPER_PREFIX"})


def _parts(path):
    return tuple(unicodedata.normalize("NFC", part).casefold()
                 for part in os.fspath(path).replace(os.sep, "/").split("/") if part not in ("", "."))


def excluded(path, *, home=False):
    """True for unapproved material, whatever the configured globs say.

    ``path`` is relative to the knowledge root (or to the Wayslate home when ``home``).
    Project ``decisions/`` folders hold accepted decisions and stay searchable.
    """
    parts = _parts(path)
    if not parts:
        return False
    if parts[-1].endswith(".patch"):
        return True
    if home:
        return parts[0] == "learning" and parts[1:2] in (("inbox",), ("proposals",), ("decisions",))
    return parts == ("proposals.md",) or not {"proposals", "candidates"}.isdisjoint(parts)


@dataclass(frozen=True)
class Root:
    name: str
    path: Path
    visibility: str
    owner: str
    include: tuple
    exclude: tuple
    inside_home: str = ""  # location below the Wayslate home, for roots nested in it
    exclude_tags: tuple = ()  # as tag_name() writes them

    def excluded(self, path):
        if self.name == "home":
            return excluded(path, home=True)
        return excluded(path) or bool(self.inside_home) and excluded(f"{self.inside_home}/{path}", home=True)

    @staticmethod
    def _matches(path, patterns):
        return any(fnmatch.fnmatchcase(path, pattern) or (
            pattern.startswith("**/") and fnmatch.fnmatchcase(path, pattern[3:])) for pattern in patterns)

    def omits(self, path):
        return self._matches(path, self.exclude)

    def withholds(self, meta, complete):
        """Whether the frontmatter carries a tag that the owner left out. `private` also covers `private/diary`.

        Without ``complete``, a tag may be hidden in what could not be read, so the note stays out as well.
        """
        return bool(self.exclude_tags) and (not complete or any(
            kind == "tag" and (value == tag or value.startswith(tag + "/")) for kind, value in meta for tag in self.exclude_tags))

    def withholds_file(self, file):
        """The same for a file that is read directly. What cannot be read cannot be cleared either."""
        if not self.exclude_tags:
            return False
        try:
            return self.withholds(*file_meta(read_utf8_bom_safe(file)))
        except (OSError, ValueError):
            return True

    def accepts(self, path):
        if self.excluded(path) or self.omits(path):
            return False
        if self.name != "home" and _parts(path) == ("rules.md",):
            # Rules.md and RULES.MD are the same standing rules everywhere else, so the globs agree here.
            include, exclude = ([glob.casefold() for glob in globs] for globs in (self.include, self.exclude))
            return self._matches(path.casefold(), include) and not self._matches(path.casefold(), exclude)
        return self._matches(path, self.include)


def tag_name(text):
    return fold(text.strip().lstrip("#").strip())


def file_meta(text):
    """The aliases and tags in the frontmatter of a note, as a set of (kind, value) for lookups in any letter case.

    The second value says whether these are all of its tags. It is False when a part could not be read.
    """
    data, _, unread = read_frontmatter(text)
    found = set()
    for key, value in (data or {}).items():
        kind = _META.get(fold(key))
        if kind == "alias":
            found.update((kind, fold(alias)) for alias in as_list(value))
        elif kind == "tag":
            # `tags: garden roses` is two tags. A list says itself where each one ends.
            words = re.split(r"[\s,]+", value) if isinstance(value, str) else ()
            found.update((kind, tag_name(tag)) for tag in [*as_list(value), *words])
    complete = "" not in unread and not any(_META.get(fold(key)) == "tag" for key in unread)
    return {(kind, value) for kind, value in found if value and not has_secret(value)}, complete


def home_root(home, owner=""):
    return Root("home", home, "private", owner, HOME_INCLUDE, ())


def roots(home, config, login):
    settings = config.get("roots", {})
    if not isinstance(settings, dict) or "home" in settings:
        raise ValueError("expected named roots (home is reserved)")
    result = [home_root(home, config.get("home_owner", login))]
    for name, spec in settings.items():
        if not re.fullmatch(r"[\w-]+", name) or not isinstance(spec, dict):
            raise ValueError("invalid root configuration")
        location = spec.get("path")
        visibility = spec.get("visibility", "private")
        owner = spec.get("owner", "")
        if not isinstance(location, str) or not location or visibility not in ("private", "shared"):
            raise ValueError("root requires path and valid visibility")
        if visibility == "private" and not (isinstance(owner, str) and owner.strip()):
            raise ValueError("private root requires owner")
        patterns = [spec.get("include", ["*.md"]), spec.get("exclude", [])]
        if any(not isinstance(p, list) or not all(isinstance(g, str) for g in p) for p in patterns):
            raise ValueError("expected glob lists")
        tags = spec.get("exclude_tags", [])
        if not isinstance(tags, list) or not all(isinstance(tag, str) and tag_name(tag) for tag in tags):
            raise ValueError(f"exclude_tags in [roots.{name}] must be a list of tags")
        path = (home / Path(location).expanduser()).resolve()
        if any(path == r.path for r in result):
            raise ValueError("each knowledge root needs its own directory")
        inside = path.relative_to(home).as_posix() if path.is_relative_to(home) else ""
        result.append(Root(name, path, visibility, owner, *map(tuple, patterns), inside_home=inside,
                           exclude_tags=tuple(sorted(set(map(tag_name, tags))))))
    return result


def signature(sources):
    return json.dumps({"index_policy": INDEX_POLICY, "secrets": SCREENING, "roots": [vars(r) for r in sources]},
                      default=str, sort_keys=True)


def _configured(stored):
    """The owner's part of a signature: built-in home globs belong to the kit policy."""
    data = json.loads(stored)
    fields = ("name", "path", "visibility", "owner", "include", "exclude")
    # An index from before 0.26 has no exclude_tags. That is the same as an empty list, so an upgrade needs no decision.
    return [[*(root[f] for f in (fields[:4] if root["name"] == "home" else fields)), root.get("exclude_tags", [])]
            for root in data["roots"]]


def policy_outdated(db, sources):
    """True when only the kit's index policy changed since the last build.

    The owner's source configuration is unchanged, so a rebuild needs no decision.
    """
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='settings'").fetchone():
        return False
    row = db.execute("SELECT signature FROM settings").fetchone()
    expected = signature(sources)
    if not row or row[0] == expected:
        return False
    try:
        return _configured(row[0]) == _configured(expected)
    except (ValueError, KeyError, TypeError):
        return False


def _snapshot(source):
    """Copy the index into memory, so ranking and slow embedding calls never hold a lock on the file."""
    try:
        source.execute("BEGIN")
        source.execute("SELECT count(*) FROM sqlite_master").fetchone()  # waits within the busy timeout
        copy = sqlite3.connect(":memory:")
        try:
            source.backup(copy)
        except BaseException:
            copy.close()
            raise
        return copy
    finally:
        source.close()


# On POSIX, closing any descriptor of a file drops every lock that this process holds on it, and SQLite's locks are of that
# kind. A server answers several questions at once, so a descriptor of our own is only closed while no connection of this
# process has the index open. Until then it waits here, and the next question reads through it.
_index_files = threading.Lock()  # held for a few system calls, never during a query
_connections = {}  # index file -> how many connections of this process have it open
_waiting = {}  # index file -> descriptors to close after the last of them


@contextmanager
def _in_use(path):
    """Count one connection from before it opens until after it closes."""
    with _index_files:
        _connections[path] = _connections.get(path, 0) + 1
    try:
        yield
    finally:
        with _index_files:
            _connections[path] -= 1
            if not _connections[path]:
                del _connections[path]
                for descriptor in _waiting.pop(path, ()):
                    os.close(descriptor)


def _header(path, *, create=False):
    """The first bytes of the index file. ``create`` makes a missing one, that only its owner can open."""
    with _index_files:
        waiting = _waiting.get(path, ())
        try:
            now = os.stat(path)
            descriptor = next((item for item in waiting if os.path.samestat(os.fstat(item), now)), None)
        except FileNotFoundError:
            descriptor = None
        kept = descriptor is not None
        if not kept:
            descriptor = os.open(path, (os.O_CREAT | os.O_RDWR if create else os.O_RDONLY) | getattr(os, "O_BINARY", 0), 0o600)
        try:
            os.lseek(descriptor, 0, os.SEEK_SET)
            return os.read(descriptor, 20)
        finally:
            if path in _connections and not kept:
                _waiting.setdefault(path, []).append(descriptor)
            elif not kept:
                os.close(descriptor)


def _write_ahead(path, *, create=False):
    """Whether opening this index would create -wal and -shm files next to it, even for a read."""
    return _header(path, create=create)[18:20] == b"\x02\x02" or _log(path).exists()


def _log(path):
    return path.with_name(path.name + "-wal")


def _use_rollback_journal(db, path):
    """Convert an index that another program, or a copy from one, left in write-ahead mode."""
    db.execute("SELECT count(*) FROM sqlite_master").fetchone()  # SQLite finds the log only when it reads
    db.execute("PRAGMA journal_mode=DELETE")
    try:
        if _log(path).is_file() and not _log(path).stat().st_size:
            _log(path).unlink(missing_ok=True)  # SQLite ignores an empty log and never removes it
    except FileNotFoundError:
        pass


class DamagedIndex(ValueError):
    """SQLite cannot read the index file. It only holds copies of the owner's files, so a new one loses nothing."""


@contextmanager
def database(home, *, readonly=False, timeout=5.0):
    try:
        with _database(home, readonly, timeout) as db:
            yield db
    except sqlite3.DatabaseError as error:
        # The low byte is the plain code. A busy or missing file has another one, and nobody should replace it.
        if getattr(error, "sqlite_errorcode", 0) & 0xFF not in (sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB):
            raise
        raise DamagedIndex("the knowledge index file is damaged. It only holds copies of your files. "
                           "Run `wayslate index rebuild` to make a new one") from error


def discard_damaged(home):
    """Remove an index file that SQLite cannot read in full, so that a build starts clean. Return whether there was one."""
    try:
        with database(home) as db:
            if db.execute("PRAGMA quick_check(1)").fetchone()[0] == "ok":
                return False
    except DamagedIndex:
        pass
    path = home / ".wayslate-state" / "index.sqlite"
    for suffix in ("-journal", "-wal", "-shm", ""):  # a log that outlives its file would spoil the new one
        path.with_name(path.name + suffix).unlink(missing_ok=True)
    return True


@contextmanager
def _database(home, readonly, timeout):
    directory = home / ".wayslate-state"
    path = directory / "index.sqlite"
    if readonly:
        if not path.is_file():
            raise ValueError("knowledge index not built; run wayslate index build")
        if _write_ahead(path):
            raise ValueError("the knowledge index uses SQLite's write-ahead log, so reading it would write files. "
                             "Run `wayslate index update` once to convert it, then retry")
        with _in_use(path):
            db = _snapshot(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=timeout))
        with _session(db):
            yield db
    else:
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        try:
            with (directory / ".gitignore").open("x") as ignore:
                ignore.write("*\n")
        except FileExistsError:
            pass
        write_ahead = _write_ahead(path, create=True)
        with _in_use(path):
            db = sqlite3.connect(path, timeout=timeout)
            if write_ahead:
                try:
                    _use_rollback_journal(db, path)
                except BaseException:
                    db.close()
                    raise
            with _session(db):
                yield db


@contextmanager
def _session(db):
    db.row_factory = sqlite3.Row
    try:
        # Temporary tables hold visible text. Keep them out of files for all queries.
        db.execute("PRAGMA temp_store=MEMORY")
        with db:
            yield db
    finally:
        db.close()


def sections(lines):
    """Split text into chunks, leaving out every chunk that overlaps a private key block."""
    keys = private_key_ranges(lines)
    for start, end, body in _split(lines):
        if not overlaps(keys, start, end):
            yield start, end, body


def _split(lines):
    """Split text into chunks while keeping Markdown headings attached to their body."""
    start = None
    last_nonblank = None
    size = 0
    heading_only = False
    for n, line in enumerate(lines, 1):
        stripped = line.strip()
        if not stripped:
            # Blank line: if we only have heading lines buffered so far, keep the
            # heading attached to the immediately following paragraph instead of
            # emitting an orphaned heading chunk.
            if start and not heading_only:
                yield start, last_nonblank, "".join(lines[start - 1:last_nonblank]).rstrip("\r\n")
                start, last_nonblank, size, heading_only = None, None, 0, False
            continue
        if start and ((line.startswith("#") and not heading_only) or size >= 1200):
            yield start, last_nonblank, "".join(lines[start - 1:last_nonblank]).rstrip("\r\n")
            start, last_nonblank, size, heading_only = None, None, 0, False
        if start is None:
            start = n
            heading_only = line.startswith("#")
        elif not line.startswith("#"):
            heading_only = False
        last_nonblank = n
        size += len(line)
    if start:
        yield start, last_nonblank, "".join(lines[start - 1:last_nonblank]).rstrip("\r\n")


def evidence(path, home=False):
    parts = Path(path).parts
    if parts[:1] == ("rules",) if home else _parts(path) == ("rules.md",):
        return "standing rule"
    if parts[:1] == ("handoffs",):  # first, because the next folder is the name of a project
        return "handoff"
    if "generated" in parts or path.endswith(".patch"):
        return "generated"
    if "history" in parts or "archive" in parts:
        return "history"
    if "skills" in parts:
        return "skill"
    if "lessons" in parts or parts[:2] == ("learning", "applied"):
        return "lesson"
    return "canonical doc"


def _git(root, *args, **options):
    """Run Git in one root, even from a hook of another repository. None when Git is not installed."""
    env = {key: value for key, value in os.environ.items() if key.upper() not in _GIT_LOCATION}
    try:
        return subprocess.run(["git", "-C", root, *args], capture_output=True, env=env, **options)
    except FileNotFoundError:
        return None


def git_head(root):
    result = _git(root, "rev-parse", "--verify", "HEAD")
    return result.stdout.decode().strip() if result and not result.returncode else ""


def git_blobs(root, commit):
    if not commit:
        return {}
    tree = _git(root, "ls-tree", "-rz", commit, "--", ".")
    tree.check_returncode()
    blobs = {}
    for entry in tree.stdout.split(b"\0"):
        if entry:
            info, path = entry.split(b"\t", 1)
            blobs[os.fsdecode(path)] = info.split()[-1].decode()
    return blobs


def git_reachable(root, commits):
    """True when HEAD descends from every commit. One process, whatever the number of commits."""
    if not all(commits):
        return False
    result = _git(root, "rev-list", "--max-count=1", "--stdin",
                  input="\n".join([*commits, "^HEAD"]).encode() + b"\n")
    return bool(result) and result.returncode == 0 and not result.stdout.strip()


def available(root):
    """Whether the root's folder can be reached. A folder behind a closed parent counts as missing."""
    return os.path.isdir(root.path)


def unavailable(root):
    return ValueError(f"[roots.{root.name}] is unavailable: {root.path}. Restore the folder, "
                      "or change that table in config/knowledge.toml")


def files(root, boundaries, blocked=None):
    """Yield (relative path, file) for everything the root accepts.

    ``blocked`` collects what could not be inspected, which is not the same as absent: "folder/" for a
    directory ("" for the whole root) and "folder/file.md" for one file.
    """
    if not available(root):
        raise unavailable(root)
    blocked = set() if blocked is None else blocked
    base = os.fspath(root.path)
    boundaries = {os.fspath(path) for path in boundaries}

    def prefix_of(directory):
        return "" if directory == base else os.path.relpath(directory, base).replace(os.sep, "/") + "/"

    def closed(error):
        if not isinstance(error, (FileNotFoundError, NotADirectoryError)):  # those were removed meanwhile
            blocked.add(prefix_of(os.fspath(error.filename)) if error.filename else "")

    for directory, dirs, names in os.walk(base, onerror=closed):
        prefix = prefix_of(directory)
        if not os.access(directory, os.X_OK):  # its names can be listed, but nothing in it can be inspected
            blocked.add(prefix)
            dirs[:] = []
            continue
        dirs[:] = sorted(
            d for d in dirs
            if not d.startswith(".")
            and d not in DEFAULT_EXCLUDED_DIRS
            and os.path.join(directory, d) not in boundaries
            and (root.name != "home" or prefix or d in HOME_FOLDERS)
            and not root.excluded(prefix + d)
        )
        for name in sorted(names):
            path = prefix + name
            if not name.startswith(".") and root.accepts(path):
                file = os.path.join(directory, name)
                try:
                    regular = stat.S_ISREG(os.lstat(file).st_mode)
                except FileNotFoundError:
                    continue
                except OSError:
                    blocked.add(path)
                    continue
                if regular:
                    yield path, file


def _named_files(root, paths, blocked):
    for path in sorted(paths):
        file = root.path / path
        *folders, name = path.split("/")
        if (root.accepts(path) and not name.startswith(".")
                and not any(part.startswith(".") or part in DEFAULT_EXCLUDED_DIRS for part in folders)):
            try:
                regular = file.resolve() == file and stat.S_ISREG(os.lstat(file).st_mode)
            except (FileNotFoundError, NotADirectoryError):
                continue
            except OSError:
                blocked.add(path)
                continue
            if regular:
                yield path, file


def _under(path, blocked):
    return any(path == item or not item or (item.endswith("/") and path.startswith(item)) for item in blocked)


def home_files(home):
    """Paths the built-in home root indexes, for tools that verify index coverage."""
    for path, _ in files(home_root(home), {home}):
        yield path


@dataclass
class Delta:
    """What one root needs. ``moved`` means its Git HEAD differs from the last full comparison.

    ``unread`` lists indexed files that could not be inspected. They keep their rows and are not up to date.
    ``unnamed`` lists files that stay out because their name is not valid UTF-8, written as in _readable_name().
    """
    root: Root
    head: str
    moved: bool
    changed: list
    removed: list
    unread: list
    blocked: set
    unnamed: list

    def __bool__(self):
        return bool(self.moved or self.changed or self.removed)

    def warning(self):
        shown = sorted(self.blocked)
        more = f", and {len(shown) - 1} more" if len(shown) > 1 else ""
        return (f"warning: {self.root.name}:{shown[0]} cannot be read{more}. "
                "What was indexed there before may be out of date")


_SURROGATE = re.compile("[\ud800-\udfff]")


def _readable_name(path):
    """The path with each byte that is not UTF-8 written as an escape. It equals the path of every file that can be indexed.

    Python reads such a byte as a lone surrogate, which neither SQLite nor a citation can hold.
    """
    try:
        path.encode("utf-8")
        return path
    except UnicodeEncodeError:
        return _SURROGATE.sub(lambda found: ascii(found[0])[1:-1].replace("\\udc", "\\x"), path)


def _stamp(info):
    # ctime also catches edits that keep the modification time, and a permission that was fixed.
    return info.st_size, info.st_mtime_ns, info.st_ctime_ns


def scan(db, sources, *, names=None, paths=None, lenient=False):
    """Compare sources with the last build. Never writes, so it is safe on a read-only connection."""
    known = {}
    for repo, path, size, mtime, ctime, blob in db.execute("SELECT repo,path,size,mtime,ctime,blob FROM files"):
        known.setdefault(repo, {})[path] = (size, mtime, ctime), blob
    heads = dict(db.execute("SELECT repo,head FROM heads").fetchall())
    boundaries = {os.fspath(root.path) for root in sources}
    deltas = []
    for root in sources:
        if (names is not None and root.name not in names) or (paths is not None and root.name not in paths):
            continue
        if not available(root):
            if lenient:
                continue  # keep the last rows; they are reported STALE
            raise unavailable(root)
        head = git_head(root.path)
        moved = head != heads.get(root.name)
        blobs = git_blobs(root.path, head) if moved else {}
        old = known.get(root.name, {})
        blocked = set()
        if paths is None:
            candidates = files(root, boundaries, blocked)
        else:
            old = {path: old[path] for path in paths[root.name] if path in old}
            candidates = _named_files(root, paths[root.name], blocked)
        delta = Delta(root, head, moved, [], [], [], blocked, [])
        for path, file in candidates:
            if (name := _readable_name(path)) != path:
                delta.unnamed.append(name)
                continue
            try:
                stamp = _stamp(os.stat(file))
            except FileNotFoundError:
                continue
            except OSError:
                blocked.add(path)
                continue
            last = old.pop(path, None)
            if not last or last[0] != stamp or (moved and last[1] != blobs.get(path)):
                delta.changed.append((path, stamp))
        for path in old:
            (delta.unread if _under(path, blocked) else delta.removed).append(path)
        deltas.append(delta)
    return deltas


def unbuilt(db):
    """True when no build ever finished, so there is nothing to answer from."""
    return (not db.execute("SELECT 1 FROM sqlite_master WHERE name='settings'").fetchone()
            or not db.execute("SELECT 1 FROM settings").fetchone())


def built(db, sources):
    """True when the index exists and was built for exactly these sources and this policy."""
    return not unbuilt(db) and db.execute("SELECT signature FROM settings").fetchone()[0] == signature(sources)


def _schema(db):
    """Create what is missing and return the search backend this SQLite offers."""
    db.execute("CREATE TABLE IF NOT EXISTS settings(signature TEXT, backend TEXT)")
    db.execute("""CREATE TABLE IF NOT EXISTS chunks(id INTEGER PRIMARY KEY, repo TEXT, path TEXT,
        start INTEGER, end INTEGER, text TEXT, revision TEXT, head TEXT, mtime INTEGER,
        digest TEXT, class TEXT, visibility TEXT, blob TEXT)""")
    db.execute("CREATE INDEX IF NOT EXISTS by_path ON chunks(repo,path)")
    # Every compared file, including those that yield no chunk (empty, binary, secret, unreadable).
    db.execute("""CREATE TABLE IF NOT EXISTS files(repo TEXT, path TEXT, size INTEGER, mtime INTEGER,
        ctime INTEGER, blob TEXT, digest TEXT, PRIMARY KEY(repo,path)) WITHOUT ROWID""")
    db.execute("CREATE TABLE IF NOT EXISTS heads(repo TEXT PRIMARY KEY, head TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS refs(src INTEGER, kind TEXT, raw TEXT)")
    db.execute("CREATE INDEX IF NOT EXISTS refs_src ON refs(src)")
    db.execute("""CREATE TABLE IF NOT EXISTS vectors(key TEXT, space TEXT, vector BLOB,
        PRIMARY KEY(key,space)) WITHOUT ROWID""")
    db.execute("CREATE TABLE IF NOT EXISTS file_meta(repo TEXT, path TEXT, kind TEXT, value TEXT)")
    db.execute("CREATE INDEX IF NOT EXISTS file_meta_lookup ON file_meta(repo, kind, value)")
    db.execute("CREATE INDEX IF NOT EXISTS file_meta_path ON file_meta(repo, path)")
    try:
        db.execute("CREATE VIRTUAL TABLE temp.fts_probe USING fts5(text)")
        db.execute("DROP TABLE temp.fts_probe")
        db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS lexical USING fts5(text)")
        return "fts5"
    except sqlite3.OperationalError as error:
        if "no such module: fts5" not in str(error):
            raise
        return "python"


def word_tables(db):
    """The full-text tables that this index has. None on an SQLite without FTS5."""
    return [name for name in WORD_TABLES if db.execute("SELECT 1 FROM sqlite_master WHERE name=?", (name,)).fetchone()]


def _stemming(db):
    try:
        db.execute(f"CREATE VIRTUAL TABLE temp.stem_probe USING fts5(text{WORD_TABLES['lexical_stem']})")
        db.execute("DROP TABLE temp.stem_probe")
        return True
    except sqlite3.OperationalError:
        return False


def to_stderr(message):
    """Where a message goes when nobody asked for it. A server that answers several clients passes a function of its own."""
    print(message, file=sys.stderr)


def update(db, sources, full=False, home_paths=None, *, names=None, lenient=False, say=to_stderr):
    """Apply every difference in one transaction. ``names`` limits the comparison to those roots, and ``say`` gets each warning.

    The result counts ``withheld`` passages, left out because they look like secrets, and ``unread`` files,
    which are indexed or were before this rebuild but cannot be inspected now. ``unclear_files`` names those that stay out
    because the root excludes tags and their frontmatter could not be read, and ``unnamed_files`` those whose name is not UTF-8.
    """
    # A spilled page cache would lock readers out for the whole build instead of the final commit.
    db.execute("PRAGMA cache_spill=OFF")
    db.execute("BEGIN IMMEDIATE")
    backend = _schema(db)
    previous = db.execute("SELECT * FROM settings").fetchone()
    scope = set(names) if names is not None else None
    tables = [] if backend != "fts5" else list(WORD_TABLES) if _stemming(db) else ["lexical"]
    reset = full or not previous or tuple(previous) != (signature(sources), backend) or (
        backend == "fts5" and tables != word_tables(db))
    before = {}
    if reset:
        for repo, path in db.execute("SELECT repo,path FROM files"):
            before.setdefault(repo, set()).add(path)
        for table in WORD_TABLES if tables else ():
            db.execute(f"DROP TABLE IF EXISTS {table}")
        for table in tables:
            db.execute(f"CREATE VIRTUAL TABLE {table} USING fts5(text{WORD_TABLES[table]})")
        for table in ("chunks", "files", "heads", "refs", "file_meta"):
            db.execute(f"DELETE FROM {table}")
        names = None

    def remove(key):
        if reset:
            return
        ids = "(SELECT id FROM chunks WHERE repo=? AND path=?)"
        for table in tables:
            db.execute(f"DELETE FROM {table} WHERE rowid IN {ids}", key)
        db.execute(f"DELETE FROM refs WHERE src IN {ids}", key)
        db.execute("DELETE FROM file_meta WHERE repo=? AND path=?", key)
        db.execute("DELETE FROM chunks WHERE repo=? AND path=?", key)
        db.execute("DELETE FROM files WHERE repo=? AND path=?", key)

    touched = None
    if home_paths is not None and not reset:
        touched = {}
        home = next(root.path for root in sources if root.name == "home")
        by_depth = sorted(sources, key=lambda root: len(root.path.parts), reverse=True)
        for path in home_paths:
            absolute = home / path
            root = next(root for root in by_depth if absolute.is_relative_to(root.path))
            touched.setdefault(root.name, set()).add(absolute.relative_to(root.path).as_posix())
    changed = removed = withheld = unread = 0
    unclear, unnamed = [], []
    relink = reset
    whole = all(available(root) for root in sources)
    for delta in scan(db, sources, names=names, paths=touched, lenient=lenient):
        root, head = delta.root, delta.head
        if reset and delta.blocked:
            # The rebuild dropped these rows. An empty entry keeps the files known, so they stay reported as
            # out of date until they can be read or are really gone.
            delta.unread = sorted(path for path in before.get(root.name, ())
                                  if root.accepts(path) and _under(path, delta.blocked))
            db.executemany("INSERT OR REPLACE INTO files VALUES(?,?,-1,-1,-1,NULL,NULL)",
                           ((root.name, path) for path in delta.unread))
        if delta.blocked and (reset or delta.unread):
            say(delta.warning())
        unnamed += [f"{root.name}:{path}" for path in delta.unnamed]
        if scope is None or root.name in scope:
            unread += len(delta.unread)
        whole = whole and not delta.unread
        if not delta:
            continue
        blobs = git_blobs(root.path, head)
        for path in delta.removed:
            remove((root.name, path))
            removed, relink = removed + 1, True
        if delta.moved and touched is None:
            if not delta.unread:  # otherwise the comparison with this commit is not finished
                db.execute("INSERT OR REPLACE INTO heads VALUES(?,?)", (root.name, head))
            used = [r[0] for r in db.execute("SELECT DISTINCT head FROM chunks WHERE repo=?", (root.name,))]
            # A commit an unchanged file was read at stays a valid citation while HEAD descends from it.
            if used and not git_reachable(root.path, used):
                relink = True
                compared = {r[0] for r in db.execute("SELECT DISTINCT path FROM chunks WHERE repo=?", (root.name,))}
                db.executemany("""UPDATE chunks SET head=?, revision=CASE WHEN revision=head
                                  THEN ? ELSE revision END WHERE repo=? AND path=?""",
                               ((head, head, root.name, path) for path in compared.difference(delta.unread)))
        for path, stamp in delta.changed:
            key = root.name, path
            changed += 1
            blob = blobs.get(path)
            digest = None
            raw, lines = b"", []
            if stamp[0] <= MAX_BYTES:
                try:
                    raw, lines = _read(root.path, path)
                    digest = hashlib.sha256(raw).hexdigest()
                except UnicodeDecodeError:
                    pass
                except (OSError, ValueError) as error:
                    # Fixing a POSIX permission moves ctime, so that file can be remembered as compared.
                    # Anything else, such as a file another Windows program holds open, is tried again.
                    if os.name == "nt" or not isinstance(error, PermissionError):
                        remove(key)
                        relink, whole = True, False
                        continue
                    say(f"warning: {root.name}:{path} cannot be read, so it is not indexed")
            if b"\0" in raw:
                lines = []
            last = db.execute("SELECT digest,blob FROM files WHERE repo=? AND path=?", key).fetchone()
            oid = hashlib.new("sha256" if len(head) == 64 else "sha1",
                              f"blob {len(raw)}\0".encode() + raw).hexdigest()
            revision = head if digest and oid == blob else f"worktree-{digest}"
            if digest and last and tuple(last) == (digest, blob):
                db.execute("UPDATE chunks SET mtime=? WHERE repo=? AND path=?", (stamp[1], *key))
            elif digest and last and last[0] == digest:
                relink = True
                db.execute("UPDATE chunks SET revision=?,head=?,mtime=?,blob=? WHERE repo=? AND path=?",
                           (revision, head, stamp[1], blob, *key))
            else:
                remove(key)
                relink = True
                if lines:
                    lines[0] = lines[0].removeprefix(BOM)  # it would hide the first heading and the frontmatter
                meta, complete = file_meta("".join(lines))
                if root.withholds(meta, complete):
                    if not complete:
                        unclear.append(f"{root.name}:{path}")
                    lines, meta = [], ()  # its row in `files` still says that it was compared
                db.executemany("INSERT INTO file_meta VALUES(?,?,?,?)", ((*key, *item) for item in sorted(meta)))
                kind = evidence(path, root.name == "home")
                keys = private_key_ranges(lines)
                for start, end, body in _split(lines):
                    if has_secret(body) or overlaps(keys, start, end):
                        withheld += 1
                        if kind == "standing rule":
                            say(f"warning: {root.name}:{path} lines {start}-{end} look like they contain a secret, "
                                "so `wayslate ask` cannot show these rules. Remove the value")
                        continue
                    cur = db.execute("INSERT INTO chunks VALUES(NULL,?,?,?,?,?,?,?,?,?,?,?,?)",
                                     (*key, start, end, body, revision, head, stamp[1],
                                      digest, kind, root.visibility, blob))
                    db.executemany("INSERT INTO refs VALUES(?,?,?)",
                                   ((cur.lastrowid, *reference) for reference in extract(body)))
                    for table in tables:
                        db.execute(f"INSERT INTO {table}(rowid,text) VALUES(?,?)", (cur.lastrowid, body))
            db.execute("INSERT OR REPLACE INTO files VALUES(?,?,?,?,?,?,?)", (*key, *stamp, blob, digest))
    if relink:
        rebuild_edges(db, {root.name for root in sources})
        # Text that left the index leaves no vector behind. A folder that is only offline comes back with the same text, and
        # a rebuild without it would throw away everything that was embedded for it.
        cached = {row[0] for row in db.execute("SELECT DISTINCT key FROM vectors")} if whole else ()
        if cached:
            live = {text_key(row[0]) for row in db.execute(f"SELECT substr(text,1,{EMBED_CHARS}) FROM chunks")}
            db.executemany("DELETE FROM vectors WHERE key=?", ((key,) for key in cached - live))
    if reset:
        db.execute("DELETE FROM settings")
        db.execute("INSERT INTO settings VALUES(?,?)", (signature(sources), backend))
    return {"backend": backend, "updated_files": changed, "removed_files": removed,
            "withheld_passages": withheld, "unread_files": unread, "unclear_files": unclear, "unnamed_files": unnamed}
