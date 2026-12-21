"""Resolve optional private methods against an accepted project's explicit choices."""
import json
from pathlib import Path
import re
import tomllib

# Closed catalog of presentation and workflow methods. Every entry is a display
# preference: none can grant permissions, relax gates or change what is allowed.
OPTIONS = {
    "summary_position": {"first", "last"},
    "report_style": {"bullets", "paragraphs"},
    "planning": {"checklist", "outline"},
    "shortcut": {"show-plan", "show-summary"},
    "report_tone": {"neutral", "friendly", "formal"},
    "report_length": {"brief", "standard", "detailed"},
    "detail_level": {"minimal", "standard", "thorough"},
    "step_order": {"plan-first", "result-first"},
    # Clarifying questions about ambiguous requests only; never approvals or gates.
    "clarify_when": {"ambiguous", "blocked"},
}
PATTERNS = {"language": re.compile(r"[a-z]{2,3}(-[A-Z]{2})?")}

# Project-declared methods: opaque identifiers chosen from a closed list.
IDENTIFIER = re.compile(r"[a-z][a-z0-9-]{0,31}")
RESERVED = ("allow", "permit", "write", "gate", "approv", "secur", "bypass", "skip",
            "disable", "override", "admin", "sudo", "force", "policy", "rule", "exec",
            "command", "grant", "token", "secret", "credential")
MAX_CUSTOM, MAX_CHOICES = 16, 8


def _valid_choice(key, value):
    if not isinstance(value, str):
        return False
    if key in PATTERNS:
        return PATTERNS[key].fullmatch(value) is not None
    return value in OPTIONS[key]


def _safe_identifier(text):
    return (isinstance(text, str) and IDENTIFIER.fullmatch(text) is not None
            and not any(word in text for word in RESERVED))


def _allowed(policy):
    declared = policy.get("personal_methods", {})
    if not isinstance(declared, dict):
        raise ValueError("Invalid project method policy")
    allowed, custom = {}, declared.get("custom", {})
    for key, choices in declared.items():
        if key == "custom":
            continue
        if (key not in OPTIONS and key not in PATTERNS) or not isinstance(choices, list) or any(
            not _valid_choice(key, v) for v in choices
        ):
            raise ValueError("Invalid project method policy")
        allowed[key] = choices
    if not isinstance(custom, dict) or len(custom) > MAX_CUSTOM:
        raise ValueError("Invalid project method policy")
    for name, choices in custom.items():
        if (not _safe_identifier(name) or name in OPTIONS or name in PATTERNS
                or not isinstance(choices, list) or not 0 < len(choices) <= MAX_CHOICES
                or any(not _safe_identifier(v) for v in choices)):
            raise ValueError("Invalid project method policy")
        allowed[name] = choices
    return allowed


def resolve(policy, private):
    allowed = _allowed(policy)
    known = set(OPTIONS) | set(PATTERNS) | set(allowed)
    if set(private) != {"rules"} or not isinstance(private["rules"], list):
        raise ValueError("Invalid private rules document")
    effective, rejected, seen = {}, [], set()
    for index, rule in enumerate(private["rules"], 1):
        if not isinstance(rule, dict) or set(rule) != {"class", "key", "value"}:
            rejected.append([index, "invalid record"])
            continue
        key, value = rule["key"], rule["value"]
        if rule["class"] != "methodology" or not isinstance(key, str) or key not in known:
            rejected.append([index, "unsupported method"])
        elif key in seen:
            effective.pop(key, None)
            rejected.append([index, "duplicate method"])
        else:
            seen.add(key)
            if not isinstance(value, str) or value not in allowed.get(key, []):
                rejected.append([index, "project does not permit this choice"])
            else:
                effective[key] = value
    return {"effective": effective, "rejected": rejected}


def run(args):
    try:
        with args.project.open("rb") as project, args.private.open("rb") as private:
            result = resolve(tomllib.load(project), tomllib.load(private))
    except (OSError, ValueError):
        raise ValueError("Cannot validate methods. Use project rules only.") from None
    print(json.dumps(result if args.action == "explain" else result["rejected"]))
    return int(bool(result["rejected"]))


def register(commands):
    parser = commands.add_parser("rules", help="validate optional private methods locally")
    parser.add_argument("action", choices=["check", "explain"])
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--private", type=Path, required=True)
    parser.set_defaults(run=run)
