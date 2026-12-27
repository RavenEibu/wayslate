"""CLI adapter for rolling out Wayslate releases to registered consumer repositories."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import rollout_upgrade

from .common import kit_root


def register(commands):
    p = commands.add_parser(
        "rollout",
        help="propagate a Wayslate release to registered consumer repositories or check a workspace for updates",
    )
    action = p.add_mutually_exclusive_group()
    action.add_argument("--audit-release", type=Path, metavar="DIR", help="check version declarations and changelog in a checkout offline")
    action.add_argument("--registry", type=Path, help="adoption registry JSON path")
    action.add_argument("--check-update", type=Path, nargs="?", const=Path("."), help="non-blocking passive update check on a single workspace")
    p.add_argument("--online", action="store_true", help="with --check-update, also query upstream Wayslate over HTTPS")
    p.add_argument("--projects", type=Path, help="optional projects.toml for local checkout resolution")
    p.add_argument("--workspace-root", type=Path, help="optional root directory with local checkouts")
    p.add_argument("--target-version", help="target Wayslate version (defaults to installed kit version)")
    p.add_argument("--target-commit", help="target Wayslate commit SHA (defaults to kit HEAD)")
    p.add_argument("--changelog", type=Path, help="path to Wayslate CHANGELOG.md")
    p.add_argument("--dry-run", action="store_true", help="show rollout plan without modifying repositories")
    p.add_argument("--no-push", action="store_true", help="commit on local branches without pushing or opening PRs")
    p.add_argument("--no-clone", action="store_true", help="do not clone missing repos into temporary directories")
    p.add_argument("--update-registry", action="store_true", help="write rollout results back to the registry JSON")
    p.add_argument("--json", action="store_true", help="emit JSON report instead of Markdown")
    p.set_defaults(run=run)


def run(args):
    if args.audit_release is not None:
        from .release_policy import check_release

        report = check_release(args.audit_release.expanduser())
        if args.json:
            print(json.dumps(report, indent=2))
        elif report["ok"]:
            print(f"PASS release policy {report['version']}")
        else:
            print(*report["errors"], sep="\n")
        return 0 if report["ok"] else 1
    if args.check_update is not None:
        info = rollout_upgrade.check_workspace_update(
            args.check_update.expanduser().resolve(),
            kit_root=kit_root(),
            online=args.online,
        )
        if args.json:
            print(json.dumps(info, indent=2, ensure_ascii=False))
        elif info.get("error"):
            print(f"{info['status']}: {info['error']}")
        elif info["update_available"]:
            print(info["notice"])
        else:
            print(f"{info['status']}: {info['installed_version'] or 'none'} (latest: {info['latest_version'] or '-'})")
        if info.get("warning"):
            print(f"warning: {info['warning']}", file=sys.stderr)
        return 1 if info.get("error") or info.get("status") in ("LOCK_ERROR", "LOCK_CONFLICT") else 0
    if not args.registry:
        raise ValueError("--registry is required unless --check-update is used")
    report = rollout_upgrade.run_rollout(
        args.registry.expanduser().resolve(),
        kit_root=kit_root(),
        projects_toml=args.projects.expanduser().resolve() if args.projects else None,
        workspace_root=args.workspace_root.expanduser().resolve() if args.workspace_root else None,
        target_version=args.target_version,
        target_commit=args.target_commit,
        changelog_path=args.changelog.expanduser().resolve() if args.changelog else None,
        dry_run=args.dry_run,
        no_push=args.no_push,
        no_clone=args.no_clone,
        update_registry=args.update_registry,
    )
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(rollout_upgrade.format_markdown_report(report), end="")
    return 1 if rollout_upgrade.has_failures(report) else 0
