"""The invariant floor: the smallest text that must survive compaction, truncation, and small context windows.

Every surface that hands rules to a model should start with this text, so the wording lives here once.
Core rules are always present. People can opt out of single automatic triggers, never of the rules.
"""
import sys
import tomllib
from functools import lru_cache
from itertools import combinations
from pathlib import Path

from .common import home

MAX_BYTES = 1_200
LITE_MAX_BYTES = 1_000  # the whole AI_BOOTSTRAP.md of a Lite workspace, not only the floor
PROFILES = ("full", "lite")
TRIGGERS_HEADING = "## Automatic triggers"
CONFIG_FILE = "config/autonomy.toml"

# One line per rule in core/CORE_RULES.md, with the same numbers.
CORE_RULES = (
    "Use the human's language and plain words.",
    "Route first. Load the least context that answers.",
    "Start READ_ONLY. EVIDENCE != AUTHORIZATION.",
    "Verify facts and plan before changing state.",
    "Update CONTEXT on material turns, not on Q&A.",
    "Draft lessons. Check existing rules first.",
    "Keep secrets and private data out.",
    "Check and read back before claiming success.",
    "Lowest sufficient model. Ask before escalating.",
)

# (what happened, skills to run), in the order they usually come up.
TRIGGERS = (
    ("user corrects you", ("epistemic-reconcile", "learn")),
    ("procedure repeats or skill misfires", ("skill-forge",)),
    ("5+ inbox lessons", ("improve",)),
    ("mistake repeats", ("agent-retro",)),
    ("risky edit", ("plan-change",)),
    ("a person or agent finishes a piece of work, or before commit", ("review-change",)),
    ("before sharing", ("privacy-gate",)),
    ("bug", ("diagnose",)),
    ("blocked", ("unblock-handoff",)),
    ("compaction or agent switch", ("handoff",)),
    ("readiness check", ("audit",)),
)
SKILLS = tuple(skill for _, skills in TRIGGERS for skill in skills)
# `[learning] auto_triggers` switches these together. The others protect the work itself.
LEARNING = frozenset({"epistemic-reconcile", "learn", "skill-forge", "improve", "agent-retro"})
# A Lite workspace names only these. The other skills still work when the user asks for them.
LITE_SKILLS = ("epistemic-reconcile", "learn", "skill-forge", "plan-change", "diagnose", "handoff")
BOUNDARY = "Drafts are automatic. Changing rules, skills or shared files needs a human yes."
LITE_BOUNDARY = "Changing rules, skills or shared files needs a human yes."
LITE_TITLE = "# Wayslate Lite"
# Small models fill a gap with a likely number, so Lite says this one outright, next to the rules.
LITE_GUARD = "Never invent missing values."


def seen_once(state="CONTEXT", profile="full"):
    """Chats do not share memory, so the first sighting has to be written down to count to two."""
    if profile == "lite":
        # The trigger line for `skill-forge` already covers the second time.
        return f"Write `Seen once: <name>` in {state} only for repeatable multi-step procedures."
    return (f"Seen once: record a new multi-step procedure as `Seen once: <name>` in {state}. "
            "When it returns in any chat, offer `skill-forge`.")


def _names(value, label):
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ValueError(f"{label} must be an array of skill names")
    names = {item.strip().strip("`/").lower() for item in value}
    unknown = sorted(names - set(SKILLS))
    if unknown:
        print(f"warning: {label} names no automatic trigger: {', '.join(unknown)}. Known: {', '.join(SKILLS)}",
              file=sys.stderr)
    return names & set(SKILLS)


def _opt_outs(path):
    """Read one configuration file. A broken file keeps every trigger on instead of stopping the work."""
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8-sig"))
        disabled = set()
        for table, prefix in ((data, ""), (data.get("autonomy", {}), "[autonomy] ")):
            if not isinstance(table, dict):
                raise ValueError("[autonomy] must be a table")
            if "disabled_triggers" in table:
                disabled |= _names(table["disabled_triggers"], f"{prefix}disabled_triggers")
        learning = data.get("learning", {})
        if not isinstance(learning, dict):
            raise ValueError("[learning] must be a table")
        chosen = learning.get("auto_triggers", True)
        if chosen is False:
            disabled |= LEARNING
        elif chosen is not True:
            disabled |= LEARNING - _names(chosen, "[learning] auto_triggers")
        return disabled
    except FileNotFoundError:
        return set()
    except (OSError, ValueError) as error:
        print(f"warning: {path} was ignored, so its triggers stay on ({error})", file=sys.stderr)
        return set()


def disabled_triggers(workspace=None, root=None):
    """Return the triggers switched off in the Wayslate home or in the workspace's CONTEXT.toml."""
    disabled = _opt_outs((root or home()) / CONFIG_FILE)
    if workspace is not None:
        disabled |= _opt_outs(Path(workspace) / "CONTEXT.toml")
    return frozenset(disabled)


def trigger_lines(disabled=(), profile="full"):
    lines = []
    for condition, skills in TRIGGERS:
        active = [f"`{skill}`" for skill in skills
                  if skill not in disabled and (profile == "full" or skill in LITE_SKILLS)]
        if active:
            lines.append(f"- {condition}: {', '.join(active)}")
    off = [skill for skill in SKILLS if skill in disabled]
    if off:
        # Clients also load skill descriptions, so leaving a line out would not be enough.
        label = "off" if profile == "lite" else "off, run only on request"
        lines.append(f"- {label}: {', '.join(off)}")
    return lines


def render(workspace=None, *, root=None, disabled=None, profile="full"):
    """Return the floor for this user and workspace, the same on every call.

    Both profiles carry every core rule and the approval boundary. Full stays within MAX_BYTES. Lite lists fewer
    triggers and shorter labels, so that the whole bootstrap around it fits LITE_MAX_BYTES with any opt-outs.
    """
    if profile not in PROFILES:
        raise ValueError(f"unknown profile {profile!r}: use {' or '.join(PROFILES)}")
    if disabled is None:
        disabled = disabled_triggers(workspace, root)
    heading = "## Core rules" if profile == "lite" else "## Core rules (`CORE_RULES` #1-#9, never drop)"
    rules = [f"{number}. {rule}" for number, rule in enumerate(CORE_RULES, 1)]
    if profile == "lite":
        rules.append(LITE_GUARD)
    counter = [] if "skill-forge" in disabled else [seen_once(profile=profile)]
    return "\n".join([heading, *rules,
                      TRIGGERS_HEADING, *trigger_lines(disabled, profile), *counter,
                      LITE_BOUNDARY if profile == "lite" else BOUNDARY]) + "\n"


def lite_bootstrap(state="CONTEXT.md", rules="RULES.md", *, disabled=()):
    """Return the whole AI_BOOTSTRAP.md of a Lite workspace, at most LITE_MAX_BYTES long.

    A Lite workspace has one owner, so that person's opt-outs are applied here instead of explained. The files to
    read come first, on their own line and in order: small models stop at this file when it does not say so.
    """
    return (f"{LITE_TITLE}\nFIRST read `{rules}`, then `{state}`.\nMODE = READ_ONLY. Routes: `CONTEXT.toml`.\n"
            + render(disabled=disabled, profile="lite"))


@lru_cache(maxsize=8)
def generated_lite_lines(state, rules):
    """Every line that Wayslate can have written in a Lite bootstrap, with any opt-outs, now or in a past release."""
    lines = {f"MODE = READ_ONLY. Read `{rules}`, `{state}`. Routes: `CONTEXT.toml`.", "## Core rules (never drop)",
             "New procedure: write `Seen once: <name>` in CONTEXT. If it returns, offer `skill-forge`."}  # to 0.22.0
    for count in range(len(SKILLS) + 1):
        for disabled in combinations(SKILLS, count):
            lines.update(lite_bootstrap(state, rules, disabled=disabled).splitlines())
    lines.update([line.replace("- off: ", "- off unless asked: ", 1) for line in lines])  # to 0.22.0
    return frozenset(lines)


def split_lite_bootstrap(text, state="CONTEXT.md", rules="RULES.md"):
    """Separate the lines Wayslate wrote from the lines a person added, or return None for any other file."""
    lines = [line.rstrip() for line in text.splitlines()]
    if not lines or lines[0] != LITE_TITLE:
        return None
    known = generated_lite_lines(state, rules)
    return [line for line in lines if line in known], "\n".join(line for line in lines if line not in known).strip("\n")


def bootstrap_section(state="context.md"):
    """Return the section for a project's AI_BOOTSTRAP.md.

    That file is shared, so it lists every trigger and points to the opt-out instead of applying one person's.
    """
    return (f"{TRIGGERS_HEADING}\n\n"
            "Run these skills without being asked, except the ones switched off in `CONTEXT.toml` or "
            "`$WAYSLATE_HOME/config/autonomy.toml`. There, `[autonomy] disabled_triggers` switches off single skills, and "
            f"`[learning] auto_triggers = false` switches off {', '.join(f'`{name}`' for name in SKILLS if name in LEARNING)}."
            "\n\n" + "\n".join(trigger_lines())
            + f"\n\n{seen_once(f'`{state}`')} Skip this when `skill-forge` is off.\n\n{BOUNDARY}\n")
