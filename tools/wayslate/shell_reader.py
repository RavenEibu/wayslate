"""Read a command line as its shell does: the words without their quotes, the operators between them, and the commands that run
inside a word, such as the one of `$(...)`.

It goes through the text once. It runs nothing, opens no file and decides nothing: the guard follows the result.
"""
from contextlib import suppress
import re

WINDOWS_SHELLS, PLAIN_SHELLS = {"pwsh", "powershell", "cmd"}, {"sh", "dash", "fish"}  # a plain one has no `[[`, `((` or `<(`
KEYWORDS = {"if", "then", "elif", "else", "while", "until", "do", "!", "{"}
OPERATOR = re.compile(r"&>>|&>|<<<|<<-|<<|<&|<>|<|>>|>&|>\||>|\|\||\|&|\||&&|&|;;&|;;|;&|;|[()\n]")
PLAIN = re.compile(r"[\w./:=,+%@~*?\[\]-]+")  # nothing in here is special inside a word
COMMENT, LINE_END = re.compile(r"#[^\n]*"), re.compile(r"\r?\n")
BACKQUOTED = re.compile(r"`((?:\\.|[^`\\])*)`", re.S)
ESCAPED_TEXT = re.compile(r"\$'((?:\\.|[^'\\])*)'", re.S)
HERE_STRING = re.compile(r"@([\"'])[ \t]*\r?\n(.*?)\r?\n\1@", re.S)  # PowerShell
TEST_END = re.compile(r"\s\]\](?![^\s;|&()<>])")


class Operator(str):
    """A sign between words, such as `&&`, `>` or the end of a line."""


class Word(str):
    """A word without its quotes. What the shell puts into it stays as it is written, such as `$x` and `$(date)`."""

    def __new__(cls, text, rest=None, runs=(), exact=True, document=False):
        word = super().__new__(cls, text)
        word.runs = tuple(runs)  # the commands inside it, each as a list of words and operators
        word.rest = text if rest is None else rest  # the word without them: what a shell that gets it still has to run
        word.exact = exact  # whether the shell puts nothing into it
        word.document = document  # whether it is the text of a `<<EOF`
        return word


class _Draft:
    """A word that is being read."""

    def __init__(self):
        self.text, self.rest, self.runs, self.exact = "", "", [], True

    def add(self, text, runs=None):
        """Add a part. With `runs`, the shell puts something else in its place, and may run these commands to get it."""
        self.text += text
        self.rest += "" if runs else text
        self.runs += runs or ()
        self.exact = self.exact and runs is None

    def word(self, document=False):
        return Word(self.text, self.rest, self.runs, self.exact, document)


class _Reader:
    def __init__(self, text, shell, loose=False):
        self.text, self.shell, self.loose, self.at = text, shell, loose, 0
        self.windows, self.full = shell in WINDOWS_SHELLS, shell not in WINDOWS_SHELLS | PLAIN_SHELLS
        self.escape = None if loose else "^" if shell == "cmd" else "`" if self.windows else "\\"
        self.quotes = '"' if shell == "cmd" else "\"'"
        self.no_sums = set()  # where a `((` turned out to open two groups

    def missing(self, what):
        if not self.loose:
            raise ValueError(f"{what} stays open")

    def read(self, inner=False):
        """Return the words and operators up to the end or, with `inner`, up to the `)` that closes a `$(`."""
        found, documents = [], []
        opened = []  # each open group, "(", and for each open `case` what comes next: its "word", a "pattern" or a "command"
        start, test, target = True, False, False  # a command can start here. Inside `[[ ]]`. The next word is a file or a text
        while self.at < len(self.text):
            begin, char, state = self.at, self.text[self.at], opened[-1] if opened else ""
            sign = OPERATOR.match(self.text, begin)
            if char in " \t\r":
                self.at += 1
            elif char == self.escape and (end := LINE_END.match(self.text, begin + 1)):
                self.at = end.end()  # the line goes on
            elif char == "#" and self.shell != "cmd" and not (  # behind a `(`, zsh can mean something else by `(#x)`
                    self.text[begin - 1:begin] == "(" and self.text[begin + 1:begin + 2].strip()):
                self.at = COMMENT.match(self.text, begin).end()
            elif not sign or self.full and self.text.startswith(("<(", ">("), begin):
                word = self.word()
                if word is None:
                    continue
                bare = self.text[begin:self.at] == word
                if target:
                    if found[-1] in ("<<", "<<-") and not self.windows:
                        documents.append((len(found), found[-1] == "<<-", not bare))
                elif test:
                    test = not (bare and word == "]]")
                elif bare and start and word == "[[" and self.full and TEST_END.search(self.text, self.at):
                    test = True
                elif bare and start and word == "case" and not self.windows:
                    opened.append("word")
                elif bare and state == "word" and word == "in":
                    opened[-1] = "pattern"
                elif bare and start and word == "esac" and state in ("pattern", "command"):
                    opened.pop()
                elif state == "pattern" and not word.runs:
                    continue
                if char in "{}" and self.windows and self.shell != "cmd":
                    found.append(Operator(";"))  # a block needs no `;` around it there
                    start = True
                # A command can still start behind a word such as `if`. Behind a `>f`, bash no longer knows `[[`.
                start = start and not target and bare and (word in KEYWORDS or word == "time")
                target = False
                found.append(word)
            elif test:
                self.at = sign.end()
                found.append(Word(sign[0]))  # it compares or combines, and runs nothing
            elif self.full and self.text.startswith("((", begin) and (start or found[-1:] == ["for"]) and (
                    word := self.sum(begin)):
                found.append(word)
                start = False
            else:
                self.at, sign = sign.end(), sign[0]
                if state == "pattern" and sign in ("(", "|"):
                    continue
                if state == "pattern" and sign == ")":
                    opened[-1], sign = "command", ";"
                elif sign == "(":
                    opened.append("(")
                elif sign == ")":
                    if inner and "(" not in opened:
                        return found
                    while opened and opened.pop() != "(":
                        pass
                elif sign in (";;", ";&", ";;&") and state == "command":
                    opened[-1] = "pattern"
                elif sign in ("&>", "&>>") and self.shell == "dash":  # there, it sends the command to the background
                    found.append(Operator("&"))
                    sign = sign[1:]
                found.append(Operator(sign))
                target = "<" in sign or ">" in sign
                start = start or not target
                if sign == "\n" and documents:
                    self.documents(found, documents, inner)
                    documents = []
        if inner:
            self.missing("a parenthesis")
        return found

    def word(self):
        """Read one word, or None for the number of a stream, such as the 2 of `2>log`. In `rm 2 >log`, the 2 is a file."""
        begin, draft = self.at, _Draft()
        while self.at < len(self.text):
            char = self.text[self.at]
            if self.full and self.text.startswith(("<(", ">("), self.at):
                self.command(draft)
            elif char in " \t\r" or OPERATOR.match(self.text, self.at):
                break
            elif char in "{}" and self.windows and self.shell != "cmd":
                if self.at == begin:
                    self.at += 1
                    draft.add(char)
                break
            elif self.windows and (match := HERE_STRING.match(self.text, self.at)):
                self.at = match.end()
                text = Word(match[2]) if match[1] == "'" else _Reader(match[2], self.shell, self.loose).document()
                draft.add(text, None if text.exact else list(text.runs))
            else:
                self.part(draft)
        if self.text[begin:self.at].isdigit() and self.text[self.at:self.at + 1] in ("<", ">"):
            return None
        return draft.word()

    def part(self, draft, inside=""):
        """Read one character of a word with all that belongs to it. `inside` is the quote around it."""
        text, begin = self.text, self.at
        char = text[begin]
        if plain := PLAIN.match(text, begin):
            self.at = plain.end()
            draft.add(plain[0])
        elif char == self.escape and not (inside and self.shell == "cmd"):
            taken = text[begin + 1:begin + 2]
            self.at += 2
            if taken == "\r" and text.startswith("\n", self.at):
                self.at += 1
            elif taken != "\n":
                draft.add(char + taken if inside and not self.windows and taken not in '$`"\\' else taken)
        elif char == "'" and char in self.quotes and not inside:
            end = text.find(char, begin + 1)
            if end < 0:
                self.missing("a quote")
            draft.add(text[begin + 1:end])
            self.at = end + 1
        elif char == '"':
            self.at += 1
            self.until(char, draft, char)
        elif char == "$" and self.shell != "cmd":
            self.dollar(draft, inside)
        elif char == "`" and not self.windows:
            if not (match := BACKQUOTED.match(text, begin)):
                self.missing("a backquote")
            self.at = match.end()
            command = re.sub(r'\\([`\\$"])' if inside else r"\\([`\\$])", r"\1", match[1])
            draft.add(match[0], [_Reader(command, self.shell, self.loose).read()])
        else:
            self.at += 1
            draft.add(char)

    def until(self, stop, draft, inside=""):
        while not self.text.startswith(stop, self.at):
            if self.at >= len(self.text):
                return self.missing(stop)
            self.part(draft, inside)
        self.at += len(stop)

    def dollar(self, draft, inside):
        """Read what a `$` starts: a calculation, a command, a variable or a text with escapes."""
        text, begin = self.text, self.at
        if not self.windows and text.startswith("$((", begin) and (word := self.sum(begin + 1)):
            draft.add("$" + word, list(word.runs))
        elif text.startswith("$(", begin):
            self.command(draft)
        elif text.startswith("${", begin):
            self.at, held = begin + 2, _Draft()
            self.until("}", held, inside)
            draft.add(text[begin:self.at], held.runs)
        elif self.full and not inside and (match := ESCAPED_TEXT.match(text, begin)):
            self.at = match.end()
            draft.add(re.sub(r"\\(.)", lambda sign: {"n": "\n", "t": "\t"}.get(sign[1], sign[1]), match[1], flags=re.S))
        else:
            self.at += 1
            if not (self.full and not inside and text.startswith('$"', begin)):  # bash can translate such a text
                draft.add("$", [] if re.match(r"[\w@*#?!$-]", text[begin + 1:begin + 2]) else None)

    def command(self, draft):
        """Read a `$(...)`, `<(...)` or `>(...)`."""
        begin = self.at
        self.at += 2
        run = self.read(inner=True)
        draft.add(self.text[begin:self.at], [run])

    def sum(self, begin):
        """Read the calculation `((...))` that starts here as one word. Return None for a group in a group, such as
        `((a; b) > file)`: its last two parentheses do not close the first two."""
        before, depth, held = self.at, 0, _Draft()
        self.at = begin + 2
        with suppress(ValueError):  # a quote that stays open here can be one in a comment
            while begin not in self.no_sums and self.at < len(self.text):
                char = self.text[self.at]
                if char == ")" and not depth:
                    if not self.text.startswith("))", self.at):
                        break
                    self.at += 2
                    return Word(self.text[begin:self.at], "", held.runs, False)
                if char in "()":
                    depth += 1 if char == "(" else -1
                    self.at += 1
                else:
                    self.part(held)
        self.no_sums.add(begin)
        self.at = before
        return None

    def documents(self, found, wanted, inner):
        """Read the text of each `<<EOF` of the line that just ended. It takes the place of its name."""
        for index, indented, literal in wanted:
            name, lines = found[index], []
            while self.at < len(self.text):
                end = self.text.find("\n", self.at)
                line = self.text[self.at:end if end >= 0 else None]
                shown = line.lstrip("\t") if indented else line
                if inner and shown.startswith(name + ")"):
                    self.at += len(line) - len(shown) + len(name)
                    break
                self.at += len(line) + 1
                if shown.removesuffix("\r") == name:
                    break
                lines.append(shown)
            text = "\n".join(lines)
            found[index] = Word(text, document=True) if literal else _Reader(text, self.shell, self.loose).document()

    def document(self):
        """Read a text in which a quote is a letter, and in which commands run all the same."""
        draft = _Draft()
        while self.at < len(self.text):
            if self.text[self.at] == '"':
                self.at += 1
                draft.add('"')
            else:
                self.part(draft, '"')
        return draft.word(document=True)


def read(text, shell="bash"):
    """Return the words and operators of a command line. It raises ValueError when a quote or a parenthesis stays open."""
    return _Reader(text, shell).read()


def read_loosely(text, shell="bash"):
    """The same for a text that no shell would take. Its quotes count as spaces, so that no word goes unseen."""
    text = re.sub("[\"']", " ", text).replace("`", " " if shell in WINDOWS_SHELLS else "\n")
    return _Reader(text, shell, loose=True).read()


def typed(items):
    """The same for words that a client split by itself. A sign counts as an operator, in case a shell still joins them. For
    `find`, an argument can be one."""
    if any(re.search(r"(?:^|[/\\])find(?:\.exe)?$", item, re.I) for item in items):
        return [Word(item) for item in items]
    return [part for item in items for part in (
        [item] if isinstance(item, Word) else map(Operator, OPERATOR.findall(item)) if item and not item.strip("();<>|&\n")
        else [Word(item)])]
