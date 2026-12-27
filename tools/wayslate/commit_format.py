"""Commit subject and branch name formats as project data, checked without any regular expression from the project.

A template is literal text plus {field} slots and optional [groups]. Each field has a fixed kind, so a
project cannot write a pattern that runs away: one_of, word, ticket or text (at most one per template). Each field
appears once, and at most three word or text fields follow each other without a character between them that no word has.
"""
from pathlib import Path
import re

from .common import companion_for, git_root, read_toml, require_working_companion

KINDS = {"word": r"[a-z0-9][a-z0-9._-]*", "ticket": r"[A-Z][A-Z0-9]+-[0-9]+"}
CASES = ("any", "lower", "capital")
SLUG = r"[a-z0-9][a-z0-9-]*"
TOKEN = re.compile(r"\{([a-z][a-z_]*)\}|(\[)|(\])|([^{}\[\]]+)")
MAX_TEMPLATE, MAX_SUBJECT_SCAN = 200, 400
# Fields that can share their text multiply the ways to read a subject. Three take 0.2 seconds at the full length, four take 13.
MAX_RUN, SEPARATOR = 3, re.compile(r"[^a-z0-9._-]")


def _longest_run(tokens, fields):
    """The most word and text fields in a row that nothing keeps apart. An optional group may be there or not."""
    longest = run = before = 0
    ticket = False  # a ticket ends in digits, so whatever is no digit ends it
    for kind, value in tokens:
        if kind == "open":
            before = run
        elif kind == "close":
            run, ticket = max(run, before), False
        elif kind == "literal":
            run = 0 if SEPARATOR.search(value) or ticket and not value[0].isdigit() else run
            ticket = False
        elif fields[value]["kind"] != "one_of":
            ticket = fields[value]["kind"] == "ticket"  # it starts in upper case, and no word does
            run = 1 if ticket else run + 1
            longest = max(longest, run)
    return longest


class Policy:
    def __init__(self, commit, branch, fields, max_subject):
        self.fields, self.max_subject = fields, max_subject
        self.commit = self._compile(commit, "commit") if commit else None
        self.branch = self._compile(branch, "branch") if branch else None

    def _compile(self, template, mode):
        if not isinstance(template, str) or not 0 < len(template) <= MAX_TEMPLATE:
            raise ValueError("Invalid commit format")
        tokens, depth, texts, used = [], 0, 0, set()
        for match in TOKEN.finditer(template):
            if match.end() - match.start() == 0:
                continue
            name, open_, close, literal = match.groups()
            if open_:
                depth += 1
                tokens.append(("open", None))
            elif close:
                depth -= 1
                tokens.append(("close", None))
            elif name:
                spec = self.fields.get(name)
                if spec is None:
                    raise ValueError("Invalid commit format")
                if name in used:
                    raise ValueError(f"Invalid commit format: {{{name}}} appears twice in one template")
                used.add(name)
                texts += spec["kind"] == "text"
                tokens.append(("field", name))
            else:
                tokens.append(("literal", literal))
            if depth not in (0, 1):
                raise ValueError("Invalid commit format")
        if depth or texts > 1 or "".join(m.group(0) for m in TOKEN.finditer(template)) != template:
            raise ValueError("Invalid commit format")
        if _longest_run(tokens, self.fields) > MAX_RUN:
            raise ValueError(f"Invalid commit format: put a character such as / or : between the fields, because more than "
                             f"{MAX_RUN} of them follow each other")
        parts = []
        for kind, value in tokens:
            if kind == "open":
                parts.append("(?:")
            elif kind == "close":
                parts.append(")?")
            elif kind == "literal":
                parts.append(re.escape(value))
            else:
                spec = self.fields[value]
                if spec["kind"] == "one_of":
                    body = "|".join(re.escape(v) for v in spec["one_of"])
                elif spec["kind"] == "text":
                    body = SLUG if mode == "branch" else r"\S(?:.*\S)?"
                else:
                    body = KINDS[spec["kind"]]
                parts.append(f"(?P<{value}>{body})")
        return template, tokens, re.compile("".join(parts))

    def render(self, compiled, values):
        """Fill a template. An optional group with a missing value is left out."""
        tokens, out, group, keep = compiled[1], [], None, True
        for kind, value in tokens:
            if kind == "open":
                group, keep = [], True
            elif kind == "close":
                out.extend(group if keep else [])
                group = None
            else:
                piece = value if kind == "literal" else values.get(value)
                if piece is None:
                    if group is None:
                        return None
                    keep = False
                    continue
                (group if group is not None else out).append(piece)
        return "".join(out)


def _fields(raw):
    if not isinstance(raw, dict):
        raise ValueError("Invalid commit format")
    fields = {}
    for name, spec in raw.items():
        if not re.fullmatch(r"[a-z][a-z_]*", name) or not isinstance(spec, dict):
            raise ValueError("Invalid commit format")
        kind = "one_of" if "one_of" in spec else spec.get("kind", "word")
        if kind not in {"one_of", "text", *KINDS}:
            raise ValueError("Invalid commit format")
        choices = spec.get("one_of", [])
        if kind == "one_of" and (not isinstance(choices, list) or not choices
                                 or any(not isinstance(c, str) or not c for c in choices)):
            raise ValueError("Invalid commit format")
        case = spec.get("case", "any")
        if case not in CASES or any(type(spec.get(k, 0)) is not int for k in ("min", "max")):
            raise ValueError("Invalid commit format")
        fields[name] = {"kind": kind, "one_of": choices, "case": case, "min": spec.get("min", 0),
                        "max": spec.get("max", 0), "no_period": bool(spec.get("no_period", False))}
    return fields


def load(path):
    """Return the project's Policy, or None when the file has no [commit_format] table."""
    table = read_toml(Path(path)).get("commit_format")
    if table is None:
        return None
    if not isinstance(table, dict) or type(table.get("max_subject", 0)) is not int:
        raise ValueError("Invalid commit format")
    return Policy(table.get("commit"), table.get("branch"), _fields(table.get("fields", {})), table.get("max_subject", 0))


def discover(directory=None):
    """The format of a repository, from its own CONTEXT.toml or from the one of its companion."""
    top = git_root(directory or Path.cwd())
    if top is None:
        return None
    require_working_companion(top)
    folders = [top, *(companion_for(top) or ())[1:]]
    files = [folder / "CONTEXT.toml" for folder in folders if (folder / "CONTEXT.toml").is_file()]
    return next((policy for path in files if (policy := load(path)) is not None), None)


def _field_problems(policy, values):
    problems = []
    for name, value in values.items():
        spec = policy.fields[name]
        if spec["kind"] != "text":
            continue
        if spec["min"] and len(value) < spec["min"]:
            problems.append(f"{name} needs at least {spec['min']} characters")
        if spec["max"] and len(value) > spec["max"]:
            problems.append(f"{name} may have at most {spec['max']} characters")
        if spec["case"] == "lower" and value[:1] != value[:1].lower():
            problems.append(f"{name} must start in lower case")
        if spec["case"] == "capital" and value[:1] != value[:1].upper():
            problems.append(f"{name} must start with a capital letter")
        if spec["no_period"] and value.endswith("."):
            problems.append(f"{name} must not end with a period")
    return problems


def _fix_text(spec, text):
    text = text.strip()
    if spec["no_period"]:
        text = text.rstrip(".").rstrip()
    if spec["case"] == "lower":
        text = text[:1].lower() + text[1:]
    elif spec["case"] == "capital":
        text = text[:1].upper() + text[1:]
    return text


def _slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _suggest(policy, subject, branch):
    """Build a subject that satisfies the template, or None when it cannot be done mechanically."""
    commit = policy.commit
    values = {}
    if branch and policy.branch:
        found = policy.branch[2].fullmatch(branch)
        values = {k: v for k, v in (found.groupdict() if found else {}).items() if v}
    text_names = [n for n, s in policy.fields.items() if s["kind"] == "text"]
    if text_names:
        # A subject that already starts with the filled prefix keeps only its summary.
        summary = subject
        prefix = policy.render(commit, {**values, text_names[0]: ""}) if values else None
        if prefix and subject.startswith(prefix.rstrip()):
            summary = subject[len(prefix.rstrip()):]
        values[text_names[0]] = _fix_text(policy.fields[text_names[0]], summary)
    for name, spec in policy.fields.items():
        if spec["kind"] == "one_of" and name in values and values[name] not in spec["one_of"]:
            return None
    candidate = policy.render(commit, values)
    if candidate and commit[2].fullmatch(candidate) and not _field_problems(
            policy, {n: v for n, v in commit[2].fullmatch(candidate).groupdict().items() if v}):
        return candidate
    return None


def check_subject(policy, subject, branch=None):
    if policy is None or policy.commit is None:
        return
    if len(subject) > MAX_SUBJECT_SCAN:
        raise ValueError("Subject is too long")
    problems = []
    found = policy.commit[2].fullmatch(subject)
    if not found:
        problems.append(f"subject must follow {policy.commit[0]}")
    else:
        problems += _field_problems(policy, {n: v for n, v in found.groupdict().items() if v})
    if policy.max_subject and len(subject) > policy.max_subject:
        problems.append(f"subject may have at most {policy.max_subject} characters")
    if problems:
        message = "Commit subject rejected: " + "; ".join(problems)
        suggestion = _suggest(policy, subject, branch)
        if suggestion and suggestion != subject:
            message += f"\nSuggested subject: {suggestion}"
        raise ValueError(message)


def check_branch(policy, name):
    if policy is None or policy.branch is None:
        return
    if len(name) > MAX_SUBJECT_SCAN:
        raise ValueError("Branch name is too long")
    found = policy.branch[2].fullmatch(name)
    problems = [] if found else [f"branch must follow {policy.branch[0]}"]
    if not problems:
        return
    suggestion = None
    for spec in policy.fields.values():
        if spec["kind"] == "text":
            slug = _slug(name)
            options = [slug]
            first = policy.fields.get("type")
            if first and first["kind"] == "one_of":
                options += [f"{choice}/{slug}" for choice in first["one_of"][:1]]
            for option in options:
                if policy.branch[2].fullmatch(option):
                    suggestion = option
                    break
    message = "Branch name rejected: " + "; ".join(problems)
    if suggestion:
        message += f"\nSuggested branch: {suggestion}"
    raise ValueError(message)
