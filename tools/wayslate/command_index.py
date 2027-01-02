"""Index of everyday needs and the documented command that serves each, used by route and by rule cards.

Plain data on purpose: it works from wayslate.pyz without unpacking anything, and a test checks that every
command listed here exists and is documented, so the index cannot drift from the real CLI.
"""
import sys

from .common import tools_dir

# (phrases that mention the need, the documented command, why it helps)
NEEDS = (
    (("start", "set up", "new project", "begin", "first time"),
     "wayslate start", "guided setup of a workspace for a new project"),
    (("check", "is everything ok", "health", "validate workspace", "readiness"),
     "wayslate check", "read-only checks of routing, lint, doctor and manifest"),
    (("doctor", "diagnose", "what is wrong", "broken", "not working"),
     "wayslate doctor", "diagnose a workspace or your Wayslate home without changing anything"),
    (("learn", "remember this", "save a lesson", "record a lesson"),
     "wayslate learn SLUG --message TEXT", "capture one lesson for later review"),
    (("review lessons", "pending lessons", "triage"),
     "wayslate review list", "list captured lessons waiting for a decision"),
    (("was cut off", "was interrupted", "unfinished work", "crashed halfway"),
     "wayslate journal", "show the last turns noted on this computer, if you turned the journal on"),
    (("list rules", "show rules", "what are my rules", "standing rules"),
     "wayslate rules list", "print project, personal and core rules"),
    (("add a rule", "new rule", "save a rule"),
     "wayslate rules add RULE --global", "save one rule you approved"),
    (("remove a rule", "retire a rule", "delete a rule", "forget a rule"),
     "wayslate rules remove RULE --global", "retire one rule, also in the copies that clients read"),
    (("paste my rules", "export my rules", "rules for a chat", "custom instructions", "system prompt"),
     "wayslate rules export", "print your rules as one text, for a chat or a local model"),
    (("old copy", "old rules", "copies of my rules", "outdated rules"),
     "wayslate rules copies", "say which copies of your rules are current"),
    (("rule cards", "rules for this request", "which rules apply"),
     "wayslate rules card --query REQUEST", "short rules that apply to a request"),
    (("reload rules", "after compaction", "rules were lost"),
     "wayslate rules reload --event compact", "print the standing rules again within a byte limit"),
    (("check a draft", "forbidden words", "review my reply"),
     "wayslate rules review-draft --file FILE", "check a draft for terms you or an audience must not see"),
    (("update", "upgrade", "newer version", "out of date"),
     "wayslate upgrade --dry-run", "preview refreshing the kit-managed files in your home"),
    (("roll out", "propagate release", "consumer repositories"),
     "wayslate rollout --check-update", "check whether a workspace is behind the latest release"),
    (("link skills", "refresh skills", "sync skills", "skills missing"),
     "wayslate sync", "refresh the skill links in each AI client"),
    (("find a skill", "list skills", "which skills"),
     "wayslate skills list", "browse the skill catalog"),
    (("search my notes", "look up", "find in my files", "build evidence"),
     "wayslate ask QUESTION", "assemble evidence for a question from your own files"),
    (("which project", "route this", "where does this belong"),
     "wayslate route --query REQUEST", "route a request to the right project"),
    (("outline a file", "read part of a long file", "slice"),
     "wayslate slice FILE", "outline or extract exact sections from a long file"),
    (("hand off", "handoff", "switch agent", "continue in another chat"),
     "wayslate handoff-check MANIFEST", "check a handoff before another agent continues"),
    (("commit message", "branch name", "commit format"),
     "wayslate gate message FILE", "check a commit message and the project's format"),
    (("approve an edit", "approval", "protected product", "read only repository"),
     "wayslate gate approve --root ROOT --state STATE edit FILE", "give one scoped, single-use approval"),
    (("rule changes", "changed rules", "pull request check", "approve rules in ci"),
     "wayslate pr-check --base origin/main", "list the changed lines of rule files for a person to approve"),
    (("connect hooks", "install hooks", "hooks for my ai", "guard my agent"),
     "wayslate hooks install --client CLIENT --dry-run", "preview adding Wayslate hooks to an AI client"),
    (("scan before commit", "scan the diff", "leak check", "forbidden terms in my commit"),
     "wayslate rules scan-output --staged", "check staged files, added lines and the message for terms you must not publish"),
    (("private methods", "my way of working", "personal methods"),
     "wayslate rules explain --project CONTEXT.toml --private FILE", "see which personal methods the project accepts"),
    (("connect my clients", "connect everything", "connect all"),
     "wayslate connect --all --dry-run", "preview connecting skills, rules, the server and hooks to every AI client"),
    (("connect to my ai", "mcp", "use wayslate in my client"),
     "wayslate mcp --install CLIENT --dry-run", "preview connecting the Wayslate server to a client"),
    (("goal", "keep going until", "done condition"),
     "wayslate goal set CONDITION --check COMMAND", "track an objective with a check that must pass"),
    (("replay", "regression", "behaviour test"),
     "wayslate replay", "run the behavioural replay fixtures"),
    (("which machine", "where am i running", "host"),
     "wayslate where", "report the configured host and peers"),
    (("language", "what language", "answer in"),
     "wayslate lang", "print a person's language preference"),
    (("quota", "rate limit", "5h window", "weekly limit", "which account", "balance agents"),
     "wayslate quota status", "inspect 5-hour and weekly quota pressure across configured provider accounts"),
)


def _router():
    folder = str(tools_dir())
    if folder not in sys.path:
        sys.path.insert(0, folder)
    import route_context
    return route_context


def commands_for(query, limit=3):
    """Return up to `limit` (command, why) pairs whose phrases appear in the request, best first."""
    router = _router()
    scored = []
    for position, (phrases, command, why) in enumerate(NEEDS):
        hits = sum(router.phrase_present(query, phrase) for phrase in phrases)
        if hits:
            scored.append((-hits, position, command, why))
    return [(command, why) for _, _, command, why in sorted(scored)[:limit]]
