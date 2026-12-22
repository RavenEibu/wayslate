"""One parser for captured lessons, shared by capture, review, and apply."""
from dataclasses import dataclass
import hashlib
from pathlib import Path
import re

from .common import is_link

# Git may rewrite line endings on checkout, so accept LF and CRLF front matter.
_LESSON = re.compile(rb"\A(?:\xef\xbb\xbf)?---\r?\n(.*?)\r?\n---\r?\n\r?\n(.*)\Z", re.S)


@dataclass(frozen=True)
class Lesson:
    meta: dict
    body: bytes
    sha256: str     # always computed from the body, never copied from the front matter
    verified: bool  # whether the recorded digest matches the body


def newlines(data):
    return data.replace(b"\r\n", b"\n")


def parse(data):
    """Return the lesson, or None when the file has no lesson front matter."""
    match = _LESSON.match(data)
    if not match:
        return None
    header, body = match.groups()
    meta = {}
    for line in header.decode("utf-8", errors="replace").splitlines():
        key, separator, value = line.partition(":")
        if separator:
            meta[key.strip()] = value.strip()
    recorded = meta.get("sha")
    unix = newlines(body)
    # A checkout that only converted line endings still holds the same lesson.
    for variant in (body, unix, unix.replace(b"\n", b"\r\n")):
        digest = hashlib.sha256(variant).hexdigest()
        if digest == recorded:
            return Lesson(meta, body, digest, True)
    return Lesson(meta, body, hashlib.sha256(body).hexdigest(), False)


def lesson_path(folder, name):
    """Locate a lesson by plain filename without following links."""
    path = folder / name
    if Path(name).name != name or "\\" in name or path.suffix != ".md" or is_link(folder) or is_link(path):
        raise ValueError("expected an inbox lesson filename")
    return path
