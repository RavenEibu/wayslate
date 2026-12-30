"""Connect the AI clients of this computer in one step: skills, rules, the MCP server, hooks and, on request, the journal.

It has no table of clients and no writer of its own. The clients are rows in hook_clients.py, and each step is the function
behind `sync`, `sync --rules`, `mcp --install`, `hooks install` or `journal on`. This file adds one preview of every file that
changes, and one question for all of them. What somebody chose before stays: the guard of the hooks, the limits of a server,
an entry that calls another machine, and a client that config/providers.toml turns off.
"""
import argparse
from collections import Counter
from collections.abc import Callable
import contextlib
from dataclasses import dataclass
import io
import os
from pathlib import Path
import subprocess
import sys

from . import agent_guard, client_config, common, hook_clients, hooks, journal, mcp_install, rule_blocks, sync
from .doctor import diagnose_home

NEW_LAYOUT = "the file gets the usual JSON layout"
IN_SESSION = "skipped in agent session (run from your terminal)"
FAILURES = (OSError, ValueError, RuntimeError, subprocess.CalledProcessError)


@dataclass
class Step:
    """One file or folder. Without a change, it is as it should be, or `problem` says why nothing can happen."""
    kind: str
    client: str
    place: object
    change: str = ""
    note: str = ""
    problem: str = ""
    failed: bool = False  # the problem is a mistake that somebody has to repair, and not a limit of the client
    run: Callable | None = None


# ---- Which clients ----

def _supports(name, configured):
    """What this client can get, as (skills, rules, MCP, hooks)."""
    provider = configured.get(name)
    return (provider is not None and provider.skills_dir is not None, provider is not None and provider.rules_file is not None,
            name in hook_clients.MCP and name not in hook_clients.SHARED_MCP, name in hook_clients.CLIENTS)


def _choose(args):
    """The clients that the person named, or all that are on this computer or in config/providers.toml, by their own names."""
    configured = common.providers()
    known = dict.fromkeys([*hook_clients.INSTALLED, *configured, *common.disabled_providers()])
    if not args.client:
        found = common.installed_clients()
        return [name for name in known if name in found or name in configured]
    names = [raw if raw in known else hook_clients.canonical(raw.strip().lower()) for raw in args.client]
    for raw, name in zip(args.client, names):
        if name not in known:
            raise ValueError(f"unknown client: {raw}. Choose from: {', '.join(known)}")
    return list(dict.fromkeys(names))


# ---- The steps that connect ----

def _broken(kind, client, place, error):
    return Step(kind, client, place, problem=str(error), failed=True)


def _taken(messages):
    if not messages:
        return ""
    return f"{len(messages)} {'name is' if len(messages) == 1 else 'names are'} taken by skills of your own"


def _skills(root, name, provider):
    changes, taken = [], []

    def say(text, file=None):
        (changes if file is None else taken).append(text)

    def run():
        with common.locked(root / ".wayslate-state" / "home.lock"):
            sync.refresh(root, name, say=lambda text, file=None: None)  # a taken name is in the preview, and is no failure
        return 0
    try:
        sync.refresh(root, name, dry_run=True, say=say)
    except FAILURES as error:
        return _broken("skills", name, provider.skills_dir, error)
    return Step("skills", name, provider.skills_dir, f"link or refresh {len(changes)} skills" if changes else "", _taken(taken), run=run)


def _rules(root, configured, names):
    def run(clients):
        with common.locked(root / ".wayslate-state" / "home.lock"):
            return rule_blocks.sync(root, configured, set(clients))
    try:
        with contextlib.redirect_stderr(io.StringIO()):  # a warning about long rules comes with the write
            found = rule_blocks.preview(root, configured, set(names))
    except FAILURES as error:
        yield _broken("rules", ", ".join(names), root / "rules" / "user.md", error)
        return
    for clients, path, writes, problem in found:
        yield Step("rules", ", ".join(clients), path, "write your rules between two marks" if writes else "", problem=problem,
                   failed=bool(problem) and not common.is_link(path), run=lambda clients=clients: run(clients))


def _server(name, args):
    """The entry of the MCP server. One that works stays as it is, because somebody may have chosen its command and limits."""
    label = hook_clients.mcp_name(name)
    place = hook_clients.mcp_target(name)["path"]
    try:
        entry = mcp_install.installed_entry(name)
        if args.url:
            if problem := mcp_install.remote_problem(label, args.token_env):
                return Step("mcp", name, place, problem=problem)
            options = {"url": args.url, "token_env": args.token_env}
        elif elsewhere := client_config.address(entry):
            return Step("mcp", name, place, note=f"calls {elsewhere}. For a server on this computer: wayslate mcp --install {label}")
        elif entry and not args.portable and mcp_install.entry_starts(entry):
            return Step("mcp", name, place)
        else:
            command, words = (sys.executable, [args.portable, "mcp"]) if args.portable else mcp_install.default_launcher()
            options = {"command": command, "args": [*words, *mcp_install.entry_limits(entry)]}
        place, changes = mcp_install.preview_mcp_client(name, **options)
    except FAILURES as error:
        return _broken("mcp", name, place, error)
    what = f"call the server at {args.url}" if args.url else f"{'update' if entry else 'add'} the server that the client starts"
    return Step("mcp", name, place, what if changes else "",
                run=lambda: mcp_install.install_mcp_client(label, **options) and 0)


def _hook_options(name, action, args=None):
    """What `hooks install` takes for one client. The guard, an audience and a launcher that works stay as they are."""
    options = argparse.Namespace(client=name, action=action, config=None, dry_run=False, yes=True, reformat=False,
                                 accept_unverified=False, only=None, portable=None, python=None, root=None, state=None,
                                 audience=None, words=None)
    if args is None:
        return options
    data = hooks.load(hooks.client_path(name))[0]
    kept = hooks.installed_options(data, name)
    if {"root", "state"} <= kept.keys():
        options.root, options.state = Path(kept["root"]), Path(kept["state"])
    options.audience = kept.get("audience")
    options.portable = args.portable
    options.words = None if args.portable else hooks.installed_launcher(data, name)
    if options.words is None:
        options.python = hooks.archive_python()
    return options


def _in_any_layout(preview, options):
    """Preview a change to a client's hooks, also in a file with a layout of its own. Then the table says that it changes."""
    try:
        return preview(options)
    except hooks.LayoutError:
        options.reformat = True
        return preview(options)


def _hooks(name, args):
    place = hooks.client_path(name)
    try:
        options = _hook_options(name, "install", args)
        connected = bool(hooks.status(name, place)["hooks"])
        place, changes = _in_any_layout(hooks.preview_install, options)
    except FAILURES as error:
        return _broken("hooks", name, place, error)
    guard = " and keep the tool guard" if options.root else ""
    return Step("hooks", name, place, f"{'update' if connected else 'add'} the hooks{guard}" if changes else "",
                NEW_LAYOUT if options.reformat and changes else "", run=lambda: hooks.run_install(options))


def _journal():
    if journal.enabled():
        return Step("journal", "-", journal.folder())
    return Step("journal", "-", journal.folder(), f"note each turn: time, branch, folder and up to {journal.EXCERPT} characters of the "
                "request and the reply", run=lambda: journal.start() or 0)


def _connecting(args, names, root):
    configured = common.providers()
    if root is not None:
        yield from (_skills(root, name, configured[name]) for name in names if _supports(name, configured)[0])
        if not args.no_rules:
            yield from _rules(root, configured, names)
    if not args.no_mcp:
        yield from (_server(name, args) for name in names if _supports(name, configured)[2])
    if root is not None and not args.no_hooks:
        yield from (_hooks(name, args) for name in names if name in hook_clients.CLIENTS)
    if args.journal:
        yield _journal()


# ---- The steps that disconnect. A client that is gone or turned off since still counts, because its files are still there ----

def _unhook(name):
    options, place = _hook_options(name, "remove"), hooks.client_path(name)
    try:
        place, changes = _in_any_layout(hooks.preview_remove, options)
    except FAILURES as error:
        return _broken("hooks", name, place, error)
    return Step("hooks", name, place, "remove the hooks of Wayslate" if changes else "",
                NEW_LAYOUT if options.reformat and changes else "", run=lambda: hooks.run_remove(options))


def _unserve(name):
    label, place = hook_clients.mcp_name(name), hook_clients.mcp_target(name)["path"]
    try:
        entry = mcp_install.installed_entry(name)
    except FAILURES as error:
        return _broken("mcp", name, place, error)
    return Step("mcp", name, place, "remove the entry of the server" if entry is not None else "",
                run=lambda: mcp_install.install_mcp_client(label, uninstall=True) and 0)


def _uncopy(root, name, record, selected):
    leaving = [owner for owner in record["owners"] if selected is None or owner in selected]
    staying = [owner for owner in record["owners"] if owner not in leaving]

    def run():
        with common.locked(root / ".wayslate-state" / "home.lock"):
            return rule_blocks.unsync(root, set(leaving))
    change = f"keep your rules for {', '.join(staying)}" if staying else "remove your rules"
    return Step("rules", ", ".join(leaving), name, change if leaving else "", run=run)


def _unlink(root, name):
    def run():
        with common.locked(root / ".wayslate-state" / "home.lock"):
            return sync.unsync(root, name)
    count = Counter(entry.parent for _, entry in sync.linked_entries(root, name, say=lambda text: None))
    return [Step("skills", name, folder, f"remove {number} skills of Wayslate", run=run) for folder, number in count.items()]


def _disconnecting(args, root):
    names = None if args.all else _choose(args)
    if not args.no_hooks:
        yield from (_unhook(name) for name in hook_clients.CLIENTS if names is None or name in names)
    if not args.no_mcp:
        yield from (_unserve(name) for name in hook_clients.MCP
                    if name not in hook_clients.SHARED_MCP and (names is None or name in names))
    if not args.no_rules:
        yield from (_uncopy(root, name, record, names) for name, record in rule_blocks.load_receipt(root).items())
    for name in {**common.providers(), **common.disabled_providers()}:
        if names is None or name in names:
            yield from _unlink(root, name)


# ---- What the person sees ----

def _short(place):
    """A path as people write it, below ~ when it is in their own folder."""
    text, account = str(place), str(Path.home())
    return "~" + text[len(account):] if text.startswith(account + os.sep) else text


def _table(head, rows):
    rows = [head, *([str(cell) for cell in row] for row in rows)]
    widths = [max(len(row[column]) for row in rows) for column in range(len(head))]
    for row in rows:
        print("  " + "  ".join(cell.ljust(width) for cell, width in zip(row, widths)).rstrip())


def _discover(names, configured):
    """List the clients and what each one can get."""
    print("AI clients on this computer" if names else "No AI client was found on this computer. Name one with --client.")
    if not names:
        return
    rows = []
    for name in names:
        if common.provider_disabled(name):
            rows.append((name, "off", "off", "off", "off"))
        else:
            rows.append((name, *("yes" if has else "-" for has in _supports(name, configured))))
    _table(("client", "skills", "rules", "mcp", "hooks"), rows)
    if any("off" in row for row in rows):
        print("  off: turned off in config/providers.toml, so it is left alone")


def _preview(steps, in_session):
    """One table of what changes. Then what is fine already, and what cannot be done."""
    changes = [step for step in steps if step.change]
    if changes:
        print("\nWhat changes")
        _table(("step", "client", "change", "file"), [
            (step.kind, step.client, step.change + (f" ({step.note})" if step.note else ""), _short(step.place)) for step in changes])
    if in_session and any(step.kind == "hooks" for step in changes):
        print("  This is an agent session, so the hooks wait for you: run this command from your own terminal.")
    done = [step for step in steps if not step.change and not step.problem]
    if done:
        print("\nNo change")
        for step in done:
            print(f"  {step.kind} {step.client}{f': {step.note}' if step.note else ''}")
    stopped = [step for step in steps if step.problem]
    if stopped:
        print("\nCannot be done here")
        for step in stopped:
            print(f"  {step.kind} {step.client}: {step.problem}{f' ({_short(step.place)})' if step.failed else ''}")
    return changes


def _confirm(args, count):
    if args.yes:
        return True
    if not sys.stdin.isatty():
        raise ValueError("no terminal to confirm in. Show the person this preview, and pass --yes once they agree")
    try:
        answer = input(f"\nMake {'this change' if count == 1 else f'these {count} changes'}? Type yes to continue: ")
    except EOFError:
        answer = ""
    if answer.strip().lower() in ("y", "yes"):
        return True
    print("aborted: nothing changed", file=sys.stderr)
    return False


def _perform(steps, in_session):
    """Run each step on its own, so that one that fails stops no other. Return how many failed."""
    print("\nResult")
    failed, told = 0, []
    for step in steps:
        out, err = io.StringIO(), io.StringIO()
        if in_session and step.kind == "hooks":
            print(f"  {step.kind} {step.client}: {IN_SESSION}")
            continue
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = step.run()
            reason = "see below" if code else ""
        except FAILURES as error:
            reason = str(error) or type(error).__name__
        failed += bool(reason)
        print(f"  {step.kind} {step.client}: {f'not changed: {reason}' if reason else 'done'}")
        told += [line for line in err.getvalue().splitlines() if line.strip() and line not in told]
    for line in told:
        print(line, file=sys.stderr)
    return failed


def _health(root):
    """What `doctor --home` says, in one line, with the first problems."""
    found = [item for item in diagnose_home(root) if item["severity"] in ("ERROR", "WARN")]
    errors = sum(item["severity"] == "ERROR" for item in found)
    print(f"\nHealth of your Wayslate home: {errors} errors, {len(found) - errors} warnings"
          + (". All of them: wayslate doctor --home" if found else ""))
    for item in sorted(found, key=lambda item: item["severity"])[:3]:
        print(f"  {item['severity']} {item['path']}: {item['message']}")


# ---- Status ----

def _server_state(name):
    entry = mcp_install.installed_entry(name)
    if entry is None:
        return "none"
    return client_config.address(entry) or ("local" if mcp_install.entry_starts(entry) else "program missing")


def _state(find, *values):
    """One cell of the table. A file that cannot be read does not hide the others."""
    try:
        return find(*values)
    except FAILURES:
        return "unreadable"


def _status(args):
    """Say what is connected. It reads the files and changes nothing."""
    root, configured, names = common.home(), common.providers(), _choose(args)
    active = sum((path / "SKILL.md").is_file() for path in (root / "skills").glob("*"))

    def skills(name):
        waiting = []
        sync.refresh(root, name, dry_run=True, say=lambda text, file=None: waiting.append(text))
        return f"{max(active - len(waiting), 0)} of {active}"

    rules = {}
    with contextlib.suppress(*FAILURES), contextlib.redirect_stderr(io.StringIO()):
        recorded = rule_blocks.load_receipt(root)
        for clients, path, writes, problem in rule_blocks.preview(root, configured, set(names)):
            state = "not written" if problem else "current" if not writes else "outdated" if str(path) in recorded else "none"
            rules |= dict.fromkeys(clients, state)
    rows = []
    for name in names:
        if common.provider_disabled(name):
            rows.append((name, "off", "off", "off", "off"))
            continue
        has = _supports(name, configured)
        rows.append((name, _state(skills, name) if has[0] else "-", rules.get(name, "unreadable") if has[1] else "-",
                     _state(_server_state, name) if has[2] else "-",
                     _state(lambda: hooks.status(name, hooks.client_path(name))["state"]) if has[3] else "-"))
    if rows:
        _table(("client", "skills", "rules", "mcp", "hooks"), rows)
    else:
        print("No AI client was found on this computer.")
    print(f"journal: {'on' if journal.enabled() else 'off'}\nhome: {root}{'' if root.is_dir() else ' (missing)'}")
    return 0


# ---- The command ----

def _refuse_unused(args, reject):
    """Refuse a flag that would be ignored."""
    connecting = {"--url": args.url, "--token-env": args.token_env, "--portable": args.portable, "--journal": args.journal}
    changing = {"--yes": args.yes, "--dry-run": args.dry_run, "--no-hooks": args.no_hooks, "--no-mcp": args.no_mcp,
                "--no-rules": args.no_rules}
    for mode, chosen, unused in (("--status", args.status, {**connecting, **changing}), ("--disconnect", args.disconnect, connecting)):
        for flag, value in unused.items():
            if chosen and value:
                reject(f"{flag} does not go with {mode}" + (". The notes stay until `wayslate journal off`" if flag == "--journal" else ""))
    if not (args.all or args.client):  # where nobody is asked, or something is taken away, the choice has to be a clear one
        for flag, value in (("--disconnect", args.disconnect), ("--yes", args.yes)):
            if value:
                reject(f"{flag} needs --all, or --client NAME")
    if args.token_env and args.url is None:
        reject("--token-env goes with --url")
    if args.url is not None and args.no_mcp:
        reject("--url is the address of the MCP server, so it does not go with --no-mcp")


def _home_for(args):
    """The home whose skills, rules and hooks go to the clients. A computer that only calls a server elsewhere needs none."""
    try:
        common.require_home()
        return common.home()
    except ValueError:
        if args.url is None:
            raise
        print("There is no Wayslate home on this computer, so only the MCP server is connected.\n")
        return None


def _prepare(args, reject):
    """Check the address and the archive before anything else, and put both in their final form."""
    if args.url is not None:
        try:
            args.url = mcp_install.check_remote(args.url, args.token_env)
        except ValueError as error:
            reject(str(error))
    if args.portable:
        args.portable = hooks.archive_path(args.portable)


def run(args, parser):
    _refuse_unused(args, parser.error)
    if args.status:
        return _status(args)
    _prepare(args, parser.error)
    in_session = agent_guard.in_agent_session()
    if args.disconnect:
        root = common.home()
        steps = list(_disconnecting(args, root))
        steps = [step for step in steps if step.change or step.problem]
    else:
        root, names, configured = _home_for(args), _choose(args), common.providers()
        _discover(names, configured)
        steps = list(_connecting(args, [name for name in names if not common.provider_disabled(name)], root))
    changes = _preview(steps, in_session)
    broken = sum(step.failed for step in steps)
    for command in hooks.hooked_elsewhere() if args.disconnect and not args.no_hooks else ():
        print(f"\nAnother file keeps its hooks, because people can share it. Remove them with: {command}")
    if not changes:
        print("\nNothing to disconnect." if args.disconnect else "\nNothing to change." if steps else "\nThere is no client to connect.")
        return 1 if (broken or not steps and not args.disconnect) and not args.dry_run else 0
    if args.url is not None:
        print("".join(f"\n{note}" for note in mcp_install.remote_notes(args.url, args.token_env)))
    elif not args.disconnect and common.home() != common.default_home() and any(step.kind == "mcp" for step in steps):
        print(f"\nnote: a client starts the MCP server with its own WAYSLATE_HOME. Set it to {common.home()} where the client "
              "starts, or the server reads ~/.wayslate")
    if args.dry_run:
        print("\nThis was a preview. Nothing was changed.")
        return 0
    if not _confirm(args, len(changes)):
        return 2
    failed = _perform(changes, in_session)
    if root is not None and root.is_dir():
        _health(root)
    if not args.disconnect:
        print("Restart your AI clients. One that asks whether to trust a new hook needs your yes there.\n"
              "See it later: wayslate connect --status. Undo it: wayslate connect --all --disconnect")
    return 1 if failed or broken else 0


def register(commands):
    parser = commands.add_parser("connect", help="connect your AI clients in one step: skills, rules, MCP server and hooks")
    chosen = parser.add_mutually_exclusive_group()
    chosen.add_argument("--all", action="store_true", help="every client on this computer, except those that config/providers.toml "
                                                           "turns off (the default, unless you pass --yes or --disconnect)")
    chosen.add_argument("--client", action="append", metavar="NAME", help="only this client, by any of its names (repeatable)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--status", action="store_true", help="say what is connected, and change nothing")
    mode.add_argument("--disconnect", action="store_true", help="take the hooks, the MCP server, the rules and the skills out again")
    parser.add_argument("--dry-run", action="store_true", help="show every file that would change, and write nothing")
    parser.add_argument("--yes", action="store_true", help="the person already agreed to the preview")
    parser.add_argument("--portable", metavar="PATH", help="start Wayslate from this wayslate.pyz, in the hooks and in the MCP server")
    parser.add_argument("--url", help="use the MCP server that already runs at this http(s) address, instead of one on this computer")
    parser.add_argument("--token-env", metavar="VAR", help="with --url: the environment variable from which the client reads the token")
    parser.add_argument("--no-hooks", action="store_true", help="leave the hooks alone")
    parser.add_argument("--no-mcp", action="store_true", help="leave the MCP server alone")
    parser.add_argument("--no-rules", action="store_true", help="leave the global rules files alone")
    parser.add_argument("--journal", action="store_true", help="also turn the work journal on. The preview says what it keeps")
    parser.set_defaults(run=lambda args: run(args, parser))
