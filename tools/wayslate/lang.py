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


_AMBIGUOUS = object()


def identities(humans):
    """Resolve both legacy name fields and explicit display names.

    Explicit login/alias collisions fail immediately. Duplicate legacy `name`
    fields are marked ambiguous and only fail when actually looked up.
    """
    if not isinstance(humans, dict):
        raise ValueError("[humans] must be a table")
    strict = {}
    soft = {}
    for login, entry in humans.items():
        if not isinstance(entry, dict) or entry.get("login", login) != login:
            raise ValueError(f"invalid login for humans.{login}")
        aliases = entry.get("aliases", [])
        if not isinstance(aliases, list):
            raise ValueError(f"humans.{login}.aliases must be an array")
        strict_names = [login, *aliases]
        if "display_name" in entry:
            strict_names.append(entry["display_name"])
        for name in strict_names:
            key = normalize(name)
            if strict.setdefault(key, login) != login:
                raise ValueError(f"human alias collision: {name!r} ({strict[key]}, {login})")
        if "name" in entry:
            key = normalize(entry["name"])
            prev = soft.get(key)
            if prev is None:
                soft[key] = login
            elif prev != login:
                soft[key] = _AMBIGUOUS
    result = dict(soft)
    result.update(strict)
    return result


def resolve_login(humans, requested):
    mapping = identities(humans)
    key = normalize(requested)
    resolved = mapping.get(key, requested)
    if resolved is _AMBIGUOUS:
        raise ValueError(f"ambiguous human name: {requested!r}; pass an explicit login")
    return resolved


def _language(table, name):
    """The language of one table of humans.toml, or nothing when it names none."""
    if not isinstance(table, dict):
        raise ValueError(f"config/humans.toml: [{name}] must be a table, such as language = \"es\" below [{name}]")
    language = table.get("language", "")
    if not isinstance(language, str):
        raise ValueError(f"config/humans.toml: the language of [{name}] must be a text, such as \"es\"")
    return language.strip()


def run(args):
    config = read_config("humans")
    requested = args.human or human()
    humans = config.get("humans", {})
    login = resolve_login(humans, requested)
    entry = humans.get(login, {})
    language = _language(entry, f"humans.{login}") or _language(config.get("default", {}), "default") or "auto"
    if args.json:
        print(json.dumps({"human": login, "name": entry.get("display_name", entry.get("name", "")), "language": language}, ensure_ascii=False))
    else:
        print(language)
