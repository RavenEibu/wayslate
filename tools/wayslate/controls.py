"""Per-user hardening: controls a person adds for themselves that neither a project nor a profile can loosen.

Every control is something that only adds: a term to refuse, a repository to protect, an operation that needs a
receipt, or a scan to switch on. Layers are merged by union, so no layer can remove what another one added.
Keys that would relax anything do not exist, and any key outside the closed list is rejected.
"""
import hashlib
import json
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import sys
import tomllib

OPERATIONS = ("edit", "commit", "push", "merge-request")
LISTS = {"deny_terms", "protect_repos", "require_receipt"}
FLAGS = {"scan_output"}
MAX_ITEMS, MAX_TEXT = 200, 256
AUDIENCE = re.compile(r"[a-z][a-z0-9-]{0,31}")


def empty():
    return {"deny_terms": [], "protect_repos": [], "require_receipt": [], "receipts": {}, "scan_output": False, "audience": {}}


def _strings(table, key, need="a list of texts", minimum=1, maximum=MAX_TEXT):
    """Return a list of texts. An error names the key and what it takes, never a value: a deny term is private."""
    value = table.get(key.rpartition(".")[2], [])
    if not isinstance(value, list) or len(value) > MAX_ITEMS or any(
            not isinstance(v, str) or not minimum <= len(v.strip()) <= maximum or "\n" in v for v in value):
        raise ValueError(f"`{key}` must be {need}, with at most {MAX_ITEMS} items of {minimum} to {maximum} characters")
    return [v.strip() for v in value]


def parse(table):
    """Validate one `controls` table and return it in canonical form."""
    known = LISTS | FLAGS | {"audience"}
    if not isinstance(table, dict):
        raise ValueError("`controls` must be a table")
    if unknown := sorted(set(table) - known):
        raise ValueError(f"Unknown key {unknown[0][:40]!r}. Use {', '.join(sorted(known))}")
    result = empty()
    result["deny_terms"] = _strings(table, "deny_terms", minimum=3, maximum=64)
    result["protect_repos"] = _strings(table, "protect_repos", "a list of absolute paths")
    result["require_receipt"] = _strings(table, "require_receipt", f"a list of {', '.join(OPERATIONS)}")
    if any(op not in OPERATIONS for op in result["require_receipt"]):
        raise ValueError(f"`require_receipt` takes only {', '.join(OPERATIONS)}")
    if any(not (PurePosixPath(p).is_absolute() or PureWindowsPath(p).is_absolute()) for p in result["protect_repos"]):
        raise ValueError("`protect_repos` takes only absolute paths")
    flag = table.get("scan_output", False)
    if not isinstance(flag, bool):
        raise ValueError("`scan_output` must be true or false")
    result["scan_output"] = flag
    audiences = table.get("audience", {})
    if not isinstance(audiences, dict) or len(audiences) > 16:
        raise ValueError("`audience` must hold at most 16 tables, such as [controls.audience.partner]")
    for name, body in audiences.items():
        if not AUDIENCE.fullmatch(name) or not isinstance(body, dict) or set(body) - {"deny_terms"}:
            raise ValueError("Each `audience` must be a table with only `deny_terms`, under a lowercase name such as "
                             "[controls.audience.partner]")
        result["audience"][name] = _strings(body, f"audience.{name}.deny_terms", minimum=3, maximum=64)
    return result


def load(path, key="controls"):
    """Read a layer from a TOML file. A missing file adds nothing; a malformed one is an error that names the file."""
    try:
        data = tomllib.loads(Path(path).read_bytes().decode("utf-8-sig"))
    except FileNotFoundError:
        return empty()
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        # Only a TOML error says where the mistake is, and none of its messages quotes a value.
        reason = error if isinstance(error, tomllib.TOMLDecodeError) else "it is not a readable UTF-8 file"
        raise ValueError(f"Cannot read {Path(path).name}: {reason}") from None
    try:
        # In your own file every key belongs to the table. One outside it would look set and protect nothing.
        if key == "controls" and path_is_user_file(path) and (extra := sorted(set(data) - {key})):
            raise ValueError(f"Key {extra[0][:40]!r} is outside [controls]")
        return parse(data[key]) if key in data else empty()
    except ValueError as error:
        raise ValueError(f"Invalid controls in {Path(path).name}: {error}") from None


def path_is_user_file(path):
    return Path(path).name == "controls.toml"


def _repo_parts(text):
    """Normalized path components of a `PATH[=REMOTE]` entry, for parent-to-nested inheritance."""
    raw = text.partition("=")[0]
    path = PureWindowsPath(raw) if PureWindowsPath(raw).is_absolute() and not PurePosixPath(raw).is_absolute() else PurePosixPath(raw)
    return tuple(part.casefold() for part in path.parts)


def merge(*layers):
    """Union of every layer. Nothing a layer holds can be taken away by another.

    `receipts` says which operations need one in each repository. A layer that protects a repository and names no operation
    means all of them there, so what another layer names adds to that and never takes its place. A repository nested inside
    another inherits every operation of the outer one.
    """
    merged = empty()
    for layer in layers:
        for name in LISTS:
            merged[name] = sorted({*merged[name], *layer[name]})
        merged["scan_output"] = merged["scan_output"] or layer["scan_output"]
        for audience, terms in layer["audience"].items():
            merged["audience"][audience] = sorted({*merged["audience"].get(audience, []), *terms})
    for layer in layers:
        needed = merged["require_receipt"] if layer["require_receipt"] else OPERATIONS
        for repo in layer["protect_repos"]:
            merged["receipts"][repo] = sorted({*merged["receipts"].get(repo, []), *needed})
    parts = {repo: _repo_parts(repo) for repo in merged["receipts"]}
    for repo, child in parts.items():
        merged["receipts"][repo] = sorted({
            op for outer, parent in parts.items() if child[:len(parent)] == parent for op in merged["receipts"][outer]
        })
    return merged


def project_files(*folders):
    """The files whose [controls] apply in these folders, where None is the current one: each CONTEXT.toml from there up to its
    workspace, and the one of the companion that a code repository has. More folders only add.

    It raises ValueError when the registered companion is gone. Nobody knows then what it protects.
    """
    from .common import companion_for, own_workspace, require_working_companion
    found = []
    try:
        folders = dict.fromkeys(Path(folder or Path.cwd()).expanduser().resolve() for folder in folders or (None,))
    except FileNotFoundError:
        raise ValueError("The current folder no longer exists") from None
    for folder in folders:
        require_working_companion(folder)
        code, companion = companion_for(folder) or (None, None)
        found += [companion / "CONTEXT.toml"] if companion else []
        for candidate in (folder, *folder.parents):
            if (candidate / "CONTEXT.toml").is_file():
                found.append(candidate / "CONTEXT.toml")
            if (candidate == code or own_workspace(candidate) or (candidate / "AI_BOOTSTRAP.md").is_file()
                    or (candidate / ".git").exists()):
                break
    return list(dict.fromkeys(found))


def effective(project=None, home=None, also=()):
    """Return the controls in force for this person in this project: one CONTEXT.toml, or several that add up. `also` names
    repositories that the person protects on a command line, which counts like their own file."""
    from .common import home as wayslate_home
    files = project if isinstance(project, list) else [project] if project else []
    layers = [load(path) for path in files if Path(path).is_file()]
    own = load((home or wayslate_home()) / "rules" / "controls.toml")
    return merge(*layers, {**own, "protect_repos": [*own["protect_repos"], *also]})


def fingerprint(term):
    return hashlib.sha256(term.casefold().encode("utf-8")).hexdigest()[:8]


def summary(controls):
    """Counts and fingerprints only: the terms themselves are private."""
    return {"deny_terms": [fingerprint(t) for t in controls["deny_terms"]],
            "protect_repos": controls["protect_repos"], "require_receipt": controls["require_receipt"],
            "receipts": controls["receipts"],
            "scan_output": controls["scan_output"],
            "audience": {name: len(terms) for name, terms in controls["audience"].items()}}


def run(args):
    try:
        controls = effective(args.project or project_files())
    except ValueError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    print(json.dumps(summary(controls), indent=2))
    return 0


def add_arguments(parser):
    parser.add_argument("--project", type=Path, help="CONTEXT.toml with a [controls] table (default: the workspace's)")
