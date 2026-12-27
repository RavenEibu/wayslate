"""Read the text files that people write: with or without a byte order mark, and with YAML frontmatter on top.

Some Windows editors start a file with a byte order mark. TOML and JSON do not allow it, and it hides the first `---` of a
Markdown file. The frontmatter reader knows the part of YAML that notes use: text, lists, one level of `key: value`, and the
same written like JSON. It needs no library and never runs or converts anything, so `2026-12-01`, `yes` and `1.10` stay the
text that was written. It also says what it could not read, because a check that looks for a tag must not take that for "no tag".
"""
from __future__ import annotations

from bisect import bisect_right
from itertools import accumulate
import re
from pathlib import Path
from typing import NamedTuple

BOM = "\ufeff"
_COLON = re.compile(r":(?:[ \t]|$)")  # behind a key. The one in `https://` has no space
_ITEM = re.compile(r"\s*-(?:\s|$)")
_SIGN = re.compile(r"[&*!|>]|[-?](?:\s|\Z)")  # at the start of a text, YAML gives these a meaning
_BLOCK = re.compile(r"([|>])[+-]?([1-9]?)[+-]?(?:[ \t]+#.*)?")
_ESCAPE = re.compile(r"\\(?:x([0-9A-Fa-f]{2})|u([0-9A-Fa-f]{4})|U(000[0-9A-Fa-f]{5}|0010[0-9A-Fa-f]{4})|(.))", re.S)
_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", "0": "\0", '"': '"', "\\": "\\", "/": "/", " ": " "}
_QUOTED = {'"': re.compile(r'"((?:\\.|[^"\\])*)"', re.S), "'": re.compile(r"'((?:''|[^'])*)'")}
# A comment has a space behind its `#`. YAML also hides `#garden`, but people write a tag that way.
_COMMENT = re.compile(r"(?<!\S)#(?!\S).*")
_GAP = re.compile(r"(?:\s+|#(?!\S)[^\n]*)*")
_FLOW_TEXT = re.compile(r"(?:(?!\s#(?!\S)|:(?:[\s,\[\]{}]|\Z))[^,\[\]{}])+")
# A first line that opens the frontmatter of another tool, or YAML with something before or behind the `---`.
_OTHER_OPENING = re.compile(r"\ufeff?\s*(?:---(?:\s|\Z)|\+\+\+[ \t]*(?:[\r\n]|\Z))")
_DEPTH = 8  # lists in lists


class Unreadable(ValueError):
    """YAML that this reader does not know, or that is wrong."""


class Frontmatter(NamedTuple):
    """`unread` names each key whose value holds more keys, or lists of them, which are left out. The empty name in it says
    that something could not be read at all, so any key or part of a value may be missing."""
    data: dict[str, str | list[str]] | None
    end: int  # the index of the first line behind it
    unread: frozenset[str] = frozenset()


def read_utf8_bom_safe(path: Path | str) -> str:
    """The text of a UTF-8 file, without its byte order mark. Line ends stay as they are."""
    return Path(path).read_bytes().decode("utf-8-sig")


def read_frontmatter(text: str) -> Frontmatter:
    """The frontmatter of a Markdown text, and what of it could not be read."""
    lines = text.removeprefix(BOM).splitlines()
    if not lines or lines[0].rstrip() != "---":
        return Frontmatter(None, 0, frozenset([""] if _OTHER_OPENING.match(text) else ()))
    end = next((number for number, line in enumerate(lines[1:], 1) if line.rstrip() in ("---", "...")), None)
    if end is None:
        return Frontmatter(None, 0, frozenset([""]))
    unread: set[str] = set()
    return Frontmatter(_mapping(lines[1:end], unread), end + 1, frozenset(unread))


def split_frontmatter(text: str) -> tuple[dict[str, str | list[str]] | None, int]:
    """Return (the frontmatter, the index of the first line behind it).

    That is (None, 0) for a text that does not start with a `---` line, or never closes it: then the line is a rule.
    """
    return read_frontmatter(text)[:2]


def parse_frontmatter(text: str) -> dict[str, str | list[str]] | None:
    """The frontmatter of a Markdown text as {key: text or list of texts}, or None when it has none.

    A key without a value is an empty text. Keys inside another key are left out, and the last of two equal keys counts.
    """
    return read_frontmatter(text).data


def as_list(value: str | list[str] | None) -> list[str]:
    """`tags: garden`, `tags: garden, notes` and a real list all mean a list."""
    if isinstance(value, list):
        return [item for item in value if item]
    return [part.strip() for part in (value or "").split(",") if part.strip()]


def _depth(line):
    return len(line) - len(line.lstrip())


def _is_content(line):
    return bool(line.strip()) and not line.lstrip().startswith("#")


def _mapping(lines, unread):
    data, number = {}, 0
    text, starts = "\n".join(lines), [0, *accumulate(len(line) + 1 for line in lines)]

    def flow(row, column):
        """Read the `[...]` or `{...}` that starts there. Return it and the number of the row behind it."""
        value, end = _flow(text, starts[row] + column)
        last = bisect_right(starts, end - 1) - 1
        if not _nothing(text[end:starts[last + 1] - 1]):
            unread.add("")
        return value, last + 1

    while number < len(lines):
        row, line = number, lines[number].rstrip()
        number += 1
        if not line or line[0] == "#":
            continue
        if line[0] == "{" and not data:  # the whole frontmatter is written like JSON
            try:
                found, number = flow(row, 0)
            except Unreadable:
                unread.add("")
                continue
            data = {key: _simple(value, key, unread) for key, value in found.items()}
            continue
        colon = _COLON.search(line)
        if not colon or not _is_content(line) or line[0] in " \t-?&*!|>%@`[]{},":  # not a key of the first level
            if _is_content(line):
                unread.add("")
            continue
        value = line[colon.end():].lstrip()
        value = "" if _COMMENT.match(value) else value
        start = number
        # What belongs to a key is indented. A list may also start right below its key.
        while number < len(lines) and (not lines[number].strip() or lines[number][0] in " \t"
                                       or not value and (lines[number][0] == "#" or _ITEM.match(lines[number]))):
            number += 1
        below = lines[start:number]
        key = line[:colon.start()]
        try:
            key = _text([key])
            if key in data or key == "<<":  # `<<` takes over the keys of another place
                unread.add("")
            first = next((n for n in range(start, number) if _is_content(lines[n])), None)
            if value[:1] in ("[", "{"):
                value, number = flow(row, len(line) - len(value))
            elif not value and first is not None and lines[first].lstrip()[0] in "[{":
                value, number = flow(first, _depth(lines[first]))
            else:
                value = _value(value, below, key, unread)
            data[key] = _simple(value, key, unread)
        except Unreadable:
            unread.add("")
            data[key] = " ".join(filter(None, map(str.strip, [value, *below])))
    return data


def _simple(value, key, unread):
    """A value as a text or a list of texts. A list in a list, such as `[[Note]]`, becomes one."""
    if isinstance(value, dict):
        unread.add(key)
        return ""
    if isinstance(value, str):
        return value
    found = []
    for item in value:
        item = _simple(item, key, unread)
        found += item if isinstance(item, list) else [item] if item else []
    return found


def _value(value, below, key, unread):
    if value[:1] in ("|", ">"):
        if not (block := _BLOCK.fullmatch(value)):
            raise Unreadable
        return _block(below, block[1], bool(block[2]))
    below = list(filter(_is_content, below))
    if value or not below or not (_ITEM.match(below[0]) or _COLON.search(below[0])):
        return _text([value, *below])
    depth = _depth(below[0])
    if any(_depth(line) < depth for line in below):
        raise Unreadable
    if not _ITEM.match(below[0]):  # more keys, and no list
        unread.add(key)
        return ""
    items = []
    for line in below:
        if _depth(line) > depth:
            items[-1].append(line)
        elif _ITEM.match(line):
            items.append([line.strip()[1:]])
        else:
            raise Unreadable
    return [_item(item, key, unread) for item in items]


def _item(lines, key, unread):
    if not lines[0].strip() or _COMMENT.match(lines[0].strip()):
        lines = lines[1:] or [""]
    first = lines[0].strip()
    if first[:1] in ("[", "{"):
        text = "\n".join(lines).strip()
        value, end = _flow(text, 0)
        if not _nothing(text[end:]):
            raise Unreadable
        return value
    if any(map(_ITEM.match, lines)) or first[:1] in ("|", ">", "?") or first[:1] not in _QUOTED and _COLON.search(first):
        unread.add(key)  # keys, a list or a long text of its own
        return "" if _SIGN.match(first) else _text([first])
    return _text(lines)


def _block(lines, style, exact):
    """The text below `|`, which keeps its lines, or `>`, which joins them."""
    while lines and not lines[-1].strip():
        lines = lines[:-1]
    depths = [_depth(line) for line in lines if line.strip()]
    depth = min(depths, default=0)
    if depths and depths[0] > depth and not exact:
        raise Unreadable  # the first line sets the depth, so the others are outside
    lines = [line[depth:].rstrip() for line in lines]
    if style == "|":
        return "\n".join(lines)
    return re.sub(r"\n+", lambda gap: " " if len(gap[0]) == 1 else gap[0][1:], "\n".join(lines))


def _nothing(rest):
    """Whether only a comment follows on the line."""
    rest = rest.strip()
    return not rest or rest[0] == "#" and "\n" not in rest


def _join(text):
    return " ".join(filter(None, map(str.strip, text.split("\n"))))


def _text(lines):
    """A text with or without quotes, on one or more lines."""
    text = "\n".join(lines).strip()
    if text[:1] in _QUOTED:
        value, end = _quoted(text, 0)
        if not _nothing(text[end:]):
            raise Unreadable
        return value
    lines = [_COMMENT.sub("", line) for line in text.split("\n")]
    # Also a key in the wrong place, and `#word` above more lines, which is a tag or a comment on them.
    if _SIGN.match(text) or any(map(_COLON.search, lines[1:])) or text[:1] == "#" and lines[1:]:
        raise Unreadable
    return _join("\n".join(lines))


def _quoted(text, at):
    """Return (the text between the quotes that start here, the index behind them)."""
    found = _QUOTED[text[at]].match(text, at)
    if not found:
        raise Unreadable
    value = _join(found[1]) if "\n" in found[1] else found[1]
    if text[at] == "'":
        return value.replace("''", "'"), found.end()
    value = _ESCAPE.sub(_unescape, value)
    if re.search("[\ud800-\udfff]", value):  # JSON writes an emoji as two halves
        value = value.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")
    return value, found.end()


def _unescape(match):
    if code := match[1] or match[2] or match[3]:
        return chr(int(code, 16))
    if match[4] not in _ESCAPES:
        raise Unreadable
    return _ESCAPES[match[4]]


def _flow(text, at, depth=1):
    """Read `[a, "b, c"]` or `{a: b}`, on one or more lines. Return (a list or a dict, the index behind it)."""
    if depth > _DEPTH:
        raise Unreadable
    found, closing = ([], "]") if text[at] == "[" else ({}, "}")
    at = _GAP.match(text, at + 1).end()
    while text[at:at + 1] != closing:
        start = at
        key, at = _flow_value(text, at, depth)
        one_line = "\n" not in text[start:at]
        at = _GAP.match(text, at).end()
        pair = text[at:at + 1] == ":"
        value = ""
        if pair:
            at = _GAP.match(text, at + 1).end()
            if text[at:at + 1] not in (",", closing):
                value, at = _flow_value(text, at, depth)
                at = _GAP.match(text, at).end()
        if (pair or closing == "}") and not (isinstance(key, str) and one_line):
            raise Unreadable
        if closing == "]":
            found.append({key: value} if pair else key)
        elif key in found or key == "<<":
            raise Unreadable
        else:
            found[key] = value
        if text[at:at + 1] == ",":
            at = _GAP.match(text, at + 1).end()
        elif text[at:at + 1] != closing:
            raise Unreadable
    return found, at + 1


def _flow_value(text, at, depth):
    sign = text[at:at + 1]
    if sign in ("[", "{"):
        return _flow(text, at, depth + 1)
    if sign in _QUOTED:
        return _quoted(text, at)
    found = _FLOW_TEXT.match(text, at)
    if not found or _SIGN.match(found[0]):
        raise Unreadable
    return _join(found[0]), found.end()
