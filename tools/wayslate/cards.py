"""Rule cards: a short rule shown just before an action it applies to, chosen deterministically from a data file.

A card names the phrases that bring it up. Matching folds case, accents and punctuation and needs
whole words, so "commit" does not fire on "committee". Nothing here uses a model or the network.
"""
import json
from pathlib import Path
import re
import sys
import tomllib

from .common import tools_dir

MAX_CARDS, MAX_TOPICS, MAX_TEXT, DEFAULT_BUDGET = 64, 8, 400, 1600
CARD_KEYS = {"id", "topics", "text", "always"}
PROMPT_KEYS = ("prompt", "user_prompt", "userPrompt", "lastUserInput")


def _router():
    import sys as _sys
    folder = str(tools_dir())
    if folder not in _sys.path:
        _sys.path.insert(0, folder)
    import route_context
    return route_context


def load(path):
    """Read one cards file. A missing file has no cards; a malformed one is an error."""
    try:
        data = tomllib.loads(Path(path).read_bytes().decode("utf-8-sig"))
    except FileNotFoundError:
        return []
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
        raise ValueError("Cannot read the rule cards file") from None
    cards = data.get("card", [])
    if set(data) - {"card"} or not isinstance(cards, list) or len(cards) > MAX_CARDS:
        raise ValueError("Invalid rule cards file")
    checked = []
    for card in cards:
        always = card.get("always", False) if isinstance(card, dict) else None
        topics = card.get("topics", []) if isinstance(card, dict) else None
        if (not isinstance(card, dict) or not {"id", "text"} <= set(card) or set(card) - CARD_KEYS
                or type(always) is not bool
                or not isinstance(card["id"], str) or not re.fullmatch(r"[a-z][a-z0-9-]{0,39}", card["id"])
                or not isinstance(topics, list) or len(topics) > MAX_TOPICS or (not topics and not always)
                or any(not isinstance(t, str) or not 0 < len(t.strip()) <= 40 for t in topics)
                or not isinstance(card["text"], str) or not 0 < len(card["text"].strip()) <= MAX_TEXT
                or "\n" in card["text"].strip()):
            raise ValueError("Invalid rule cards file")
        checked.append({"id": card["id"], "topics": topics, "text": card["text"].strip(), "always": always})
    return checked


def select(cards, query, budget=DEFAULT_BUDGET):
    """Return the cards whose topics appear in the request, in file order, within the byte budget."""
    router = _router()
    request = router.normalize(query)  # once: a pasted log is long, and there can be hundreds of topics
    chosen, size, seen = [], len("Rule cards for this request:\n"), set()
    for card in cards:
        topics = filter(None, map(router.normalize, card["topics"]))
        if card["id"] in seen or not any(re.search(router.phrase_pattern(topic), request) for topic in topics):
            continue
        seen.add(card["id"])
        line = f"- [{card['id']}] {card['text']}\n"
        if size + len(line.encode("utf-8")) > budget:
            break
        chosen.append(card)
        size += len(line.encode("utf-8"))
    return chosen


def always_text(path, limit=600):
    """The cards marked `always`, as one block for clients that cannot run a hook, within `limit` bytes."""
    lines, size = [], 0
    for card in load(path):
        line = f"- [{card['id']}] {card['text']}\n"
        if not card["always"]:
            continue
        if size + len(line.encode("utf-8")) > limit:
            break
        lines.append(line)
        size += len(line.encode("utf-8"))
    return "".join(lines)


def for_request(query, files, budget=DEFAULT_BUDGET):
    """Rule-card text for a request, from cards files: what a hook, the CLI and an MCP client all print."""
    cards = [card for path in files for card in load(path)]
    return render(select(cards, query, budget))


def render(chosen):
    if not chosen:
        return ""
    return "Rule cards for this request:\n" + "".join(f"- [{c['id']}] {c['text']}\n" for c in chosen)


def read_event(stream):
    """The hook event on standard input, or an empty one."""
    try:
        event = json.load(stream)
    except ValueError:
        return {}
    return event if isinstance(event, dict) else {}


def for_model(event, text, name=None):
    """The envelope in which a client that reads only JSON takes a text for the model. It names the event it answers."""
    name = event.get("hook_event_name") or name
    return {"hookSpecificOutput": {"hookEventName": name, "additionalContext": text}} if name and text else {}


def inject_steps(text):
    """Strict protojson envelope for clients whose hooks inject a systemMessage step."""
    return {"injectSteps": [{"systemMessage": {"systemMessage": text}}]} if text else {}


def request_text(event):
    """What the person asked. A client can put the text of our own session-start hook in front of the first request."""
    text = next((event[k] for k in PROMPT_KEYS if isinstance(event.get(k), str)), "")
    return re.sub(r"\A\s*<hook_context>.*?</hook_context>\s*", "", text, flags=re.S)


def card_files(args, event):
    if args.cards:
        return list(args.cards)
    from .common import event_folder, home
    from .standing_rules import advising_workspace
    workspace = advising_workspace(event_folder(event) or Path.cwd())
    files = [workspace / "rules" / "cards.toml"] if workspace else []
    return [*files, home() / "rules" / "cards.toml"]


def run(args):
    event = {} if args.query is not None else read_event(sys.stdin)
    step = event.get("invocationNum")
    if args.query is None and isinstance(step, int) and not isinstance(step, bool) and step != 0:
        if args.format == "inject-steps":
            print("{}")
        return 0
    try:
        cards = [card for path in card_files(args, event) for card in load(path)]
    except (OSError, ValueError) as error:
        print(f"warning: {error}; no cards shown", file=sys.stderr)
        if args.format == "inject-steps":
            print("{}")
        return 0  # advice never blocks a request
    text = render(select(cards, request_text(event) if args.query is None else args.query, args.budget))
    if args.format == "json":
        print(json.dumps({"cards": text, **for_model(event, text)}))
    elif args.format == "inject-steps":
        print(json.dumps(inject_steps(text)))
    elif text:
        print(text, end="")
    return 0


def add_arguments(parser):
    parser.add_argument("--query", help="the request text; without it a hook event is read from stdin")
    parser.add_argument("--cards", type=Path, action="append",
                        help="cards file (repeatable); default: the workspace's and your own rules/cards.toml")
    parser.add_argument("--budget", type=int, default=DEFAULT_BUDGET, help="most bytes to print")
    parser.add_argument("--format", choices=("text", "json", "inject-steps"), default="text")
