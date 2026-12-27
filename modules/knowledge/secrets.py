"""Shared screening policy for lessons, knowledge chunks and staged proposals.

The shapes of tokens, addresses with a password and payment cards come from tools/secret_patterns.py, the list that the
outgoing scan reads too. This module adds what is only maybe a secret, because here a wrong guess costs one passage.
"""
import re

try:
    from tools import secret_patterns as shapes
except ImportError:  # an installed copy, or a script that runs from tools/
    import secret_patterns as shapes

# "_" separates words in names such as DB_PASSWORD, so it may come before a key or a token prefix.
_START = shapes.START
# max_token=4096 is a model setting. SLACK_TOKEN=4096 and max_token="abcd" are still secrets.
_NOT_A_COUNTER = "".join(rf"(?<!{word}[_-])" for word in (
    "max", "min", "num", "total", "input", "output", "prompt", "completion", "context", "per"))
_NUMBER = r"""["']?[ \t]*[:=][ \t]*["']?\d[\d_,.]*(?![\w:+/=-])"""

SECRET = re.compile(
    _START + rf"(?:{shapes.NAMES}|access[_-]?token|{_NOT_A_COUNTER}token|token(?!{_NUMBER})|secret)"
    r"""["']?[ \t]*[:=][ \t]*(?:"[^"\r\n]{4,}"|'[^'\r\n]{4,}'|`[^`\r\n]{4,}`|[^\s"'`]{4,})"""
    # Between Markdown marks, as in `**Password**: value`, a name is often a heading. There the value needs a digit.
    r"|" + _START + rf"""(?:{shapes.NAMES})[*_"'`]{{0,3}}[ \t]*[:=][*_ \t]*["'`]?(?=[^\s"'`]{{0,400}}\d)[^\s"'`]{{8,}}"""
    r"|BEGIN (?:[A-Z0-9-]+ )*PRIVATE KEY"
    # What the outgoing scan refuses, word for word, so that a long value cannot pass here and stop a commit there.
    rf"|(?-i:{shapes.TOKENS})|(?-i:{shapes.LITERAL_VALUE})|{shapes.ANY_CREDENTIAL_URI}"
    # Shorter tokens, test keys and placeholders, in any case. The limits keep a line of many beginnings from taking minutes.
    r"|" + _START + r"(?:"
    r"(?:glpat|glrt|gldt|ghp|gho|ghs|ghu|github_pat|xox[abp])[-_][A-Za-z0-9_.-]{12,}"
    r"|(?:sk|pk|rk)_(?:live|test)_[A-Za-z0-9]{16,}"
    r"|sk-[A-Za-z0-9_-]{16,}"
    r"|AKIA[0-9A-Z]{16}"
    r"|AIza[0-9A-Za-z_-]{35}\b"
    r"|ya29\.[0-9A-Za-z._-]{10,}"
    r"|hf_[0-9A-Za-z]{20,}"
    r"|Bearer[ \t]+[A-Za-z0-9._~+/=-]{16,}"
    r"|(?:postgres(?:ql)?|mysql|mariadb|mongodb(?:\+srv)?|redis|rediss|amqp|amqps)://[^:\s/]+:[^@\s]{4,1000}@"
    r"|eyJ[A-Za-z0-9_-]{1,4000}\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]*)",
    re.IGNORECASE,
)

_KEY_BEGIN = re.compile(r"BEGIN (?:[A-Z0-9-]+ )*PRIVATE KEY", re.IGNORECASE)
_KEY_END = re.compile(r"END (?:[A-Z0-9-]+ )*PRIVATE KEY", re.IGNORECASE)
# What may follow a BEGIN line whose END is missing: blank lines, key headers and encoded data.
_KEY_BODY = re.compile(r"[\s>|*]*(?:(?:Proc-Type|DEK-Info|Version|Comment|Hash|Charset): .*|[A-Za-z0-9+/=]*)[\s\\]*")


def has_secret(text: str) -> bool:
    return bool(SECRET.search(text)) or shapes.has_card(text)


def screening() -> str:
    """Names every rule above, so that an index can tell when it was built with others."""
    return shapes.digest(*((rule.pattern, int(rule.flags)) for rule in (SECRET, _KEY_BEGIN, _KEY_END, _KEY_BODY)))


def private_key_ranges(lines) -> list[tuple[int, int]]:
    """Inclusive one-based line ranges of private key blocks, wherever blank lines split them."""
    lines = list(lines)
    ranges = []
    number = 0
    while number < len(lines):
        begin = _KEY_BEGIN.search(lines[number])
        if not begin:
            number += 1
            continue
        end = number
        if not _KEY_END.search(lines[number], begin.end()):
            for following in range(number + 1, len(lines)):
                if _KEY_END.search(lines[following]):
                    end = following
                    break
                if _KEY_BEGIN.search(lines[following]):
                    break
            if end == number:  # truncated block
                while end + 1 < len(lines) and _KEY_BODY.fullmatch(lines[end + 1]):
                    end += 1
        ranges.append((number + 1, end + 1))
        number = end + 1
    return ranges


def overlaps(ranges, start: int, end: int) -> bool:
    return any(first <= end and start <= last for first, last in ranges)
