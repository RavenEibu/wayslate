"""Plain-language help by task: `wayslate help [topic]`. Option details stay in each command's --help."""
import argparse
import sys

GUIDE = """Wayslate keeps your rules, notes and skills in plain files that any AI can read.

Start a workspace
  wayslate start ~/my-project                    guided setup. Press Enter to accept each default
  wayslate start ~/my-notes --profile lite       four short files, for one person

Save a rule
  wayslate rules add "Use metric units" --global
  wayslate rules list                            see every rule in force

Ask your files
  wayslate ask "What did we decide last week?"   cited passages. The index updates itself first

Use it in a web chat or from a single file, with nothing to install
  wayslate help portable                         one prompt to paste, or one file to run

Choose what runs on its own
  wayslate help autonomy                         turn single automatic skills off or on

See all commands
  wayslate help all                              the full list
  wayslate help COMMAND                          options of one command, such as: wayslate help check

Topics: {topics}
"""

TOPICS = {
    "start": """Start a workspace

  wayslate start ~/my-project

It starts with a menu, shows what it will write, builds the search index and checks the result.
Existing files are kept, so it is safe to run again.

  AI_BOOTSTRAP.md   where any assistant starts reading
  RULES.md          how you always want it to work
  context.md        where you left off (a CONTEXT.md you already have is used instead)
  CONTEXT.toml      where things are

A project in any language or an Obsidian vault gets a separate folder named <project>-context, so your own folder
stays clean. Choose "Everything in one folder" for something personal.

An assistant that sets this up for somebody else asks the questions of `wayslate start DIR --questions`, shows the
preview of `--dry-run --json`, and then runs the same command with `--yes --json`.

Useful options
  --case several    one context for several projects. Also: project, single and join, as in the menu
  --profile lite    only the four files above. See: wayslate help lite
  --mode team       shared rules go through review
  --no-sync         leave the folders of your AI clients alone
  --yes             accept every default

Next: open your AI in that folder and say "Read AI_BOOTSTRAP.md and tell me where we left off."
""",
    "rules": """Save a rule

  wayslate rules add "Cite the source of every figure" --workspace .    this workspace
  wayslate rules add "Cite the source of every figure" --global         every project
  wayslate rules list                                                   every rule in force

`add` shows the exact text and asks before saving. In a team workspace it writes a proposal for review.
You can also tell your assistant "Save this as a rule". It must show you the line and wait for your yes.

To load your rules in every AI client you have installed:
  wayslate sync --rules --dry-run     preview
  wayslate sync --rules               write
  wayslate sync --rules --unsync      undo
""",
    "skills": """Reuse a procedure

A skill is a short set of steps that your assistant opens only when a task needs it.

  wayslate skills list                 active skills and when each one is used
  wayslate skills list --catalog       optional ones you can switch on
  wayslate skills activate ID          propose switching one on
  wayslate skills retire NAME          propose switching one off

Changes are proposals. Nothing is active until you approve it with `wayslate apply`.
When you repeat a task, your assistant offers to turn it into a skill. See: wayslate help autonomy
""",
    "rag": """Ask your files (local search with citations)

  wayslate ask "What did we decide about the budget?"

Wayslate finds the passages that answer and gives each one a citation you can check. Search runs on your
computer. New and edited files are picked up before every question, so there is nothing to rebuild.
Wayslate does not write the answer: give the passages to your AI, or connect it with `wayslate help mcp`.

  --budget N              how much evidence to return, in bytes (default 4096, or 2048 in a Lite workspace)
  --check FILE            check the citations in an answer, against the last question
  --pack PACK             with --check: a pack you saved with `ask "QUESTION" --json > pack.json`
  --shared                leave private folders out
  --no-auto-update        answer from the last index without updating it

`wayslate start` adds your workspace to the search. To add other folders, edit config/knowledge.toml in your
Wayslate home (~/.wayslate by default) and run `wayslate index update`.
""",
    "lite": """Lite: the smallest workspace

  wayslate start ~/my-notes --profile lite

For one person, small or local models, and short tasks. It creates four files:
  AI_BOOTSTRAP.md (under 1,000 bytes), RULES.md, CONTEXT.md and CONTEXT.toml.

All nine core rules stay, and nothing changes your rules or skills without your yes. Lite starts six skills on
its own instead of twelve, and `wayslate ask` returns 2048 bytes instead of 4096 unless you pass --budget.

Need more later? This upgrades the same folder and keeps your rules and notes:
  wayslate start ~/my-notes --profile full

Example: examples/personal-lite in the Wayslate repository.
""",
    "portable": """Use Wayslate with nothing to install

With commands, if your AI can run them where your files are, on your computer or on a cloud machine:
  Portable is one file with every command. It needs Python 3.11 or newer.
  python3 wayslate.pyz start ~/my-project
  https://github.com/RavenEibu/wayslate/releases/latest/download/wayslate.pyz

Without commands, if it cannot, copy one prompt from START_WITH_AI.md and paste it into your chat:
  https://github.com/RavenEibu/wayslate/blob/main/START_WITH_AI.md
  Full Web prompt   for a chat that can open links (about 8,000 tokens)
  Lite Web prompt   one self-contained text for small context windows (about 600 tokens)

Your assistant creates the files in your own storage. If it cannot write there, it gives you the text to save.
To add search and checks later, run `wayslate start` on the same folder. It keeps what you have.
""",
    "mcp": """Connect your AI app (MCP)

MCP lets an AI app search your files, read your skills and check a workspace by itself.

  wayslate mcp --install CLIENT --dry-run     preview the change
  wayslate mcp --install CLIENT               write it
  wayslate mcp --uninstall CLIENT             undo it
  wayslate connect --all --dry-run            preview it for every AI app here, with skills, rules and hooks

`wayslate mcp --help` lists the client names. Restart the app after installing.

  --read-only       the server never writes anything
  --shared-only     personal rules and private folders are never served
""",
    "autonomy": """Choose what runs on its own

Some skills start without being asked, for example `diagnose` for a bug or `learn` after you correct something.
They only draft. Changing a rule, a skill or a shared file always needs your yes.

  wayslate rules list       the last section shows what is on and what is off

To turn some off, list them in config/autonomy.toml in your Wayslate home (~/.wayslate by default), or in one
workspace's CONTEXT.toml:

  [autonomy]
  disabled_triggers = ["agent-retro", "audit"]

To turn off the five learning skills together, use this instead:

  [learning]
  auto_triggers = false

Then refresh the copies you use: `wayslate start DIR` for a Lite workspace, and `wayslate sync --rules` if your
AI clients hold a copy of your rules. You can still ask for any skill by name. Core rules and your own rules have
no off switch.
""",
}
TOPIC_NAMES = (*TOPICS, "all")


def register(commands, parser):
    # No help= text: `wayslate --help` lists the commands that do work and points here in its last lines.
    p = commands.add_parser("help", description="Plain-language help by task.",
                            epilog=f"topics: {', '.join(TOPIC_NAMES)}")
    p.add_argument("topic", nargs="?", help="a topic or a command. Leave it out for a short guide")
    p.add_argument("subcommand", nargs=argparse.REMAINDER, help=argparse.SUPPRESS)
    p.set_defaults(run=lambda args: run(args, commands, parser))


def run(args, commands, parser):
    topic = args.topic.lower() if args.topic else None
    if topic is None:
        print(GUIDE.format(topics=", ".join(TOPIC_NAMES)), end="")
    elif args.subcommand and topic in commands.choices:
        commands.choices[topic].parse_args([*args.subcommand, "--help"])  # prints the help and exits
    elif args.subcommand and topic in TOPIC_NAMES:
        print(f"wayslate help: topic {topic!r} does not take extra arguments: {' '.join(args.subcommand)}",
              file=sys.stderr)
        return 2
    elif topic == "all":
        parser.print_help()
    elif topic in TOPICS:
        print(TOPICS[topic], end="")
        if topic in commands.choices:
            print(f"\nEvery option: wayslate {topic} --help")
    elif topic in commands.choices:
        commands.choices[topic].print_help()
    else:
        print(f"wayslate help: no topic or command named {args.topic!r}\n"
              f"Topics: {', '.join(TOPIC_NAMES)}\n"
              f"Commands: {', '.join(sorted(set(commands.choices) - set(TOPIC_NAMES)))}", file=sys.stderr)
        return 2
    return 0
