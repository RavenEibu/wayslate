"""Resolve only explicit, unambiguous references into directed chunk edges."""
import posixpath
import re
import unicodedata
from collections import defaultdict
from pathlib import PurePosixPath
from typing import NamedTuple
from urllib.parse import unquote

try:
    from tools.text_files import split_frontmatter
except ModuleNotFoundError:
    from text_files import split_frontmatter

REFERENCE = re.compile(
    r"\[[^\]\n]*\]\((?P<link>[^)\n]+)\)"
    r"|!?\[\[(?P<wikilink>[^\]\n]+)\]\]"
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


def fold(text):
    """One spelling for names that people type in any letter case, and that a Mac can store with separate accents."""
    return unicodedata.normalize("NFC", text).casefold()


def split_wikilink(raw):
    """(target, heading) of the inside of `[[target#heading|shown text]]`, as written. A table writes the bar as `\\|`."""
    target, _, heading = re.split(r"\\?\|", raw, maxsplit=1)[0].partition("#")
    return target.strip(), heading.strip()


def relative_wikilink(target):
    """Whether a target is a path from the folder of its own note, such as `../garden/Rose` or `./Rose`."""
    return target.startswith("./") or ".." in target.split("/")


def _from_folder(folder, target):
    return posixpath.normpath(posixpath.join(folder, target))


def parse_wikilink(raw, folder=""):
    """Return (target, heading or None), or None for what names no note below the same root.

    `folder` is the one of the note with the link. A path that climbs out of the root from there names nothing.
    """
    target, heading = split_wikilink(raw)
    if not target or "://" in target or target.startswith("/"):
        return None
    if relative_wikilink(target) and _from_folder(folder, target).split("/")[0] == "..":
        return None
    return target, heading or None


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


def _note(path):
    return fold(posixpath.normpath(path)).removesuffix(".md")


def _heading(text):
    """Obsidian leaves these signs out when it links to a heading."""
    return " ".join(fold(re.sub(r"[#|^:%\[\]\\]", " ", text)).split())


class Notes:
    """Finds the one chunk that a wikilink names. It never leaves the repository, and two candidates are none."""

    def __init__(self, db, files):
        self.db = db
        self.exact, self.named, self.aliases = defaultdict(set), defaultdict(set), defaultdict(set)
        for repo, path in files:
            self.exact[repo, _note(path)].add(path)
            self.named[repo, _note(path).rpartition("/")[2]].add(path)
        for repo, alias, path in db.execute("SELECT repo,value,path FROM file_meta WHERE kind='alias'"):
            if (repo, path) in files:
                self.aliases[repo, alias].add(path)
        self.leads = {}

    def files(self, repo, target, folder=""):
        """By path, then by the end of the path (for a bare name that is the file name), then by alias.

        `../garden/Rose` counts only as the path from `folder`, that of the note with the link.
        """
        if relative_wikilink(target):
            found = self.exact.get((repo, _note(_from_folder(folder, target))), ())
            if found or ".." in target.split("/"):
                return found
        note = _note(target)
        return (self.exact.get((repo, note))
                or {path for path in self.named.get((repo, note.rpartition("/")[2]), ()) if f"/{_note(path)}".endswith(f"/{note}")}
                or self.aliases.get((repo, fold(target)), ()))

    def chunk(self, repo, raw, folder=""):
        parsed = parse_wikilink(raw, folder)
        files = self.files(repo, parsed[0], folder) if parsed else ()
        if len(files) != 1:
            return None
        key = repo, next(iter(files))
        if key not in self.leads:
            self.leads[key] = self.db.execute("""SELECT id, CASE WHEN start=1 THEN text ELSE substr(text,1,1000) END
                FROM chunks WHERE repo=? AND path=? ORDER BY start""", key).fetchall()
        leads = self.leads[key]
        if parsed[1]:
            # `#Setup#Linux` names a heading below another one.
            wanted = {_heading(parsed[1]), _heading(parsed[1].rpartition("#")[2])} - {""}
            for chunk, text in leads:
                for line in filter(str.strip, text.splitlines()):
                    if not line.startswith("#"):
                        break
                    if _heading(line) in wanted:
                        return chunk
        first = leads[0][1]
        # A chunk with nothing but the frontmatter says little about a note that has a text.
        return leads[len(leads) > 1 and split_frontmatter(first)[1] == len(first.splitlines())][0]


def rebuild_edges(db, names=()):
    db.execute("""CREATE TABLE IF NOT EXISTS edges(src INTEGER, dst INTEGER,
               kind TEXT DEFAULT 'EXPLICIT', PRIMARY KEY(src,dst))""")
    db.execute("CREATE INDEX IF NOT EXISTS edges_dst ON edges(dst)")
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
    notes = Notes(db, paths.keys())
    edges = set()
    for repo, path, src, kind, raw in db.execute(
            "SELECT repo,path,src,kind,raw FROM refs JOIN chunks ON chunks.id=refs.src"):
        line = end_line = revision = None
        if kind == "wikilink":
            dst = notes.chunk(repo, raw, posixpath.dirname(path))
            if dst not in (None, src):
                edges.add((src, dst))
            continue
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
