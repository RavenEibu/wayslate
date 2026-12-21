# Protected products

Opt in per repository with a trusted adapter. Keep the agent read-only at the
OS boundary. Only a trusted broker can perform edits or Git operations. Keep
its executable, hook configuration and private state outside the agent's
write access. A terminal check alone cannot authenticate a human. Local Git
hooks can be bypassed. Do not grant a shell unrestricted write access.

In a trusted terminal set WAYSLATE_PRODUCT_ROOT to an existing repository root
and WAYSLATE_GATE_STATE to a dedicated operator-only directory outside it.
For a single edit, review the exact paths and run:

    wayslate gate approve --root "$WAYSLATE_PRODUCT_ROOT" --state "$WAYSLATE_GATE_STATE" edit notes.md

Type the branch and operation at separate prompts. The adapter must invoke
hooks/before-edit with the exact file arguments immediately before one matching
write, require exit zero, prevent path substitution and reject unknown tools,
shell writes, directory operations and policy edits. Reads need no approval.

Integrate commit-msg and pre-push into existing trusted Git hook chains without
overwriting hooks. For commit, stage and review the diff, then approve commit
instead of edit (omit paths). The hook checks attribution footers conservatively:
co-author and assisted-by trailers, "Generated with/by" lines, and lines that
begin with emoji, quote marks, list markers or links before that wording. It
consumes approval for the staged tree.
For push, review the remote URL and exact Git pre-push input lines in a file.
Approve push with --destination URL --updates FILE. Git supplies identical bytes
to the hook. Never embed credentials in URLs. The Git hooks alone consume commit
and push approvals. Do not consume them again at the tool layer.

Receipts expire after five minutes. Each is scoped to root, branch, HEAD,
operation and payload. Failure after consumption requires a new approval.
Detached and unborn branches fail closed. Keep spent receipts private.
