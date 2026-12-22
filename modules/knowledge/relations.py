"""Resolve only explicit, unambiguous references into directed chunk edges."""
import posixpath
import re
from collections import defaultdict
from pathlib import PurePosixPath
from typing import NamedTuple
from urllib.parse import unquote

REFERENCE = re.compile(
    r"\[[^\]\n]*\]\((?P<link>[^)\n]+)\)"
    r"|(?<![\w-])(?P<named>(?:skill|lesson):[\w-]+)"
    r"|(?<![\w/.-])(?P<qualified>[\w-]+:(?!//)[\w./%-]+(?::L\d+(?:-L\d+)?(?:@[\w-]+)?)?)"
    r"|(?<![\w/.-])(?P<file>(?:[\w-]+:)?(?:[\w./-]+/)?[\w.-]+\.[\w-]+"
    r"(?::L\d+(?:-L\d+)?(?:@[\w-]+)?)?)(?![\w/-])"
    r"|(?<![\w/])(?P<alias>/[\w-]+|[A-Z]{2,}-\d+|\d{8}T\d{6}Z-[\w-]+)(?![\w/-])"
)
# Overlapping scan: also sees a qualified name inside a link label or a link target.
QUALIFIED = re.compile(r"(?<![\w/.-])[\w-]+:(?!//)[\w./%-]+(?::L\d+(?:-L\d+)?(?:@[\w-]+)?)?")
_LOCATION = re.compile(r":L(\d+)(?:-L(\d+))?(?:@([\w-]+))?$")
_SCHEMES = frozenset({"http", "https", "mailto", "tel", "sms", "ftp", "ftps", "file", "data", "urn",
                      "ws", "wss", "localhost"})
_EXTENSION = re.compile(r"[^/]\.[A-Za-z][\w-]{0,15}$")
_VERSION = re.compile(r"v?\d+(?:\.(?:\d+|[xX]))+$")


class Reference(NamedTuple):
    """repo is None for a path relative to the source document."""
    repo: str | None
    path: str
    line: int | None = None
    end_line: int | None = None
    revision: str | None = None


def parse_reference(raw, names):
    """Classify a file reference, or return None for prose, URLs, times, ratios and tags.

    ``name:target`` crosses roots only when ``name`` is a configured root or ``target``
    is a file path (an extension or an ``:L<n>`` location). An unknown root is still
    returned, so callers can treat it exactly like a restricted one.
    """
    ref = unquote(raw).split("#")[0].strip()
    if not ref or "://" in ref:
        return None
    line = end_line = revision = None
    location = _LOCATION.search(ref)
    if location:
        line = int(location[1])
        end_line = int(location[2] or line)
        revision = location[3]
        ref = ref[:location.start()]
    if ":" not in ref:
        return Reference(None, ref, line, end_line, revision)
    name, target = ref.split(":", 1)
    known = name if name in names else next((n for n in sorted(names) if n.casefold() == name.casefold()), None)
    if known is not None:
        return Reference(known, target, line, end_line, revision)
    if name.casefold() in _SCHEMES or (re.fullmatch("[A-Za-z]", name) and target[:1] in ("/", "\\")):
        return None
    bare = target.rstrip(".")
    if line is None and (not _EXTENSION.search(bare) or _VERSION.match(bare)):
        return None
    return Reference(name, target, line, end_line, revision)


def extract(text):
    """Every explicit reference in one chunk. Stored at insert time so a refresh never rescans text."""
    for match in REFERENCE.finditer(text):
        kind = match.lastgroup
        yield kind, match[kind]


def rebuild_edges(db, names=()):
    db.execute("""CREATE TABLE IF NOT EXISTS edges(src INTEGER, dst INTEGER,
               kind TEXT DEFAULT 'EXPLICIT', PRIMARY KEY(src,dst))""")
    db.execute("DELETE FROM edges")
    paths = defaultdict(list)
    aliases = defaultdict(set)
    for row in db.execute("SELECT repo,path,start,end,id,revision FROM chunks ORDER BY start"):
        repo, path, start, end, cid, revision = row
        if (repo, path) not in paths:
            file = PurePosixPath(path)
            if file.name == "SKILL.md":
                aliases[repo, "/" + file.parent.name].add((repo, path))
            if "lessons" in file.parts or "applied" in file.parts:
                aliases[repo, file.stem].add((repo, path))
        paths[repo, path].append((start, end, cid, revision))

    names = {*names, *(repo for repo, _ in paths)}
    edges = set()
    for repo, path, src, kind, raw in db.execute(
            "SELECT repo,path,src,kind,raw FROM refs JOIN chunks ON chunks.id=refs.src"):
        line = end_line = revision = None
        if kind in ("alias", "named"):
            alias = raw
            if kind == "named":
                scheme, name = raw.split(":", 1)
                alias = "/" + name if scheme == "skill" else name
            targets = aliases.get((repo, alias), ())
            if len(targets) != 1:
                continue
            key = next(iter(targets))
        else:
            reference = parse_reference(raw if kind == "link" else raw.rstrip("."), names)
            if reference is None:
                continue
            line, end_line, revision = reference[2:]
            if reference.repo is not None:
                key = reference.repo, reference.path
            else:
                key = repo, posixpath.normpath(posixpath.join(posixpath.dirname(path), reference.path))
                if key not in paths and kind != "link":
                    key = repo, reference.path
        for start, end, dst, target_revision in paths.get(key, ()):
            if (line is None or start <= line <= end_line <= end) and revision in (None, target_revision):
                if src != dst:
                    edges.add((src, dst))
                break
    db.executemany("INSERT INTO edges(src,dst) VALUES(?,?)", edges)
