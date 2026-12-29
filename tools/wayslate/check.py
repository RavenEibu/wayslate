"""Unified read-only repository check: routing, lint, doctor, and manifest gate.

Security invariant: never execute scripts or code from the target repository.
Always run Wayslate's own bundled validators against the target directory.
"""
import json
import subprocess
import sys
from pathlib import Path

from .common import (_archive, home, is_portable, kit_root, missing_companion, own_workspace, tools_dir,
                     warn_missing_companion, workspace_root)
from .standing_rules import nearest_workspace


def register(commands):
    p = commands.add_parser("check", help="run read-only repository checks (routing, lint, doctor, manifest)")
    p.add_argument("repo", nargs="?", type=Path, default=Path.cwd(), help="repository root to check")
    p.add_argument("--check-updates", action="store_true", help="also check upstream Wayslate over HTTPS for newer releases (non-blocking)")
    p.add_argument("--json", action="store_true", help="emit JSON report")
    p.set_defaults(run=run)


def _run_tool(script, argv, cwd):
    archive = _archive()
    if not archive and (not script.is_file() or script.is_symlink()):
        return {"script": script.name, "exit_code": 1, "ok": False,
                "stdout": "", "stderr": "missing bundled validator"}
    # Isolated Python excludes the target directory and inherited PYTHONPATH. It also ignores PYTHONUTF8,
    # so a file name outside the legacy Windows code page would stop the validator without `-X utf8`.
    runner = ("import runpy,sys; sys.path[:0]=sys.argv[1:3]; del sys.argv[1:3]; "
              "runpy.run_module(sys.argv.pop(1),run_name='__main__',alter_sys=True)")
    proc = subprocess.run([sys.executable, "-I", "-X", "utf8", "-B", "-c", runner,
                           str(archive or script.parent), str(archive or Path(__file__).resolve().parents[1]),
                           script.stem, *argv],
                          cwd=str(cwd), capture_output=True, encoding="utf-8", errors="replace")
    return {
        "script": script.name,
        "exit_code": proc.returncode,
        "ok": proc.returncode == 0,
        "stdout": proc.stdout.strip(),
        "stderr": proc.stderr.strip(),
    }


def _emptied(repo):
    """Whether the CONTEXT.toml of a workspace lost its content.

    A folder with AI_BOOTSTRAP.md can do without the file, or use it only for settings. A blank one is neither.
    """
    try:
        blank = not (repo / "CONTEXT.toml").read_bytes().removeprefix(b"\xef\xbb\xbf").strip()
    except OSError:  # own_workspace() already counts a file that cannot be read as a workspace
        return False
    return blank and (repo / "AI_BOOTSTRAP.md").is_file()


def _next_step(repo):
    """What to do in a folder that has no context. A clone of the code alone is the usual reason."""
    companion = repo.parent / f"{repo.name}-context"
    if (companion / "CONTEXT.toml").is_file():
        return f"No Wayslate context is connected to this folder yet. {companion.name} is next to it: run `wayslate start .`"
    return (f"Wayslate is not set up in {repo.name}, so only general checks ran. Set it up with `wayslate start .` in that "
            f"folder (an assistant runs `wayslate start . --questions` first). If its context is in another repository, clone that one first, next to this folder, as {companion.name}")


def run(args, out=None, err=None):
    err = sys.stderr if err is None else err
    repo = workspace_root(args.repo)
    if not repo.is_dir():
        raise ValueError(f"repository is not a directory: {repo}")
    warn_missing_companion(args.repo, err)
    around = None
    if repo != home() and not own_workspace(repo) and not any(
            (repo / name).is_file() for name in ("AI_BOOTSTRAP.md", "MANIFEST.toml")):
        found = nearest_workspace(repo)  # `rules` climbs from a subfolder in the same way
        around = found if found != repo else None
        repo = found or repo
    bundled_tools = tools_dir()
    checks = []
    if (repo / "MANIFEST.toml").is_file():
        checks.append(_run_tool(bundled_tools / "manifest_check.py", ["--root", str(repo)], repo))
    names = {p.name for p in repo.iterdir()}
    emptied = _emptied(repo)
    registered = emptied or own_workspace(repo)
    if registered:
        checks.append(_run_tool(bundled_tools / "route_context.py", ["--root", str(repo), "--check"], repo))
    if registered or is_portable(repo):
        profile = [] if registered else ["--profile", "portable-5file"]
        checks.append(_run_tool(bundled_tools / "context_lint.py", ["--root", str(repo), *profile], repo))
    checks.append(_run_tool(bundled_tools / "context_doctor.py", [str(repo), "--json"], repo))

    all_ok = all(item["ok"] for item in checks)
    update_info = None
    try:
        td = str(bundled_tools)
        if td not in sys.path:
            sys.path.insert(0, td)
        import rollout_upgrade  # noqa: PLC0415

        update_info = rollout_upgrade.check_workspace_update(
            repo,
            kit_root=kit_root(),
            online=bool(getattr(args, "check_updates", False)),
        )
    except Exception:
        update_info = None

    report = {"repo": str(repo), "status": "PASS" if all_ok else "FAIL", "checks": checks}
    if all_ok and repo != home() and not registered and not names & {"AI_BOOTSTRAP.md", "MANIFEST.toml"}:
        # A PASS would vouch for rules and notes that nobody looked at.
        report["status"] = "NO_CONTEXT"
        if not missing_companion(args.repo):  # that warning has its own next step
            report["next"] = _next_step(repo)
    if emptied:
        report["next"] = ("CONTEXT.toml is empty, so nothing says which projects are here. Restore it from Git, or run "
                          f"`wayslate start .` in {repo.name} to write a new one")
    if update_info and update_info.get("status") != "NO_FRAMEWORK_LOCK":
        report["update"] = update_info
    if args.json:
        print(json.dumps(report, indent=2), file=out)
    else:
        print(f"WAYSLATE_CHECK={report['status']} ({len(checks)} checks)", file=out)
        if around:
            print(f"This folder belongs to the workspace {repo}, so that is what was checked"
                  if report["status"] != "NO_CONTEXT" else f"Checked {repo}, the folder around this one that has settings", file=out)
        for item in checks:
            mark = "OK" if item["ok"] else "FAIL"
            print(f"- {item['script']}: {mark} (exit {item['exit_code']})", file=out)
            output = item["stdout"]
            if not all_ok and item["script"] == "context_doctor.py":
                try:
                    for finding in json.loads(output)["findings"]:
                        print("  {severity} {id} {path}: {message} ({evidence})".format(**finding), file=out)
                    output = ""
                except (ValueError, KeyError, TypeError):
                    pass
            for line in output.splitlines():
                if not item["ok"] or line.startswith(("WARN ", "ERROR")):
                    print(f"  {line}", file=out)
            if not all_ok and item["stderr"]:
                print(item["stderr"], file=err)
        if "next" in report:
            print(report["next"], file=out)
        if update_info and update_info.get("update_available"):
            print(f"NOTE: {update_info['notice']}", file=out)
        if update_info and update_info.get("warning"):
            print(f"warning: {update_info['warning']}", file=err)
    return 0 if all_ok else 1
