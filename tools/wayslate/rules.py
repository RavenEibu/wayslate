"""Resolve optional private methods against an accepted project's explicit choices."""
import json
from pathlib import Path
import tomllib

OPTIONS = {
    "summary_position": {"first", "last"},
    "report_style": {"bullets", "paragraphs"},
    "planning": {"checklist", "outline"},
    "shortcut": {"show-plan", "show-summary"},
}


def resolve(policy, private):
    allowed = policy.get("personal_methods", {})
    if not isinstance(allowed, dict):
        raise ValueError("Invalid project method policy")
    for key, choices in allowed.items():
        if key not in OPTIONS or not isinstance(choices, list) or any(
            not isinstance(v, str) or v not in OPTIONS[key] for v in choices
        ):
            raise ValueError("Invalid project method policy")
    if set(private) != {"rules"} or not isinstance(private["rules"], list):
        raise ValueError("Invalid private rules document")
    effective, rejected, seen = {}, [], set()
    for index, rule in enumerate(private["rules"], 1):
        if not isinstance(rule, dict) or set(rule) != {"class", "key", "value"}:
            rejected.append([index, "invalid record"])
            continue
        key, value = rule["key"], rule["value"]
        if rule["class"] != "methodology" or not isinstance(key, str) or key not in OPTIONS:
            rejected.append([index, "unsupported method"])
        elif key in seen:
            effective.pop(key, None)
            rejected.append([index, "duplicate method"])
        else:
            seen.add(key)
            if value not in allowed.get(key, []):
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
