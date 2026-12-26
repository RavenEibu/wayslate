"""Scan what is about to leave (a diff, file names, a commit message) for what you must not publish.

Two lists apply. Your personal and project deny terms, and a short built-in one that needs no setup: payment card
numbers, whole or masked, private key headers, well-known token prefixes and passwords or keys written next to their
name. A hit is reported by kind, line and fingerprint, never by its text, and a file name that holds one is not printed
either. Nothing here uses a model or the network.
"""
import hashlib
import hmac
import ipaddress
import os
import re
import subprocess
import sys

from . import controls, drafts

# Card numbers are short enough to guess back from a plain hash, above all when the last four digits are known.
# This key lives as long as the process, so equal values share a fingerprint in one report and in no other place.
_KEY = os.urandom(16)

_SEP = "[ \\-\u00a0\u202f\u2010-\u2013]"  # one space or hyphen, also the ones that editors and models put instead
_MASK = "[xX*#\u2022\u25cf\u00b7]"
_BEFORE, _AFTER = r"(?<![A-Za-z0-9])(?<![0-9]\.)", r"(?![A-Za-z0-9])(?!\.[0-9])"  # not inside a word, hash or decimal
# Each layout is tried at every position, so an expiry date, a security code or a year next to a card does not hide it.
_CARDS = [re.compile(f"{_BEFORE}(?=({layout}){_AFTER})") for layout in (
    "[0-9]{13,19}",
    f"[0-9]{{4}}(?:{_SEP}[0-9]{{4}}){{2}}{_SEP}[0-9]{{1,4}}",
    f"[0-9]{{4}}(?:{_SEP}[0-9]{{4}}){{3}}{_SEP}[0-9]{{1,3}}",
    f"[0-9]{{4}}{_SEP}[0-9]{{6}}{_SEP}[0-9]{{4,5}}")]
# The last digits must show, and so must an issuer digit or a whole masked number. A placeholder with no digits at all
# passes, and so do masked phone and reference numbers.
_MASKED = re.compile(
    _BEFORE + rf"(?:[3-6][0-9]{{3}}{_SEP}(?:{_MASK}{{4}}|[0-9]{{2}}{_MASK}{{2}})(?:{_SEP}{_MASK}{{4}})?{_SEP}[0-9]{{4}}"
    rf"|{_MASK}{{4}}(?:{_SEP}{_MASK}{{4}}){{2}}{_SEP}[0-9]{{4}}"
    rf"|(?:3[0-9]{{3}}|{_MASK}{{4}}){_SEP}{_MASK}{{6}}{_SEP}{_MASK}?[0-9]{{4,5}}"
    rf"|[3-6][0-9]{{3,7}}{_MASK}{{4,12}}[0-9]{{4}}|{_MASK}{{11,12}}[0-9]{{4}})" + _AFTER)
# Issuer ranges and the lengths they use. The Luhn digit alone would still accept one timestamp or ID in ten.
_ISSUERS = (
    (r"4", (13, 16, 19)),
    (r"5[1-5]|222[1-9]|22[3-9][0-9]|2[3-6][0-9]{2}|27[01][0-9]|2720", (16,)),
    (r"3[47]", (15,)),
    (r"30[0-5]|3[689]", (14, 16, 17, 18, 19)),
    (r"35(?:2[89]|[3-8][0-9])", (16, 17, 18, 19)),
    (r"6011|64[4-9]|65|62|50(?:18|20|38)|5893|6304|6759|676[1-3]", (16, 17, 18, 19)),
)
# Only prefixes that name their issuer, so ordinary code such as `token = read()` passes. A body of nothing but x is a
# placeholder.
_START, _BODY = r"(?<![A-Za-z0-9])", r"(?![xX]+(?![A-Za-z0-9]))"
_CHUNK = "[A-Za-z0-9!@#%^&+/=_~-]"
_SECRETS = (
    ("private-key", re.compile(r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----")),
    ("secret-token", re.compile(
        _START + rf"(?:gh[pousr]_{_BODY}[A-Za-z0-9]{{20,}}|github_pat_{_BODY}[A-Za-z0-9_]{{20,}}"
        rf"|gl(?:pat|rt|dt)-{_BODY}[A-Za-z0-9_-]{{20,}}"
        rf"|sk-(?:(?:ant|proj|svcacct|admin|or)-{_BODY}[A-Za-z0-9_-]{{20,}}|{_BODY}[A-Za-z0-9]{{20,}})"
        rf"|[sr]k_live_{_BODY}[A-Za-z0-9]{{16,}}|xox[abeprs]-{_BODY}[A-Za-z0-9-]{{10,}}|hf_{_BODY}[A-Za-z0-9]{{30,}}"
        rf"|AIza{_BODY}[A-Za-z0-9_-]{{35}}(?![A-Za-z0-9_-])"
        rf"|(?:AKIA|ASIA)(?!X{{16}}|[0-9A-Z]{{9}}EXAMPLE)[0-9A-Z]{{16}}(?![A-Za-z0-9]))")),
    # A literal value next to its name. It needs a letter and a digit, and must not go on like code or a file name, so
    # `password = read_password()`, `password = settings1.value` and `password: ask the owner` pass. A quoted value can hold
    # dots. Without quotes, a dot at the end closes a sentence. Another one goes on when a digit follows it, or when the parts
    # on both sides hold a digit. There, a part of 4 or 5 characters counts only next to a capital letter or a sign, because
    # `s3.key1` is how code names an attribute.
    ("secret-value", re.compile(
        r"""(?<![A-Za-z0-9])(?:password|passwd|pwd|passphrase|contrase(?:ñ|n)a|api[_-]?key|access[_-]?key"""
        r"""|client[_-]?secret|secret[_-]?key)[*_"'`]{0,3}[ \t]*[=:][*_ \t]*"""
        r"""(?:(?P<q>["'`])(?=[^\s"'`]*[A-Za-z])(?=[^\s"'`]*\d)([A-Za-z0-9.!@#%^&+/=_~-]{8,})(?P=q)"""
        rf"""|(?=[^\s"'`]*[A-Za-z])(?=[^\s"'`]*\d)(?=(?:{_CHUNK}|\.(?={_CHUNK})){{8,}})"""
        rf"""((?=[^\s.]*\d){_CHUNK}+(?:\.(?=[^\s.]*\d){_CHUNK}{{6,}})+"""
        rf"""|(?=[^\s"'`]*(?-i:[A-Z!@#%^&+/=~-]))(?=[^\s.]*\d){_CHUNK}+(?:\.(?=[^\s.]*\d){_CHUNK}{{4,}})+"""
        rf"""|{_CHUNK}+(?:\.[0-9]{_CHUNK}*)*)"""
        r"""(?!\w|\.\w|[(\[{]))""", re.I)),
)


# Opt-in shapes for a document that must not identify anyone. They find a shape, not a name, and flag harmless numbers.
_IDENTIFIERS = re.compile(
    r"(?P<email>(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+)"
    r"|(?<![\w.:])(?P<ip_address>[0-9]{1,3}(?:\.[0-9]{1,3}){3}(?![\w.])(?!:[A-Za-z])|[0-9A-Fa-f]{0,4}(?::[0-9A-Fa-f]{0,4}){2,7}(?![\w:]))"
    r"|(?<![\w.])(?P<numeric_date>[0-9]{4}[-/.][0-9]{1,2}[-/.][0-9]{1,2}(?:[Tt][0-9]{2}:[0-9]{2}(?::[0-9]{2}(?:\.[0-9]+)?)?(?:[Zz]|[+-][0-9]{2}:?[0-9]{2})?)?|[0-9]{1,2}[-/.][0-9]{1,2}[-/.](?:[0-9]{4}|[0-9]{2}))(?!\w)"
    r"|(?<![\w.])(?P<long_number>\+?[0-9](?:[ ().-]{0,2}[0-9]){6,})(?!\w)")


def _is_ip(value):
    try:
        return bool(ipaddress.ip_address(value))
    except ValueError:
        return False


def identifier_hits(text):
    """Return [(fingerprint, line number)] for each email, IP address, numeric date or long number."""
    return [(f"{m.lastgroup.replace('_', '-')}:{hmac.new(_KEY, m[0].encode('utf-8'), hashlib.sha256).hexdigest()[:8]}", number)
            for number, line in enumerate(text.splitlines(), 1) for m in _IDENTIFIERS.finditer(line)
            if m.lastgroup != "ip_address" or _is_ip(m[0])]


def _is_card(digits):
    if not any(len(digits) in lengths and re.match(prefix, digits) for prefix, lengths in _ISSUERS):
        return False
    values = [int(d) for d in reversed(digits)]
    if len(digits) == 13 and (sum(values[::2]) + 3 * sum(values[1::2])) % 10 == 0:
        return False  # a retail barcode: they also start with 4, and cards this short are no longer issued
    return (sum(values[::2]) + sum(sum(divmod(v * 2, 10)) for v in values[1::2])) % 10 == 0


def _cards(line):
    """Return the digits of each card number in a line, once per place."""
    found = {}
    for layout in _CARDS:
        for match in layout.finditer(line):
            digits = re.sub(r"[^0-9]", "", match[1])
            if _is_card(digits):
                found.setdefault(match.start(), digits)
    return [found[start] for start in sorted(found)]


def builtin_hits(text):
    """Return [(fingerprint, line number)] for each card or secret in the text, never the value itself.

    The fingerprint starts with what was found, for example `payment-card:` and eight digits.
    """
    found = []
    for number, line in enumerate(text.splitlines(), 1):
        values = [("payment-card", digits) for digits in _cards(line)]
        values += [("masked-card", m[0]) for m in _MASKED.finditer(line)]
        values += [(kind, m[m.lastindex or 0]) for kind, pattern in _SECRETS for m in pattern.finditer(line)]
        found += [(f"{kind}:{hmac.new(_KEY, value.encode('utf-8'), hashlib.sha256).hexdigest()[:8]}", number)
                  for kind, value in values]
    return found


def _hits(text, terms):
    # Without terms the draft review has nothing to look for, and its size limit would only refuse a long line.
    return (drafts.hits(text, terms) if terms else []) + builtin_hits(text)


# Git shows no lines of a file that it takes for binary or that .gitattributes marks `-diff`, and the change itself can say so.
_DIFF = ("-U0", "--no-color", "--no-ext-diff", "--text", "--no-textconv")
_NAMES = ("--name-only", "--diff-filter=d", "-z")  # the name of a deleted file does not go out


def _git(args, root):
    result = subprocess.run(["git", "-C", str(root), "--no-optional-locks", *args], capture_output=True)
    if result.returncode:  # an empty answer would pass for a clean one
        raise ValueError("Git could not read the changes. Check --repo and the revisions of --range")
    return result.stdout


def _readable(line):
    """The parts of a line that hold text. In a binary file, one line can be a megabyte of zeros."""
    if "\0" not in line and line.count("\ufffd") * 4 < len(line):
        return line
    if re.search("[^\0]\0[^\0]\0[^\0]\0", line):  # UTF-16, which Windows PowerShell writes
        line += "\n" + line.replace("\0", "")
    return "\n".join(part for part in re.split("[\0-\x08\x0a-\x1f\x7f\ufffd]+", line) if len(part) > 3)


def _added_lines(diff):
    """Yield (path, new line number, text) for each added line of a unified diff with no context.

    The hunk header says how many added lines follow. Counting them keeps an added line that starts with `++ ` from
    being read as a file name, and only a line feed ends a line, so nothing after a form feed or a lone return is lost.
    """
    path, number, left = None, 0, 0
    for line in diff.decode("utf-8", errors="replace").split("\n"):
        if left and line.startswith("+"):
            number, left = number + 1, left - 1
            yield path, number, _readable(line[1:])
        elif line.startswith("+++ "):
            path = None if line[4:].strip() == "/dev/null" else line[4:].strip().removeprefix("b/")
        elif line.startswith("@@"):
            try:
                first, _, count = line.split("+", 1)[1].split()[0].partition(",")
                number, left = int(first) - 1, int(count or 1)
            except (IndexError, ValueError):
                number, left = 0, sys.maxsize


def scan(terms, *, names=(), diff=b"", message=""):
    """Return [(kind, where, fingerprint)] where `where` never contains a term, a card number or a secret."""
    found = []
    for index, name in enumerate(names, 1):
        found += [("name", f"file {index}", fp) for fp, _ in _hits(name, terms)]
    for path, number, text in _added_lines(diff):
        for fp, _ in _hits(text, terms):
            clean = path if path and not _hits(path, terms) else "(file name withheld)"
            found.append(("diff", f"{clean}:{number}", fp))
    if message:
        found += [("message", f"line {n}", fp) for fp, n in _hits(message, terms)]
    return found


def run(args):
    from .common import home
    from pathlib import Path
    try:
        project = args.project or controls.project_files()
        merged = controls.effective(project)
        if args.if_enabled and not merged["scan_output"]:
            return 0
        drafts.require_layer(args.project, args.audience)
        if not (args.staged or args.range or args.message or args.text):
            raise ValueError("Nothing to scan: use --staged, --range, --message or --text")
        if args.identifiers and not (args.message or args.text):
            raise ValueError("--identifiers reads only --text or --message")
        terms = drafts.terms_for(project, args.audience)
        names, diff, message = [], b"", ""
        root = Path(args.repo or ".").resolve()
        if args.staged:
            names = _git(["diff", "--cached", *_NAMES], root).decode("utf-8", "replace").split("\0")
            diff = _git(["diff", "--cached", *_DIFF], root)
        elif args.range:
            names = _git(["diff", *_NAMES, args.range], root).decode("utf-8", "replace").split("\0")
            diff = _git(["diff", *_DIFF, args.range], root)
        if args.message:
            message = args.message.read_text(encoding="utf-8", errors="replace")
        if args.text:
            text = args.text.read_text(encoding="utf-8") if str(args.text) != "-" else sys.stdin.read()
            if "\0" in text:
                raise ValueError("Not plain text. Convert it to UTF-8 text first")
            message += text
        found = scan(terms, names=[n for n in names if n], diff=diff, message=message)
        if args.identifiers:
            found += [("message", f"line {n}", fp) for fp, n in identifier_hits(message)]
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    if not found:
        return 0
    print(f"{len(found)} forbidden term(s) found; none is shown:", file=sys.stderr)
    for kind, where, fingerprint in found[:25]:
        print(f"  {kind} {where} [{fingerprint}]", file=sys.stderr)
    return 1


def add_arguments(parser):
    from pathlib import Path
    parser.add_argument("--staged", action="store_true", help="scan the staged changes: file names and added lines")
    parser.add_argument("--range", metavar="REV..REV", help="scan the changes between two revisions")
    parser.add_argument("--message", type=Path, help="scan a commit message file")
    parser.add_argument("--text", type=Path, help="scan a text file")
    parser.add_argument("--repo", type=Path, help="repository to read (default: the current directory)")
    parser.add_argument("--audience", help="also refuse the terms listed for this audience")
    parser.add_argument("--project", type=Path, help="CONTEXT.toml with [controls] (default: the workspace's)")
    parser.add_argument("--identifiers", action="store_true",
                        help="with --text or --message, also report emails, IP addresses, numeric dates and long numbers")
    parser.add_argument("--if-enabled", action="store_true", help="do nothing unless scan_output is on in your controls")
