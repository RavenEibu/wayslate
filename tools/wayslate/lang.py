"""Resolve the language preference of the current human."""
import json
import unicodedata

from .common import human, read_config


def register(commands):
    parser = commands.add_parser("lang", help="print a human's language preference")
    parser.add_argument("--human")
    parser.add_argument("--json", action="store_true")
    parser.set_defaults(run=run)


def normalize(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("human names and aliases must be non-empty strings")
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def identities(humans):
    """Resolve both legacy name fields and explicit display names."""
    if not isinstance(humans, dict):
        raise ValueError("[humans] must be a table")
    result = {}
    for login, entry in humans.items():
        if not isinstance(entry, dict) or entry.get("login", login) != login:
            raise ValueError(f"invalid login for humans.{login}")
        aliases = entry.get("aliases", [])
        if not isinstance(aliases, list):
            raise ValueError(f"humans.{login}.aliases must be an array")
        names = [entry[key] for key in ("name", "display_name") if key in entry]
        for name in (login, *names, *aliases):
            key = normalize(name)
            if result.setdefault(key, login) != login:
                raise ValueError(f"human alias collision: {name!r} ({result[key]}, {login})")
    return result


def run(args):
    config = read_config("humans")
    requested = args.human or human()
    humans = config.get("humans", {})
    login = identities(humans).get(normalize(requested), requested)
    entry = humans.get(login, {})
    language = entry.get("language") or config.get("default", {}).get("language") or "auto"
    if args.json:
        print(json.dumps({"human": login, "name": entry.get("display_name", entry.get("name", "")), "language": language}, ensure_ascii=False))
    else:
        print(language)
