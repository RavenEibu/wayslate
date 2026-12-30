"""Resolve optional private methods, and list or add the standing rules a human approved."""
import argparse
import json
from pathlib import Path
import re

from . import cards, controls, drafts, outputscan, reload, rule_copies
from .common import read_toml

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
    if args.action == "list":
        return list_rules(args)
    if args.action == "add":
        return add_rule(args)
    missing = [flag for flag in ("--project", "--private") if getattr(args, flag[2:], None) is None]
    if missing:
        args.parser.error("the following arguments are required: " + ", ".join(missing))
    try:
        result = resolve(read_toml(args.project), read_toml(args.private))
    except (OSError, ValueError):
        raise ValueError("Cannot validate methods. Use project rules only.") from None
    print(json.dumps(result if args.action == "explain" else result["rejected"]))
    return int(bool(result["rejected"]))


def list_rules(args):
    from .standing_rules import show

    return show(args.workspace, global_only=args.everywhere and args.workspace is None)


def add_rule(args):
    from .standing_rules import add

    return add(args.rule, workspace=args.workspace, confirmed=args.yes)


def remove_rule(args):
    from .standing_rules import remove

    return remove(args.rule, workspace=args.workspace, confirmed=args.yes)


def register(commands):
    parser = commands.add_parser("rules", help="list, add, remove or export standing rules, and validate optional private methods")

    def methods(target):
        # Suppressed defaults let these options appear before or after the action.
        target.add_argument("--project", type=Path, default=argparse.SUPPRESS)
        target.add_argument("--private", type=Path, default=argparse.SUPPRESS)

    methods(parser)
    actions = parser.add_subparsers(dest="action", required=True, metavar=(
        "{add,card,check,controls,copies,explain,export,list,reload,remove,review-draft,scan-output}"))
    for name, text in (("check", "report private methods the project rejects"),
                       ("explain", "show accepted and rejected private methods")):
        action = actions.add_parser(name, help=text)
        methods(action)
        action.set_defaults(run=run, parser=action)

    listing = actions.add_parser("list", help="print the effective project, user, and core rules")
    listing.add_argument("--workspace", type=Path, metavar="DIR", help="workspace to read RULES.md from (default: current)")
    listing.add_argument("--global", dest="everywhere", action="store_true", help="omit project rules unless --workspace is given")
    listing.set_defaults(run=run)

    control = actions.add_parser("controls", help="show the hardening controls in force for you in this project")
    controls.add_arguments(control)
    control.set_defaults(run=controls.run)

    card = actions.add_parser("card", help="print the rule cards that apply to a request")
    cards.add_arguments(card)
    card.set_defaults(run=cards.run)

    reloading = actions.add_parser("reload", help="print the standing rules within a byte limit, for session start or after compaction")
    reload.add_arguments(reloading)
    reloading.set_defaults(run=reload.run)

    review = actions.add_parser("review-draft", help="check a draft for terms you or an audience must not see")
    drafts.add_arguments(review)
    review.set_defaults(run=drafts.run)

    scanning = actions.add_parser("scan-output", help="scan a diff, file names or a commit message for terms, card numbers and secrets")
    outputscan.add_arguments(scanning)
    scanning.set_defaults(run=outputscan.run)

    exporting = actions.add_parser("export", help="print your rules as one text, for a chat or a model that reads no file of yours")
    rule_copies.add_export_arguments(exporting)
    exporting.set_defaults(run=rule_copies.export)

    copying = actions.add_parser("copies", help="say which copies of your rules are current, in files and in chats")
    rule_copies.add_copies_arguments(copying)
    copying.set_defaults(run=rule_copies.show)

    removing = actions.add_parser("remove", help="retire one rule, and take it out of the copies in files")
    removing.add_argument("rule", help="the rule as `rules list` prints it")
    scope = removing.add_mutually_exclusive_group(required=True)
    scope.add_argument("--workspace", type=Path, metavar="DIR", help="remove it from this workspace")
    scope.add_argument("--global", dest="everywhere", action="store_true", help="remove it from your rules for every project")
    removing.add_argument("--yes", "-y", action="store_true",
                          help="skip the terminal prompt because the human already confirmed that this exact rule goes")
    removing.set_defaults(run=remove_rule)

    adding = actions.add_parser("add", help="save one rule a human approved")
    adding.add_argument("rule")
    scope = adding.add_mutually_exclusive_group(required=True)
    scope.add_argument("--workspace", type=Path, metavar="DIR", help="add to this workspace (team workspaces get a proposal)")
    scope.add_argument("--global", dest="everywhere", action="store_true", help="add to your rules for every project")
    adding.add_argument("--yes", "-y", action="store_true",
                        help="skip the terminal prompt because the human already confirmed this exact rule")
    adding.set_defaults(run=run)
