"""Read the text files that people write: with or without a byte order mark, and with YAML frontmatter on top.

Some Windows editors start a file with a byte order mark. TOML and JSON do not allow it, and it hides the first `---` of a
Markdown file. The frontmatter reader knows the part of YAML that notes use: text, lists and one level of `key: value`. It
needs no library and never runs or converts anything, so `2026-12-01`, `yes` and `1.10` stay the text that was written.
"""
from __future__ import annotations

import re
from pathlib import Path

BOM = "\ufeff"
_COLON = re.compile(r":(?:[ \t]|$)")  # behind a key. The one in `https://` has no space
_ITEM = re.compile(r"\s*-(?:\s|$)")
_BLOCK = re.compile(r"([|>])[+-]?[1-9]?[+-]?(?:[ \t]+#.*)?")
_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "0": "\0", '"': '"', "\\": "\\", "/": "/", " ": " "}


def read_utf8_bom_safe(path: Path | str) -> str:
    """The text of a UTF-8 file, without its byte order mark. Line ends stay as they are."""
    return Path(path).read_bytes().decode("utf-8-sig")


def split_frontmatter(text: str) -> tuple[dict[str, str | list[str]] | None, int]:
    """Return (the frontmatter, the index of the first line behind it).

    That is (None, 0) for a text that does not start with a `---` line, or never closes it: then the line is a rule.
    """
    lines = text.removeprefix(BOM).splitlines()
    if not lines or lines[0].rstrip() != "---":
        return None, 0
    end = next((number for number, line in enumerate(lines[1:], 1) if line.rstrip() in ("---", "...")), None)
    return (None, 0) if end is None else (_mapping(lines[1:end]), end + 1)


def parse_frontmatter(text: str) -> dict[str, str | list[str]] | None:
    """The frontmatter of a Markdown text as {key: text or list of texts}, or None when it has none.

    A key without a value is an empty text. Keys inside another key are left out, and the last of two equal keys counts.
    """
    return split_frontmatter(text)[0]


def as_list(value: str | list[str] | None) -> list[str]:
    """`tags: garden`, `tags: garden, notes` and a real list all mean a list."""
    if isinstance(value, list):
        return [item for item in value if item]
    return [part.strip() for part in (value or "").split(",") if part.strip()]


def _mapping(lines):
    data, number = {}, 0
    while number < len(lines):
        line = lines[number].rstrip()
        number += 1
        colon = _COLON.search(line)
        if not colon or line[0] in " \t#-":  # not a key of the first level
            continue
        key, value = _scalar(line[:colon.start()]), line[colon.end():].strip()
        value = "" if value.startswith("#") else value
        start = number
        # What belongs to a key is indented. A list may also start right below its key.
        while number < len(lines) and (not lines[number].strip() or lines[number][0] in " \t"
                                       or not value and (lines[number][0] == "#" or _ITEM.match(lines[number]))):
            number += 1
        data[key] = _value(value, lines[start:number])
    return data


def _value(value, below):
    if block := _BLOCK.fullmatch(value):
        return _block(below, block[1])
    below = [line for line in below if line.strip() and not line.lstrip().startswith("#")]
    if value.startswith("["):
        return _inline(" ".join([value, *map(str.strip, below)]))
    if value or not below or not (_ITEM.match(below[0]) or _COLON.search(below[0])):
        return _scalar(" ".join([value, *map(str.strip, below)]))
    depth = len(below[0]) - len(below[0].lstrip())
    return [_scalar(line.strip()[1:]) for line in below
            if len(line) - len(line.lstrip()) == depth and _ITEM.match(line)] or ""  # more keys, and no list


def _block(lines, style):
    """The text below `|`, which keeps its lines, or `>`, which joins them."""
    while lines and not lines[-1].strip():
        lines = lines[:-1]
    depth = min((len(line) - len(line.lstrip()) for line in lines if line.strip()), default=0)
    lines = [line[depth:].rstrip() for line in lines]
    if style == "|":
        return "\n".join(lines)
    return re.sub(r"\n+", lambda gap: " " if len(gap[0]) == 1 else gap[0][1:], "\n".join(lines))


def _inline(value):
    """`[a, "b, c", 'd']`. A value that never closes its bracket is kept as text."""
    items, item, quote, position = [], "", "", 1
    while position < len(value):
        sign = value[position]
        if quote:
            if sign == "\\" and quote == '"':
                item, position = item + sign, position + 1
                sign = value[position:position + 1]
            elif sign == quote:
                quote = ""
        elif sign in "\"'" and not item.strip():
            quote = sign
        elif sign in ",]":
            items.append(item)
            item = ""
            if sign == "]":
                return [text for text in map(_scalar, items) if text]
            position += 1
            continue
        item, position = item + sign, position + 1
    return value


def _scalar(value):
    value = value.strip()
    if value[:1] == '"' and (found := re.match(r'"((?:\\.|[^"\\])*)"', value)):
        return re.sub(r"\\(?:u([0-9A-Fa-f]{4})|(.))", lambda m: chr(int(m[1], 16)) if m[1] else _ESCAPES.get(m[2], m[0]), found[1])
    if value[:1] == "'" and (found := re.match(r"'((?:''|[^'])*)'", value)):
        return found[1].replace("''", "'")
    return re.sub(r"(?<!\S)#.*", "", value).strip()
