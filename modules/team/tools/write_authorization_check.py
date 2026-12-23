#!/usr/bin/env python3
"""Evaluate a bounded repository write intent against a human approval record."""

import hashlib
from pathlib import Path

from single_checkout import require_single_checkout
from team_common import (argument_parser, load_config, local_path, read_json, report, under,
                         valid_path)


def evaluate_intent(root, config, raw, approval=None):
    intent = read_json(raw)
    digest = hashlib.sha256(raw).hexdigest()
    if (not isinstance(intent, dict) or type(intent.get("schema")) is not int or intent["schema"] != 1
            or intent.get("mode") not in ("apply", "draft")
            or not isinstance(intent.get("purpose"), str) or not intent["purpose"].strip()
            or not isinstance(intent.get("operations"), list) or not intent["operations"]):
        return {"decision": "DENY", "reason": "Provide a valid intent, purpose and nonempty operation list."}
    approved = (
        isinstance(approval, dict) and approval.get("intent_sha256") == digest
        and isinstance(approval.get("reviewer"), str) and bool(approval["reviewer"].strip())
        and approval.get("kind") in ("write", "governance")
    )

    def own_task(operation):
        """Keeping your own task current needs no approval; removing anything still does."""
        return (operation.get("action") != "delete"
                and any(under(operation["target"], path) for path in config.own_task_paths))

    def classify(operation):
        target = operation["target"]
        if any(under(target, path) or under(path, target) for path in config.governance_paths):
            return "governance"
        return "own-task" if own_task(operation) else "write"

    def check(operation):
        if not isinstance(operation, dict) or operation.get("action") not in ("create", "update", "delete"):
            return "Specify a supported file action."
        target = operation.get("target")
        if not valid_path(target):
            return "Target must be a literal repository-relative path."
        if any(under(target, path) or under(path, target) for path in config.protected_paths):
            return "Target overlaps a protected path."
        try:
            path = local_path(root, target)
        except ValueError as exc:
            return str(exc)
        if path.exists() and not path.is_file():
            return "Target must be a regular file."
        if intent["mode"] == "draft":
            return "Draft mode does not authorize a durable write."
        if any(under(target, path) or under(path, target) for path in config.governance_paths):
            if approved and approval["kind"] == "governance" and approval["reviewer"] in config.reviewers:
                return None
            return "Target requires a designated reviewer's governance approval for this intent."
        if not any(under(target, path) for path in config.writable_paths):
            return "Target is outside the configured write scope."
        if own_task(operation):
            return None
        if not approved:
            return "Provide human approval for the exact intent bytes."
        return None

    results = []
    for index, operation in enumerate(intent["operations"]):
        reason = check(operation)
        kind = classify(operation) if isinstance(operation, dict) and valid_path(operation.get("target")) else None
        allowed_text = ("Maintaining your own task needs no approval." if kind == "own-task" and not approved
                        else "The approved intent covers this file operation.")
        results.append({"operation": index + 1, "decision": "DENY" if reason else "ALLOW", "class": kind,
                        "reason": reason or allowed_text})
    return {"decision": "DENY" if any(item["decision"] == "DENY" for item in results) else "ALLOW",
            "intent_sha256": digest, "operations": results}


def main():
    parser = argument_parser(__doc__)
    parser.add_argument("intent", type=Path)
    parser.add_argument("--approval", type=Path)
    args = parser.parse_args()

    def run():
        root = args.root.resolve()
        require_single_checkout(root)
        config = load_config(root, args.config)
        approval = read_json(args.approval.read_bytes()) if args.approval else None
        return evaluate_intent(root, config, args.intent.read_bytes(), approval)

    return report(run)


if __name__ == "__main__":
    raise SystemExit(main())
