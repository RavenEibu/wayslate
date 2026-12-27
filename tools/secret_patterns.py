"""What a secret or a payment card looks like: one list for every check that looks for them.

The search index (modules/knowledge/secrets.py), the outgoing scan (wayslate/outputscan.py), the journal and the workspace
check (context_lint.py) all read it, so a shape that one of them knows is known to all. It imports nothing from Wayslate,
because each of them has to load it from its own place. tests/test_026_foundation.py compares the first two.

They differ on purpose where text is only maybe a secret. The index leaves out anything that could be one, because a missing
passage costs little. The outgoing scan stops a commit and reads code, so it lets placeholders, test keys and
`password = read_password()` pass. Whatever the outgoing scan refuses, the index leaves out too.
"""
from functools import cache
import hashlib
import json
import re

START = r"(?<![A-Za-z0-9])"
_REAL = r"(?![xX]+(?![A-Za-z0-9]))"  # a body of nothing but x is a placeholder

# ---- Tokens: only shapes that name their issuer or their use, so ordinary code such as `token = read()` passes ----

_BEARER = "[A-Za-z0-9._~+/=-]"
_JWT = "[A-Za-z0-9_-]"
TOKENS = START + "(?:" + "|".join((
    rf"gh[opsur]_{_REAL}[A-Za-z0-9]{{16,}}",
    rf"github_pat_{_REAL}[A-Za-z0-9_]{{16,}}",
    rf"gl(?:pat|rt|dt)-{_REAL}[A-Za-z0-9_.-]{{16,}}",
    rf"sk-(?:(?:ant|proj|svcacct|admin|or)-{_REAL}[A-Za-z0-9_-]{{16,}}|{_REAL}[A-Za-z0-9]{{16,}})",
    rf"[rs]k_live_{_REAL}[A-Za-z0-9]{{16,}}",
    rf"xox[abeoprs]-{_REAL}[A-Za-z0-9-]{{10,}}",
    rf"hf_{_REAL}[A-Za-z0-9]{{30,}}",
    rf"AIza{_REAL}[A-Za-z0-9_-]{{35}}(?![A-Za-z0-9_-])",
    rf"ya29\.{_REAL}[A-Za-z0-9._-]{{10,}}",
    r"(?:AKIA|ASIA)(?!X{16}|[0-9A-Z]{9}EXAMPLE)[0-9A-Z]{16}(?![A-Za-z0-9])",
    # Three parts, of which the first is a JSON object. The limit keeps a line of many beginnings from taking minutes.
    rf"eyJ{_JWT}{{8,4000}}\.{_JWT}{{8,}}\.{_JWT}*",
    # A letter and a digit, because "bearer responsibilities" is a sentence.
    rf"(?i:bearer)[ \t]+{_REAL}(?={_BEARER}*[0-9])(?={_BEARER}*[A-Za-z]){_BEARER}{{16,}}",
)) + ")"
PRIVATE_KEY = r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----"

# ---- Addresses that carry a password ----

_DATABASES = r"(?:postgres(?:ql)?|mysql|mariadb|mongodb|rediss?|amqps?|oracle|mssql)(?:\+[a-z0-9]+)?"
# A user name and a password end where the host part of an address ends, and at the signs that close an address in JSON, HTML,
# Markdown or a table. So the port in `http://localhost:8080?mail=sam@example.invalid` is no password.
_END = r"""\s/@?#"'`<>)\],;"""
USER, PASSWORD = f"[^:{_END}]", f"[^{_END}]"
ANY_CREDENTIAL_URI = rf"(?i:(?:https?://{USER}+|{_DATABASES}://{USER}*):{PASSWORD}+@)"
# The same address without the ones that only show where a password goes: `a:b`, a variable, a word such as `password`, or
# the user name again, as in the `postgres:postgres` of a test database.
CREDENTIAL_URI = (
    rf"(?i:(?:https?://(?={USER})|{_DATABASES}://)(?P<user>{USER}*):"
    r"(?![$<{%*\[]|(?:pass(?:word|wd)?|pwd|secret|token|changeme|example|redacted|x+|your[\w-]*|(?P=user))@)"
    rf"(?P<password>{PASSWORD}{{4,}})@)")

# ---- A value next to its name ----

NAMES = r"password|passwd|pwd|passphrase|contrase(?:ñ|n)a|api[_-]?key|access[_-]?key|client[_-]?secret|secret[_-]?key"
_CHUNK = "[A-Za-z0-9!@#%^&+/=_~-]"
# It needs a letter and a digit, and must not go on like code or a file name, so `password = read_password()`,
# `password = settings1.value` and `password: ask the owner` pass. A quoted value can hold dots. Without quotes, a dot at the
# end closes a sentence. Another one goes on when a digit follows it, or when the parts on both sides hold a digit. There, a
# part of 4 or 5 characters counts only next to a capital letter or a sign, because `s3.key1` is how code names an attribute.
# The letter and the digit have to come soon, because a line of many names would take minutes without that limit.
_SOON = r"""[^\s"'`]{0,1000}"""
LITERAL_VALUE = (
    rf"""(?i:{START}(?:{NAMES})[*_"'`]{{0,3}}[ \t]*[=:][*_ \t]*"""
    rf"""(?:(?P<q>["'`])(?={_SOON}[A-Za-z])(?={_SOON}\d)([A-Za-z0-9.!@#%^&+/=_~-]{{8,}})(?P=q)"""
    rf"""|(?={_SOON}[A-Za-z])(?={_SOON}\d)(?=(?:{_CHUNK}|\.(?={_CHUNK})){{8,}})"""
    rf"""((?=[^\s.]*\d){_CHUNK}+(?:\.(?=[^\s.]*\d){_CHUNK}{{6,}})+"""
    rf"""|(?={_SOON}(?-i:[A-Z!@#%^&+/=~-]))(?=[^\s.]*\d){_CHUNK}+(?:\.(?=[^\s.]*\d){_CHUNK}{{4,}})+"""
    rf"""|{_CHUNK}+(?:\.[0-9]{_CHUNK}*)*)"""
    r"""(?!\w|\.\w|[(\[{])))""")
# For a private note, where a text that is left out costs nothing: whatever the value looks like, also in a sentence.
SPOKEN_VALUE = (
    r"(?i:(?:passw(?:or)?d|pwd|passphrase|contrase(?:ñ|n)a|secret|credentials?|(?:api|access|private)[_ -]?key)"
    r"""[\w-]{0,20}[*"'`]{0,3}[ \t]{0,9}(?:[=:][* \t]{0,9}(?:(?P<q1>["'`])(?!(?P=q1))[^\s\n](?:(?!(?P=q1))[^\n]){3}"""
    r"""|[^\s"'`][^"'`\n]{3})"""  # a passphrase has spaces, and may hold an apostrophe inside double quotes
    r"""|(?:is|es)\b[ \t]{0,9}:?[* \t]{0,9}(?:(?P<q2>["'`])(?!(?P=q2))[^\s\n](?:(?!(?P=q2))[^\n]){3}"""
    r"""|[^\s"'`]{4})))""")


@cache  # at the first use, because the guard loads this file for every tool call and needs none of these
def refused():
    """What the outgoing scan refuses, as {kind: pattern}. The last group of a pattern, if it has any, is the value itself."""
    return {"private-key": re.compile(PRIVATE_KEY), "secret-token": re.compile(TOKENS),
            "credential-uri": re.compile(CREDENTIAL_URI), "secret-value": re.compile(LITERAL_VALUE)}


# ---- Payment cards ----

_SEP = "[ \\-\u00a0\u202f\u2010-\u2013]"  # one space or hyphen, also the ones that editors and models put instead
_MASK = "[xX*#\u2022\u25cf\u00b7]"
_BEFORE, _AFTER = r"(?<![A-Za-z0-9])(?<![0-9]\.)", r"(?![A-Za-z0-9])(?!\.[0-9])"  # not inside a word, hash or decimal
# Each layout is tried at every position, so an expiry date, a security code or a year next to a card does not hide it.
_CARDS = tuple(f"{_BEFORE}(?=({layout}){_AFTER})" for layout in (
    "[0-9]{13,19}",
    f"[0-9]{{4}}(?:{_SEP}[0-9]{{4}}){{2}}{_SEP}[0-9]{{1,4}}",
    f"[0-9]{{4}}(?:{_SEP}[0-9]{{4}}){{3}}{_SEP}[0-9]{{1,3}}",
    f"[0-9]{{4}}{_SEP}[0-9]{{6}}{_SEP}[0-9]{{4,5}}"))
# The last digits must show, and so must an issuer digit or a whole masked number. A placeholder with no digits at all
# passes, and so do masked phone and reference numbers.
_MASKED = (
    _BEFORE + rf"(?:[3-6][0-9]{{3}}{_SEP}(?:{_MASK}{{4}}|[0-9]{{2}}{_MASK}{{2}})(?:{_SEP}{_MASK}{{4}})?{_SEP}[0-9]{{4}}"
    rf"|{_MASK}{{4}}(?:{_SEP}{_MASK}{{4}}){{2}}{_SEP}[0-9]{{4}}"
    rf"|(?:3[0-9]{{3}}|{_MASK}{{4}}){_SEP}{_MASK}{{6}}{_SEP}{_MASK}?[0-9]{{4,5}}"
    rf"|[3-6][0-9]{{3,7}}{_MASK}{{4,12}}[0-9]{{4}}|{_MASK}{{11,12}}[0-9]{{4}})" + _AFTER)
_FOUR_DIGITS = re.compile("[0-9]{4}")  # every layout above has them, and most passages do not
# Issuer ranges and the lengths they use. The Luhn digit alone would still accept one timestamp or ID in ten.
_ISSUERS = (
    (r"4", (13, 16, 19)),
    (r"5[1-5]|222[1-9]|22[3-9][0-9]|2[3-6][0-9]{2}|27[01][0-9]|2720", (16,)),
    (r"3[47]", (15,)),
    (r"30[0-5]|3[689]", (14, 16, 17, 18, 19)),
    (r"35(?:2[89]|[3-8][0-9])", (16, 17, 18, 19)),
    (r"6011|64[4-9]|65|62|50(?:18|20|38)|5893|6304|6759|676[1-3]", (16, 17, 18, 19)),
)


_compiled = cache(re.compile)
_CARD_CHECK = 1  # raise it when the function below accepts other numbers, because digest() cannot see its code


def _is_card(digits):
    if not any(len(digits) in lengths and re.match(prefix, digits) for prefix, lengths in _ISSUERS):
        return False
    values = [int(d) for d in reversed(digits)]
    if len(digits) == 13 and (sum(values[::2]) + 3 * sum(values[1::2])) % 10 == 0:
        return False  # a retail barcode: they also start with 4, and cards this short are no longer issued
    return (sum(values[::2]) + sum(sum(divmod(v * 2, 10)) for v in values[1::2])) % 10 == 0


def cards(text):
    """The digits of each card number in a text, once for each place."""
    found = {}
    for layout in _CARDS:
        for match in _compiled(layout).finditer(text):
            digits = re.sub(r"[^0-9]", "", match[1])
            if _is_card(digits):
                found.setdefault(match.start(), digits)
    return [found[start] for start in sorted(found)]


def masked_cards(text):
    """Each card number of which only the last digits show."""
    return [match[0] for match in _compiled(_MASKED).finditer(text)]


def has_card(text):
    return bool(_FOUR_DIGITS.search(text) and (cards(text) or masked_cards(text)))


def digest(*rules):
    """A short name for these rules together with the card rules above. It changes when any of them does."""
    everything = [*rules, _CARDS, _MASKED, _ISSUERS, _CARD_CHECK]
    return hashlib.sha256(json.dumps(everything).encode("utf-8")).hexdigest()[:16]
