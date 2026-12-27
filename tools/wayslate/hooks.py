"""Install neutral hook definitions into a client's own configuration, from the standard library only.

The core below never names a client. Each client is a row in hook_clients.CLIENTS.
Every installed command is `<launcher> hooks run <id> ...`, where the launcher is either the
installed `wayslate` command or `python3 path/to/wayslate.pyz`, so nothing needs pip, a network or a model.
"""
import argparse
import copy
from contextlib import redirect_stdout, suppress
import difflib
import io
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import threading
import zipfile

from . import agent_guard
from .common import edit_text, json_layout, json_text
from .hook_clients import CLIENTS, EVERY_CLIENT, canonical, hooks_installed

# id -> what runs, when. `event` is neutral; hook_clients maps it to the client's own name.
DEFINITIONS = {
    # Keep the gate's own surface and protected repositories out of an agent's reach. The installed command passes
    # no --policy, so commit and branch formats are not checked here: `gate guard --policy FILE` does that.
    "tool-guard": {"event": "before-tool", "match": None, "needs": ("root", "state"), "timeout": 10,
                   "client_args": ("guard",)},
    # Show the short rule cards that apply to what the person just asked.
    "prompt-cards": {"event": "prompt", "match": None, "needs": (), "timeout": 10, "client_args": ("context",)},
    # Hand the standing rules back at session start and after compaction, within the client's limit.
    "reload-start": {"event": "session-start", "match": None, "needs": (), "timeout": 10, "client_args": ("limit", "context")},
    "reload-compact": {"event": "after-compact", "match": None, "needs": (), "timeout": 10,
                       "client_args": ("limit", "context")},
    # Hold a reply that holds a forbidden term, once per turn.
    "draft-review": {"event": "stop", "match": None, "needs": (), "timeout": 15, "client_args": ("format",),
                     "fixed_args": ("--mode", "block")},
}
# A command that Wayslate wrote. The archive can carry its version, or the number that a browser adds to a second download.
OWNED = re.compile(r"(?:^|[\s/\\\"'])(?:wayslate(?:[^/\\\"'\n]*\.pyz)?|__main__\.py)[\"']?"
                   r"\s+hooks\s+run\s+([a-z][a-z-]*)(?=\s|$)", re.IGNORECASE)


class HookError(ValueError):
    pass


class LayoutError(HookError):
    """A client file that can only be saved in another layout than it has."""


# What cmd.exe reads as its own outside double quotes, and the single quote, at which `_words` would look for another one.
_WINDOWS_SIGNS = re.compile(r"[&^|<>()%']")
# Printed by the shell fallback when a json-decision guard fails to start (missing archive, bad Python, crash).
# Free of cmd.exe metacharacters (& ^ | < > ( ) % !) so `echo <json>` prints valid JSON verbatim on Windows.
_JSON_DENY_FALLBACK = '{"decision":"deny","reason":"Wayslate tool guard failed to run. The call did not run. Say so in your reply."}'


def _windows_word(word):
    """One word as list2cmdline writes it, which thinks of spaces and quotes, and not of the shell."""
    quoted = subprocess.list2cmdline([word])
    if quoted.startswith('"') or not _WINDOWS_SIGNS.search(quoted):
        return quoted
    # A backslash before the closing quote would make it part of the word, so each one there counts twice.
    return '"' + quoted + "\\" * (len(quoted) - len(quoted.rstrip("\\"))) + '"'


def subprocess_quote(words):
    if os.name == "nt":
        return " ".join(map(_windows_word, words))
    return shlex.join(words)


def launcher(portable=None, python=None):
    """The words that start Wayslate: a portable archive, the running archive, or the installed command."""
    if portable:
        if str(portable).startswith("-"):
            raise HookError("The portable path must not start with a dash")
        return [python or ("python" if os.name == "nt" else "python3"), str(portable)]
    running = sys.argv[0] if sys.argv else ""
    if running and zipfile.is_zipfile(running):
        return [python or ("python" if os.name == "nt" else "python3"), str(Path(running).resolve())]
    return ["wayslate"]


def command_for(identifier, options, words, client):
    definition = DEFINITIONS[identifier]
    extra = []
    for name in definition["needs"]:
        value = options.get(name)
        if not value:
            raise HookError(f"Hook {identifier} needs --{name}")
        extra += [f"--{name}", str(value)]
    for name in definition.get("client_args", ()):
        extra += {"limit": ["--limit", str(client["context_limit"])], "format": ["--format", client["decision"]],
                  "context": ["--format", client["context_format"]] if "context_format" in client else [],
                  "guard": ["--format", client["guard_format"]] if "guard_format" in client else []}[name]
    extra += definition.get("fixed_args", ())
    if identifier == "draft-review" and options.get("audience"):
        extra += ["--audience", options["audience"]]
    if options.get("home"):
        extra += ["--home", str(options["home"])]
    rendered = subprocess_quote([*words, "hooks", "run", identifier, *extra])
    if "guard" in definition.get("client_args", ()) and client.get("guard_format") == "json-decision":
        if os.name == "nt":
            return f"{rendered} || echo {_JSON_DENY_FALLBACK}"
        return f"out=$( {rendered} ) && [ -n \"$out\" ] && printf '%s\\n' \"$out\" || printf '%s\\n' '{_JSON_DENY_FALLBACK}'"
    return rendered


def owner(command):
    found = OWNED.search(command) if isinstance(command, str) else None
    return found.group(1) if found else None


def _words(command):
    """The words of a command as the client's shell reads them, or none when its quotes do not match."""
    if command.startswith("out=$( ") and ' ) && [ -n "$out" ] && ' in command:
        command = command[len("out=$( "):].rsplit(' ) && [ -n "$out" ] && ', 1)[0]
    try:
        tokens = shlex.split(command, posix=os.name != "nt")
    except ValueError:
        return []
    if "||" in tokens:
        tokens = tokens[:tokens.index("||")]
    return [word.strip('"') for word in tokens]


def _named(command):
    """The folders and the audience that an installed command names, as {option: value}."""
    words = _words(command)
    rest = words[words.index("run") + 1:] if "run" in words else []
    return {name[2:]: value for name, value in zip(rest, rest[1:]) if name in ("--root", "--state", "--audience", "--home")}


def _is_named(client):
    return client.get("layout") == "named"


def _own_handlers(entry):
    if not isinstance(entry, dict):
        return []
    handlers = entry.get("hooks")
    if isinstance(handlers, list):
        return [h for h in handlers if isinstance(h, dict) and owner(h.get("command")) is not None]
    return [entry] if owner(entry.get("command")) is not None else []


def _desired(client, identifier, command):
    definition = DEFINITIONS[identifier]
    event_name, matcher = client["events"][definition["event"]]
    matcher = definition["match"] or matcher
    handler = {"type": "command", "command": command,
               client["timeout_key"]: definition["timeout"] * client.get("timeout_scale", 1)}
    if event_name in client.get("flat_events", ()):
        return event_name, handler
    group = {"hooks": [handler]}
    if matcher:
        group = {"matcher": matcher, **group}
    return event_name, group


def _strip_events(events):
    if not isinstance(events, dict):
        raise HookError("The client configuration has an unexpected hooks layout")
    changed = False
    for event in list(events):
        if event == "enabled":
            continue
        entries = events[event]
        if not isinstance(entries, list):
            raise HookError("The client configuration has an unexpected hooks layout")
        kept, event_changed = [], False
        for entry in entries:
            own = _own_handlers(entry)
            if not own:
                kept.append(entry)
                continue
            changed = event_changed = True
            if isinstance(entry.get("hooks"), list):
                rest = [h for h in entry["hooks"] if h not in own]
                if rest:
                    kept.append({**entry, "hooks": rest})
        if kept:
            events[event] = kept
        elif event_changed:
            del events[event]
    return changed


def _event_tables(data, client_name=None):
    if not isinstance(data, dict):
        return []
    if client_name is not None:
        if _is_named(CLIENTS[client_name]):
            if any(not isinstance(spec, dict) for spec in data.values()):
                raise HookError("The client configuration has an unexpected hooks layout")
            return list(data.values())
        events = data.get("hooks")
        if events is not None and not isinstance(events, dict):
            raise HookError("The client configuration has an unexpected hooks layout")
        return [events] if isinstance(events, dict) else []
    return [spec for spec in data.values() if isinstance(spec, dict)]


def strip_owned(data, client_name=None):
    """Remove every entry Wayslate owns and leave all others untouched. Return the pruned copy."""
    data = copy.deepcopy(data)
    if client_name is not None and _is_named(CLIENTS[client_name]):
        for section in list(data):
            spec = data[section]
            if not isinstance(spec, dict):
                raise HookError("The client configuration has an unexpected hooks layout")
            if _strip_events(spec) and set(spec) <= {"enabled"}:
                del data[section]
        return data
    hooks = data.get("hooks")
    if hooks is None:
        return data
    _strip_events(hooks)
    if not hooks:
        del data["hooks"]
    return data


def _own_commands(data, client_name=None):
    return [handler["command"] for events in _event_tables(data, client_name)
            for event, entries in events.items() if event != "enabled" and isinstance(entries, list)
            for entry in entries for handler in _own_handlers(entry)]


def installed_options(data, client_name=None):
    """The options that an earlier install wrote into these hooks, so that a new one does not drop the guard or an audience."""
    return {name: value for command in _own_commands(data, client_name) for name, value in _named(command).items()}


def installed_launcher(data, client_name=None):
    """The words that start Wayslate in these hooks, or None when they are gone or start it from the folder of the moment."""
    commands = _own_commands(data, client_name)
    if not commands or not all(_launcher_state(command)[1] for command in commands):
        return None
    words = _words(commands[0])
    head = words[:words.index("hooks")]
    return None if any(word.lower().endswith(".pyz") and not Path(word).is_absolute() for word in head) else head


def _present_owned(events):
    if not isinstance(events, dict):
        raise HookError("The client configuration has an unexpected hooks layout")
    present, clean = {}, True
    for event, entries in events.items():
        if event == "enabled":
            continue
        if not isinstance(entries, list):
            raise HookError("The client configuration has an unexpected hooks layout")
        own = [entry for entry in entries if _own_handlers(entry)]
        if own:
            present[event] = own
            clean = clean and all(not isinstance(e.get("hooks"), list) or len(e["hooks"]) == 1 for e in own)
    return present, clean


def install_plan(client_name, data, identifiers, options, words):
    """Return the configuration with the chosen hooks installed. The input is never changed."""
    client = CLIENTS[client_name]
    wanted = {}
    for identifier in identifiers:
        event, entry = _desired(client, identifier, command_for(identifier, options, words, client))
        wanted.setdefault(event, []).append(entry)
    if _is_named(client):
        section = client["section"]
        if any(not isinstance(spec, dict) for spec in data.values()):
            raise HookError("The client configuration has an unexpected hooks layout")
        elsewhere = any(_present_owned(spec)[0] for key, spec in data.items() if key != section)
        disabled = (data.get(section) or {}).get("enabled") is False
        present, clean = _present_owned(data.get(section) or {})
        if not elsewhere and not disabled and present == wanted and clean:
            return copy.deepcopy(data)
        result = strip_owned(data, client_name)
        target = result.setdefault(section, {})
        if target.get("enabled") is False:
            del target["enabled"]
        for event, entries in wanted.items():
            target.setdefault(event, []).extend(entries)
        return result
    hooks = data.get("hooks")
    if hooks is not None and not isinstance(hooks, dict):
        raise HookError("The client configuration has an unexpected hooks layout")
    present, clean = _present_owned(hooks or {})
    if present == wanted and clean:
        return copy.deepcopy(data)  # already installed as asked
    result = strip_owned(data, client_name)
    result["hooks"] = result.get("hooks") or {}  # a client can write `"hooks": null`
    for event, entries in wanted.items():
        result["hooks"].setdefault(event, []).extend(entries)
    return result


def load(path):
    """Return (data, style, text) of a client file. A missing file is an empty object."""
    if not path.exists():
        return {}, (2, True), ""
    try:
        text = path.resolve().read_bytes().decode("utf-8-sig").replace("\r\n", "\n")
        if not text.strip():
            return {}, (2, True), text
        data = json.loads(text)
    except (OSError, ValueError):
        raise HookError("The client configuration is not valid JSON; fix it first") from None
    if not isinstance(data, dict):
        raise HookError("The client configuration is not a JSON object")
    style = json_layout(text) if text.strip() else (2, True)
    return data, style, text


def diff(old, new, name):
    return "".join(difflib.unified_diff(old.splitlines(True), new.splitlines(True), f"{name} (current)", f"{name} (after)"))


def _use_home(folder):
    """Work with the home that the command names, whatever the client passed on. Return what is wrong with it, or nothing."""
    chosen = folder.expanduser().resolve()
    os.environ["WAYSLATE_HOME"] = str(chosen)
    return "" if chosen.is_dir() else f"There is no Wayslate home at {chosen}, which --home names"


def run_hook(args):
    from . import cards, drafts, reload
    problem = _use_home(args.home) if args.home else ""
    if problem and args.hook == "tool-guard":  # nobody can say what it protects
        if getattr(args, "format", "exit") == "json-decision":
            print(json.dumps({"decision": "deny", "reason": f"{problem}. The call did not run. Say so in your reply."}))
            return 0
        print(f"{problem}\nThe call did not run. Say so in your reply.", file=sys.stderr)
        return 2
    if problem:
        print(f"warning: {problem}", file=sys.stderr)
    if args.hook == "tool-guard":
        return agent_guard.run(args)
    if args.hook == "prompt-cards":
        return _noted(args, cards.run)
    if args.hook in ("reload-start", "reload-compact"):
        args.event = args.hook.split("-")[1]
        return reload.run(args, _event_soon(cards.read_event))
    if args.hook == "draft-review":
        return _noted(args, drafts.run)
    print("Unknown hook", file=sys.stderr)
    return 2


def _event_soon(read, seconds=3):
    """The event that a client sends, or an empty one when it leaves standard input open. The rules matter more than the event,
    and a client stops waiting for them after a while."""
    if sys.stdin is None or sys.stdin.isatty():
        return {}
    try:
        source = sys.stdin.fileno()
    except (OSError, ValueError):  # it is no file, as in a test
        return read(sys.stdin)
    data = bytearray()

    def collect():  # not through sys.stdin: a thread that still waits in there makes Python end with an error
        with suppress(OSError):
            while part := os.read(source, 65536):
                data.extend(part)
                with suppress(ValueError):
                    json.loads(data)
                    return  # the whole event is here

    reader = threading.Thread(target=collect, daemon=True)
    reader.start()
    reader.join(seconds)
    return read(io.StringIO(bytes(data).decode("utf-8-sig", "replace")))


def _noted(args, work):
    """Run a prompt or stop hook, and note the turn when the person's journal is on.

    No new hook does it, because an older Wayslate that shares this home answers an unknown one with exit 2, and a client
    reads that as a refusal of the prompt.
    """
    from . import journal
    if getattr(args, "query", None) is not None or getattr(args, "file", None) or not journal.enabled():
        return work(args)
    stream = getattr(sys.stdin, "buffer", None)
    raw = stream.read().decode("utf-8-sig", "replace") if stream else sys.stdin.read()
    sys.stdin = io.StringIO(raw)
    if args.hook == "prompt-cards":
        try:
            parsed = json.loads(raw) if raw.lstrip().startswith("{") else {}
        except ValueError:
            parsed = {}
        # Pre-invocation hooks can fire on every model call of a turn; record OPEN only on the first call.
        step = parsed.get("invocationNum") if isinstance(parsed, dict) else None
        if not (isinstance(step, int) and not isinstance(step, bool) and step != 0):
            journal.note(journal.OPEN, raw)  # before the model starts, so that a cut-off turn leaves a trace
        return work(args)
    with redirect_stdout(io.StringIO()) as shown:
        code = work(args)
    output = shown.getvalue()
    print(output, end="")
    try:
        stop_event = json.loads(raw) if raw.lstrip().startswith("{") else {}
    except ValueError:
        stop_event = {}
    aborted = isinstance(stop_event, dict) and stop_event.get("terminationReason") in ("USER_CANCELED", "ERROR")
    if output.strip() in ("", "{}") and not aborted:  # a held, cancelled or errored turn has not ended cleanly
        journal.note(journal.DONE, raw)
    return code


def registry_path():
    from .common import home
    return home() / "config" / "hooks-installed.json"


def _registry(strict=False):
    """The client files that `hooks install` wrote. With `strict`, a record that is there and cannot be read is an error."""
    try:
        entries = json.loads(registry_path().read_text(encoding="utf-8"))["entries"]
        if isinstance(entries, list):
            return entries
    except FileNotFoundError:
        return []
    except (OSError, ValueError, KeyError, TypeError):
        pass
    if strict:
        raise HookError(f"{registry_path()} is damaged, so the client files to protect are unknown. Run "
                        "`wayslate hooks install` again for each client (with the same `--config` if you used one) to write it")
    return []


def _remember(client, path, present):
    from .common import atomic_write
    entry = {"client": client, "path": str(path)}
    entries = [e for e in _registry() if e != entry]
    if present:
        entries.append(entry)
    atomic_write(registry_path(), (json.dumps({"entries": entries}, indent=2) + "\n").encode("utf-8"))


def installed_paths():
    """Absolute client files that hold Wayslate hooks, for guards that protect them.

    The record can be gone, or come from another computer with a cloned home. So each client's usual file counts too, when it
    holds these hooks.
    """
    found = [Path(e["path"]) for e in _registry(strict=True) if isinstance(e, dict) and isinstance(e.get("path"), str)]
    for name in CLIENTS:
        with suppress(HookError, OSError):
            data = load(client_path(name))[0]
            if _own_commands(data):
                found.append(client_path(name))
    return found


def clients_with(*names):
    """The clients that run all of these hooks, among the ones where Wayslate installed any."""
    found = []
    for entry in _registry():
        try:
            if set(names) <= status(entry["client"], Path(entry["path"]))["hooks"].keys():
                found.append(entry["client"])
        except (HookError, OSError, KeyError, TypeError):
            continue
    return found


def client_path(name):
    return CLIENTS[name]["path"]()


def _target(args):
    return (args.config or client_path(args.client)).expanduser()


def _confirm(args, message):
    if args.yes:
        return
    if not sys.stdin.isatty():
        raise HookError("Confirmation needs a terminal. Review with --dry-run, then rerun with --yes")
    if input(f"{message} Type yes to continue: ").strip().lower() != "yes":
        raise HookError("Cancelled")


def _refuse_in_agent_session(args):
    sign = agent_guard.session_sign()
    if sign and not args.dry_run:
        raise HookError(f"Changing a client's hooks is refused inside an agent session, and {sign} is set here")


def _change(args, build):
    """Work out the change to a client's file. Nothing is written. Return (path, data, its new form, text, new text)."""
    path = _target(args)
    data, style, text = load(path)
    if style is None and not args.reformat:
        raise LayoutError("The file layout is not standard JSON, so saving would reformat it. Review with --dry-run, then pass "
                          "--reformat")
    updated = build(data)
    return path, data, updated, text.replace("\r\n", "\n"), "" if not updated else json_text(updated, style or (2, True))


def _apply(args, build):
    _refuse_in_agent_session(args)
    if args.action == "install" and not args.dry_run:
        _require_verified(args)
    path, data, updated, plain, new_text = _change(args, build)
    # Resolve the folder, not the file: the file may be gone after a removal, and /var and /private/var are one place.
    place = path.absolute().parent.resolve() / path.name
    if updated == data:
        if updated and args.action == "install" and not args.dry_run:
            _remember(args.client, place, True)  # the record may be gone or damaged
        print(f"{args.client}: no change in {path}")
        return 0
    print(diff(plain, new_text, str(path)) or "(no textual change)", end="")
    if args.dry_run:
        return 0
    _confirm(args, f"Write {path}?")
    if not new_text:
        if path.exists():
            path.resolve().unlink()
    elif path.exists():
        edit_text(path, lambda _: new_text)
    else:
        from .common import atomic_write
        atomic_write(path, new_text.encode("utf-8"), mode=0o600)
    _remember(args.client, place, bool(updated) and args.action == "install")
    print(f"{args.client}: updated {path}")
    return 0


def _moved_home():
    """The home that every installed command has to name, or None for the usual one, which Wayslate finds by itself.

    A client does not always pass WAYSLATE_HOME on. Without it, the rules, the cards and the protected repositories of
    another home would count, and nobody would notice.
    """
    from .common import default_home, home
    chosen = home()
    return None if chosen == default_home() else chosen


def _options(args):
    return {"root": args.root.resolve() if args.root else None, "state": args.state.resolve() if args.state else None,
            "audience": args.audience, "home": _moved_home()}


def _archive(args):
    """The portable path to write. The client's own file counts in every folder, so there it is the full path.

    Without the archive, Python ends with 2, and a client takes that from a prompt hook as a refusal of the prompt.
    """
    return args.portable if not args.portable or args.config else archive_path(args.portable)


def archive_path(name):
    path = os.path.abspath(os.path.expanduser(name))
    if not zipfile.is_zipfile(path):
        raise HookError(f"There is no Wayslate archive at {path}, and without it the client would refuse every prompt")
    return path


def archive_python():
    """The Python to put before an archive when the usual one is too old or missing, or None."""
    found = shutil.which("python" if os.name == "nt" else "python3")
    return None if found and _runs_wayslate(found) else sys.executable


def _wanted(args):
    """Return (the hooks to install, their options, the words that start Wayslate), or stop when they could not run."""
    words = getattr(args, "words", None) or launcher(_archive(args), args.python)
    found = shutil.which(words[0]) if len(words) > 1 else None
    if found and not _runs_wayslate(found):
        raise HookError(f"`{words[0]}` on this computer is not Python 3.11 or newer, so no hook would run. Add --python "
                        f"with the path of a newer one, such as {sys.executable}")
    if owner(subprocess_quote([*words, "hooks", "run", "prompt-cards"])) is None:
        raise HookError(f"`hooks status` and `hooks remove` know these hooks by the name of the archive. Rename {words[-1]} so "
                        "that it starts with `wayslate`")
    options = _options(args)
    # Without --only, install every hook whose inputs were given (the tool guard needs --root and --state).
    identifiers = list(args.only or [name for name, d in DEFINITIONS.items() if all(options.get(n) for n in d["needs"])])
    unknown = [i for i in identifiers if i not in DEFINITIONS]
    if unknown:
        raise HookError("Unknown hook " + unknown[0])
    client = CLIENTS[args.client]
    absent = [i for i in identifiers if DEFINITIONS[i]["event"] not in client["events"]]
    if absent:
        note = f"{client['label']} has no moment at which {absent[0]} could give the model a text"
        if args.only:
            raise HookError(note)
        identifiers = [i for i in identifiers if i not in absent]
    return identifiers, options, words, f"{note}, so it is left out" if absent else ""


def _require_verified(args):
    if not CLIENTS[args.client].get("verified", True) and not args.accept_unverified:
        raise HookError(f"The {CLIENTS[args.client]['label']} row is written from its documentation and not yet "
                        "checked against the program. Read --dry-run, then pass --accept-unverified")


def preview_install(args):
    """Return (the client's file, whether an install would change it). It writes and prints nothing."""
    _require_verified(args)
    identifiers, options, words, _ = _wanted(args)
    path, data, updated, _, _ = _change(args, lambda data: install_plan(args.client, data, identifiers, options, words))
    return path, updated != data


def preview_remove(args):
    """The same for a removal."""
    path, data, updated, _, _ = _change(args, lambda data: strip_owned(data, args.client))
    return path, updated != data


def _for_each(args, names, run):
    """Run an action for several clients. When one file cannot be changed, the others still are."""
    if args.config:
        raise HookError("--config names the file of one client, so name that client too")
    _refuse_in_agent_session(args)
    worst = 0
    for name in names:
        try:
            worst = max(worst, run(argparse.Namespace(**{**vars(args), "client": name})))
        except (HookError, OSError) as error:
            print(f"error: {name} was not changed: {error}", file=sys.stderr)
            worst = 2
    return worst


def _install_everywhere(args):
    from .common import provider_disabled
    found = hooks_installed()
    names = [name for name in found if not provider_disabled(name)]
    for name in found:
        if name not in names:
            print(f"{name}: skipped, because it is turned off in config/providers.toml")
    if not names:
        raise HookError(f"No client that runs hooks was found on this computer. Name one: {', '.join(sorted(CLIENTS))}")

    def install(one):
        if one.only:
            one.only = [name for name in one.only if DEFINITIONS[name]["event"] in CLIENTS[one.client]["events"]]
            if not one.only:
                print(f"{one.client}: skipped, because it has no moment for these hooks")
                return 0
        return run_install(one)
    return _for_each(args, names, install)


def run_install(args):
    if args.client == EVERY_CLIENT:
        return _install_everywhere(args)
    identifiers, options, words, left_out = _wanted(args)
    if left_out:
        print(left_out)
    code = _apply(args, lambda data: install_plan(args.client, data, identifiers, options, words))
    if not code and options["home"]:
        print(f"note: each hook names your Wayslate home, {options['home']}. Wayslate 0.25 and older refuse every prompt at that "
              "option, so first upgrade each copy that shares this file", file=sys.stderr)
    if not code and not args.dry_run and status(args.client, _target(args))["state"] != "connected":
        print(f"warning: these hooks do not run yet, because `{subprocess_quote(words)}` does not start here. Make that "
              "command work, or install again with --portable PATH", file=sys.stderr)
    return code


def hooked_elsewhere():
    """The recorded files that hold hooks and that no client uses by itself, such as the settings of a project, as commands
    that remove them. A project can share its settings, so nothing removes those on its own."""
    usual = {str(path.absolute().parent.resolve() / path.name) for path in map(client_path, CLIENTS)}
    found = []
    for entry in _registry():
        with suppress(HookError, OSError, KeyError, TypeError):
            if entry["path"] not in usual and status(entry["client"], Path(entry["path"]))["hooks"]:
                found.append(f"wayslate hooks remove --client {entry['client']} --config \"{entry['path']}\"")
    return found


def _remove_everywhere(args):
    """Also from a client that was turned off since, because its hooks still run."""
    names = [name for name in CLIENTS if client_path(name).exists()]
    code = _for_each(args, names, run_remove)
    if not names:
        print("No client on this computer has Wayslate hooks")
    for command in hooked_elsewhere():
        print(f"note: another file keeps its hooks. Remove them with: {command}", file=sys.stderr)
    return code


def run_remove(args):
    return (_remove_everywhere(args) if args.client == EVERY_CLIENT
            else _apply(args, lambda data: strip_owned(data, args.client)))


def _runs_wayslate(python):
    """Whether this interpreter is new enough. An older one fails in every hook, and then a client goes on without them.

    It runs the interpreter, so only `hooks install` asks, for the one that the person named.
    """
    try:
        check = "import sys; raise SystemExit(sys.version_info < (3, 11))"
        return subprocess.run([python, "-c", check], capture_output=True, timeout=20).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _named_too_old(python):
    """Whether the file behind an interpreter carries a version below 3.11 in its name, such as python3.9."""
    version = re.search(r"python(\d+)\.(\d+)", Path(python).resolve().name)
    return version is not None and (int(version[1]), int(version[2])) < (3, 11)


def _launcher_state(command, workspace=None):
    """Return (portable or installed, whether its program is there). It only looks: nothing that a client file names is run."""
    words = _words(command)
    if not words:
        return "unknown", False
    index = next((i for i, w in enumerate(words) if w == "hooks"), 0)
    head = words[:index]
    target = next((w for w in head if w.lower().endswith(".pyz")), None)
    if target:
        archive = (workspace or Path.cwd()) / Path(target).expanduser()
        python = shutil.which(head[0])
        if not archive.is_file() or not python or _named_too_old(python):
            return "portable", False
        try:
            with zipfile.ZipFile(archive) as app:
                return "portable", {"__main__.py", "wayslate/__main__.py"} <= set(app.namelist())
        except (OSError, zipfile.BadZipFile):
            return "portable", False
    return "installed", bool(head) and shutil.which(head[0]) is not None


def _ignored(client, name, event, command, is_flat=False):
    """Whether an earlier release put a hook at a moment, or in a format, whose text this client does not give the model."""
    if name not in DEFINITIONS:
        return False
    wanted = client["events"].get(DEFINITIONS[name]["event"], (None,))[0]
    args = DEFINITIONS[name].get("client_args", ())
    bad_context = "context" in args and "context_format" in client and f"--format {client['context_format']}" not in command
    bad_guard = ("guard" in args and "guard_format" in client
                 and (f"--format {client['guard_format']}" not in command
                      or (client["guard_format"] == "json-decision" and " || " not in command)))
    bad_shape = is_flat != (event in client.get("flat_events", ()))
    return event != wanted or bad_context or bad_guard or bad_shape


def status(client_name, path, *, workspace=None):
    data, _, _ = load(path) if path.exists() else ({}, None, "")
    client = CLIENTS[client_name]
    if _is_named(client):
        if any(not isinstance(spec, dict) for spec in data.values()):
            raise HookError("The client configuration has an unexpected hooks layout")
        tables = list(data.items())
    else:
        tables = [(None, events) for events in _event_tables(data, client_name)]
    found, moved = {}, False
    for section_key, events in tables:
        wrong_section = _is_named(client) and section_key != client["section"]
        for event, entries in events.items():
            if event == "enabled":
                continue
            if not isinstance(entries, list):
                raise HookError("The client configuration has an unexpected hooks layout")
            for entry in entries:
                is_flat = isinstance(entry, dict) and not isinstance(entry.get("hooks"), list)
                for handler in _own_handlers(entry):
                    mode, reachable = _launcher_state(handler["command"], workspace)
                    name = owner(handler["command"])
                    chosen = _named(handler["command"]).get("home")
                    moved = moved or (name in found) or wrong_section or events.get("enabled") is False or _ignored(
                        client, name, event, handler["command"], is_flat=is_flat)
                    found[name] = {"event": event, "mode": mode, "launcher_found": reachable, **({"home": chosen} if chosen else {})}
    state = ("not-installed" if not found else
             "installed-but-launcher-missing" if not all(hook["launcher_found"] for hook in found.values()) else
             "installed-but-outdated" if moved else "connected")
    return {"client": client_name, "file": str(path), "hooks": found, "state": state}


def _other_homes(report):
    """The homes that these hooks name and this command does not use, each with a word on one that is gone."""
    from .common import home
    named = {hook["home"] for hook in report["hooks"].values() if "home" in hook}
    return [f"{name}{'' if Path(name).is_dir() else ' (gone, so the guard refuses every call)'}"
            for name in sorted(named) if Path(name) != home()]


def run_status(args):
    names = [args.client] if args.client not in (None, EVERY_CLIENT) else list(CLIENTS)
    reports, problems = [], []
    for name in names:
        path = (args.config or client_path(name)).expanduser()
        try:
            reports.append(status(name, path))
        except (HookError, OSError) as error:  # one file with a mistake does not hide the other clients
            reports.append({"client": name, "file": str(path), "hooks": {}, "state": "unreadable"})
            problems.append(f"error: {path}: {error}")
    if args.json:
        print(json.dumps(reports, indent=2))
    else:
        for r in reports:
            modes = sorted({v["mode"] for v in r["hooks"].values()}) or ["-"]
            print(f"{r['client']}: {r['state']} ({'/'.join(modes)}) {r['file']}")
            if r["state"] == "installed-but-outdated":
                print(f"  A hook here gives the model nothing. Run wayslate hooks install --client {r['client']} again, with "
                      "the options you used before. Preview it with --dry-run")
            if others := _other_homes(r):
                print(f"  These hooks use another Wayslate home than this command: {', '.join(others)}")
    print("\n".join(problems), end="\n" if problems else "", file=sys.stderr)
    return 2 if problems else 0


def _guarded(function):
    def wrapper(args):
        try:
            return function(args)
        except (HookError, OSError) as error:
            print(f"error: {error}", file=sys.stderr)
            return 2
    return wrapper


def folder(value):
    if not value.strip():  # an unset variable would name the current folder
        raise ValueError
    return Path(value)


def register(commands):
    parser = commands.add_parser("hooks", help="connect Wayslate hooks to an AI client, or run one")
    actions = parser.add_subparsers(dest="action", required=True)

    def client(sub):
        sub.add_argument("--client", type=canonical, choices=[*sorted(CLIENTS), EVERY_CLIENT], required=True,
                         help=f"{EVERY_CLIENT}: every client on this computer that runs hooks")
        sub.add_argument("--config", type=Path, help="client file to edit instead of the default")
        sub.add_argument("--dry-run", action="store_true", help="show the change and write nothing")
        sub.add_argument("--yes", action="store_true", help="skip the confirmation prompt")
        sub.add_argument("--reformat", action="store_true", help="allow rewriting a non-standard JSON layout")
        sub.add_argument("--accept-unverified", action="store_true",
                         help="write a client row that was not yet checked against the program")

    install = actions.add_parser("install", help="add Wayslate hooks to a client's configuration")
    client(install)
    install.add_argument("--only", action="append", choices=sorted(DEFINITIONS))
    install.add_argument("--portable", help="path of wayslate.pyz. With --config, a relative path stays relative to the project")
    install.add_argument("--python", help="interpreter to put before the portable path")
    install.add_argument("--root", type=Path)
    install.add_argument("--state", type=Path)
    install.add_argument("--audience", help="draft-review: also refuse the terms listed for this audience")
    install.set_defaults(run=_guarded(run_install))

    remove = actions.add_parser("remove", aliases=["uninstall"], help="remove only the hooks Wayslate added")
    client(remove)
    remove.set_defaults(run=_guarded(run_remove))

    show = actions.add_parser("status", help="report whether a client is connected")
    show.add_argument("--client", type=canonical, choices=[*sorted(CLIENTS), EVERY_CLIENT])
    show.add_argument("--config", type=Path)
    show.add_argument("--json", action="store_true")
    show.set_defaults(run=_guarded(run_status))

    hook = actions.add_parser("run", help="run one hook; clients call this")
    each = hook.add_subparsers(dest="hook", required=True, metavar="HOOK")
    from . import cards, drafts, reload
    guard = each.add_parser("tool-guard")
    agent_guard.add_arguments(guard)
    prompt = each.add_parser("prompt-cards")
    cards.add_arguments(prompt)
    for name in ("reload-start", "reload-compact"):
        reloading = each.add_parser(name)
        reload.add_arguments(reloading)
    review = each.add_parser("draft-review")
    drafts.add_arguments(review)
    for sub in each.choices.values():
        # `hooks install` writes it for a home that moved. Wayslate 0.25 and older do not know it, and refuse every prompt.
        sub.add_argument("--home", type=folder, metavar="PATH", help="Wayslate home to use instead of WAYSLATE_HOME")
        sub.set_defaults(run=run_hook)
    hook.set_defaults(run=run_hook)
