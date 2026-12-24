"""The prompts for a chat, Lite and `wayslate help`: size ceilings, the journey from Lite to Full, and plain-language help."""
import json
import os
import re
import subprocess
import sys
import tempfile
import tomllib
import unittest
from contextlib import redirect_stdout
from io import StringIO
from itertools import combinations
from pathlib import Path

from tests._env import isolated_env

ROOT = Path(__file__).resolve().parents[1]
BIN = ROOT / "tools/bin/wayslate"
sys.path.insert(0, str(ROOT / "tools"))

import context_lint  # noqa: E402
from wayslate import floor, help_cmd, init_project  # noqa: E402
from wayslate.__main__ import build_parser  # noqa: E402

LITE_FILES = {"AI_BOOTSTRAP.md", "CONTEXT.md", "CONTEXT.toml", "RULES.md"}
RAW = re.compile(r"https://raw\.githubusercontent\.com/RavenEibu/wayslate/v[^/\s]+/([\w./-]+)")


def size(text):
    return len(text.encode("utf-8"))


def opt_outs():
    for count in range(len(floor.SKILLS) + 1):
        yield from combinations(floor.SKILLS, count)


GENERATED = floor.generated_lite_lines("CONTEXT.md", "RULES.md")


def lite_0_22_0(off=()):
    """The Lite AI_BOOTSTRAP.md that releases up to 0.22.0 wrote, for people who switched off the triggers in `off`."""
    triggers = [("user corrects you", ("epistemic-reconcile", "learn")),
                ("procedure repeats or skill misfires", ("skill-forge",)), ("risky edit", ("plan-change",)),
                ("bug", ("diagnose",)), ("compaction or agent switch", ("handoff",))]
    shown = [(condition, [f"`{skill}`" for skill in skills if skill not in off]) for condition, skills in triggers]
    return "\n".join([
        "# Wayslate Lite", "MODE = READ_ONLY. Read `RULES.md`, `CONTEXT.md`. Routes: `CONTEXT.toml`.",
        "## Core rules (never drop)", *(f"{n}. {rule}" for n, rule in enumerate(floor.CORE_RULES, 1)),
        "## Automatic triggers", *(f"- {condition}: {', '.join(skills)}" for condition, skills in shown if skills),
        *([f"- off unless asked: {', '.join(s for s in floor.SKILLS if s in off)}"] if off else []),
        *([] if "skill-forge" in off else
          ["New procedure: write `Seen once: <name>` in CONTEXT. If it returns, offer `skill-forge`."]),
        "Changing rules, skills or shared files needs a human yes."]) + "\n"


class Base(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.env = isolated_env(self.base)
        self.home = Path(self.env["WAYSLATE_HOME"])

    def cli(self, *args, code=0, cwd=None):
        result = subprocess.run([sys.executable, str(BIN), *map(str, args)], input="", cwd=cwd or self.base,
                                env=self.env, text=True, encoding="utf-8", capture_output=True)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result

    def put(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
        return path

    def start(self, folder, *args, code=0):
        return self.cli("start", folder, "--yes", "--no-sync", "--owner", "Sam", *args, code=code)

    def assertClean(self, folder):
        output = self.cli("check", folder).stdout
        self.assertIn("WAYSLATE_CHECK=PASS", output)
        self.assertNotRegex(output, r"\b(WARN|ERROR)\b")
        findings = json.loads(self.cli("doctor", folder, "--json").stdout)["findings"]
        self.assertEqual([f for f in findings if f["severity"] != "INFO"], [])


class FloorProfiles(unittest.TestCase):
    def test_every_opt_out_combination_fits_and_keeps_the_rules(self):
        rules = "\n".join(f"{n}. {rule}" for n, rule in enumerate(floor.CORE_RULES, 1))
        for disabled in opt_outs():
            full = floor.render(disabled=disabled)
            lite = floor.render(disabled=disabled, profile="lite")
            bootstrap = floor.lite_bootstrap(disabled=disabled)
            self.assertLessEqual(size(full), 1_200, disabled)
            self.assertLessEqual(size(lite), 1_000, disabled)
            self.assertLessEqual(size(bootstrap), 1_000, disabled)
            for text in (full, lite, bootstrap):
                self.assertIn(rules, text)
                self.assertIn(floor.TRIGGERS_HEADING, text)
                self.assertIn("needs a human yes", text)
                self.assertEqual("Seen once:" in text, "skill-forge" not in disabled)
                for skill in disabled:
                    self.assertNotIn(f"`{skill}`", text.replace("offer `skill-forge`", ""))

    def test_lite_lists_six_triggers_and_full_is_the_default(self):
        self.assertEqual(floor.render(disabled=()), floor.render(disabled=(), profile="full"))
        lite = floor.render(disabled=(), profile="lite")
        self.assertEqual({skill for skill in floor.SKILLS if f"`{skill}`" in lite}, set(floor.LITE_SKILLS))
        self.assertIn("\n- off: audit\n", floor.render(disabled={"audit"}, profile="lite"))
        with self.assertRaisesRegex(ValueError, "unknown profile"):
            floor.render(disabled=(), profile="tiny")

    def test_added_lines_are_told_apart_from_generated_ones(self):
        text = floor.lite_bootstrap(disabled={"audit", "learn"})
        self.assertEqual(floor.split_lite_bootstrap(text), (text.splitlines(), ""))
        edited = text.replace("\n", "\r\n") + "\r\nCall me Captain.\r\n"
        self.assertEqual(floor.split_lite_bootstrap(edited)[1], "Call me Captain.")
        self.assertIsNone(floor.split_lite_bootstrap("# My own file\n"))

    def test_every_generated_bootstrap_is_recognized_whole(self):
        for disabled in opt_outs():
            text = floor.lite_bootstrap(disabled=disabled)
            for line in text.splitlines():
                self.assertIn(line, GENERATED, disabled)
        for text in (floor.lite_bootstrap("context.md", "Rules.md", disabled=("learn",)), floor.lite_bootstrap()):
            state, rules = ("context.md", "Rules.md") if "Rules.md" in text else ("CONTEXT.md", "RULES.md")
            self.assertEqual(floor.split_lite_bootstrap(text, state, rules), (text.splitlines(), ""))

    def test_lite_names_the_first_reads_in_order_and_forbids_invented_values(self):
        lines = floor.lite_bootstrap().splitlines()
        self.assertEqual(lines[1], "FIRST read `RULES.md`, then `CONTEXT.md`.")  # nothing comes before it but the title
        for disabled in ((), floor.SKILLS):
            text = floor.lite_bootstrap(disabled=disabled)
            self.assertIn("\nNever invent missing values.\n", text)
            self.assertLess(text.index("9. "), text.index("Never invent"))
        # `rules list` and the reload after compaction print this text without the title and the first reads.
        self.assertIn("Never invent missing values.", floor.render(disabled=(), profile="lite"))
        self.assertIn("only for repeatable multi-step procedures", floor.lite_bootstrap())

    def test_lines_from_an_earlier_release_are_not_taken_for_personal_ones(self):
        for off in ((), ("audit",), ("improve", "audit"), ("skill-forge",)):
            with self.subTest(off=off):
                kept, added = floor.split_lite_bootstrap(lite_0_22_0(off) + "\nCall me Captain.\n")
                self.assertEqual(added, "Call me Captain.")
                self.assertEqual("\n".join(kept) + "\n", lite_0_22_0(off))


class WebPrompts(unittest.TestCase):
    def setUp(self):
        self.text = (ROOT / "START_WITH_AI.md").read_text(encoding="utf-8")
        self.prompts = re.findall(r"```text\n(.*?)```", self.text, re.S)

    def footprint(self, prompt):
        return size(prompt) + sum((ROOT / rel).stat().st_size for rel in RAW.findall(prompt))

    def test_first_turn_of_the_full_web_prompt_fits_32000_bytes(self):
        full, _ = self.prompts
        self.assertEqual(RAW.findall(full), ["START_WITH_AI.md", "core/CORE_RULES.md", "SKILLS_INDEX.md"])
        self.assertLessEqual(self.footprint(full), 32_000)
        self.assertLessEqual(self.footprint(full) / 4, 8_000)

    def test_lite_web_prompt_fits_2500_bytes_and_stands_alone(self):
        _, lite = self.prompts
        self.assertLessEqual(size(lite), 2_500)
        self.assertLessEqual(size(lite) / 4, 625)
        # Its only link is for later chats, so the first turn reads nothing else.
        self.assertEqual(RAW.findall(lite), ["SKILLS_INDEX.md"])
        self.assertIn("only when needed", lite)

    def test_links_to_the_former_headings_still_work(self):
        for anchor, heading in (("portable-recommended", "Full Web prompt (recommended)"), ("lite-portable", "Lite Web prompt")):
            self.assertIn(f'\n<a id="{anchor}"></a>\n\n### {heading}\n', self.text)

    def test_day_two_bootstrap_carries_skills_rules_triggers_and_counter(self):
        saved = self.prompts[1].split("AI_BOOTSTRAP:\n")[1]
        self.assertIn("SKILLS_INDEX.md", saved)
        self.assertIn(floor.render(disabled=()), saved)  # word for word, so the wording has one source
        for text in ("MODE = READ_ONLY", "Seen once:", "TASK_CHECKPOINT_BLOCKED", "after the chat is compacted"):
            self.assertIn(text, saved)
        first = self.text.split("### Step 1")[1].split("### Step 2")[0]
        self.assertIn("SKILLS_INDEX.md", first)
        fourth = self.text.split("### Step 4")[1].split("### Step 5")[0]
        for text in ("word for word", "`SKILLS_INDEX.md`", "all 9 rules", "`## Automatic triggers`", "`Seen once:`"):
            self.assertIn(text, fourth)

    def test_storage_and_loop_guides_load_on_demand(self):
        on_demand = self.text.split("Load these only when")[1].split("### Step 2")[0]
        index = (ROOT / "SKILLS_INDEX.md").read_text(encoding="utf-8")
        for name in ("STORAGE_CONNECTORS.md", "PROACTIVE_LOOP.md"):
            self.assertIn(f"core/{name}", on_demand)
            self.assertIn(f"- `{name}`", index)

    def test_every_copy_of_the_setup_prompt_lists_the_same_files(self):
        files = RAW.findall(self.prompts[0])
        readme = re.findall(r"```text\n(.*?)```", (ROOT / "README.md").read_text(encoding="utf-8"), re.S)
        self.assertEqual(RAW.findall(next(p for p in readme if "START_WITH_AI.md" in p)), files)
        site = (ROOT / "site/js/app.js").read_text(encoding="utf-8")
        links = re.search(r"const setupLinks = \[(.*?)\]", site, re.S)[1]
        self.assertEqual(re.findall(r'"([^"]+)"', links), files)


class Lite(Base):
    def test_lite_journey_from_start_to_full(self):
        folder = self.base / "agenda"
        self.start(folder, "--profile", "lite", "--name", "Weekly agenda")
        self.assertEqual({p.name for p in folder.iterdir()}, LITE_FILES)
        self.assertLessEqual((folder / "AI_BOOTSTRAP.md").stat().st_size, 1_000)
        registry = tomllib.loads((folder / "CONTEXT.toml").read_text(encoding="utf-8"))
        self.assertEqual(registry["profile"], "lite")
        self.assertClean(folder)

        self.cli("rules", "add", "Plan lanternfish rehearsals on Sundays.", "--workspace", folder, "--yes")
        state = folder / "CONTEXT.md"
        self.put(state, state.read_text(encoding="utf-8") + "\nThe lanternfish rehearsal room is Harbor Hall.\n")
        pack = json.loads(self.cli("ask", "Where is the lanternfish rehearsal?", "--json", cwd=folder).stdout)
        self.assertEqual((pack["budget"], pack["index"]), (2048, "CURRENT"))
        self.assertLessEqual(pack["used"], 2048)
        found = "\n".join(chunk["text"] for chunk in pack["chunks"])
        self.assertIn("Harbor Hall", found)  # saved after the index was built
        self.assertIn("lanternfish rehearsals on Sundays", found)

        # A plain rerun keeps the profile.
        self.start(folder)
        self.assertEqual({p.name for p in folder.iterdir()}, LITE_FILES)

        bootstrap = folder / "AI_BOOTSTRAP.md"
        self.put(bootstrap, bootstrap.read_text(encoding="utf-8") + "\nCall me Captain.\n")
        self.put(folder / "CONTEXT.toml", (folder / "CONTEXT.toml").read_text(encoding="utf-8")
                 + '\n[autonomy]\ndisabled_triggers = ["audit"]  # my choice\n')
        kept = {name: (folder / name).read_bytes() for name in ("RULES.md", "CONTEXT.md")}
        self.assertIn("upgraded from Lite to Full", self.start(folder, "--profile", "full").stdout)
        for name, contents in kept.items():
            self.assertEqual((folder / name).read_bytes(), contents, name)
        names = [p.name for p in folder.iterdir()]
        self.assertEqual(set(names), LITE_FILES | {"README.md", "AGENTS.md", "CLAUDE.md", "GEMINI.md"})
        self.assertEqual(len({name.casefold() for name in names}), len(names))
        text = bootstrap.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# AI bootstrap for"))
        self.assertEqual(text.count("Call me Captain."), 1)
        self.assertEqual(text.count(floor.TRIGGERS_HEADING), 1)
        self.assertNotIn(floor.LITE_TITLE, text)
        registry_text = (folder / "CONTEXT.toml").read_text(encoding="utf-8")
        registry = tomllib.loads(registry_text)
        self.assertNotIn("profile", registry)
        self.assertEqual(registry["projects"][0]["readme"], "README.md")
        self.assertIn('disabled_triggers = ["audit"]  # my choice', registry_text)
        self.assertClean(folder)

        # Full workspaces keep their budget, and a second upgrade changes nothing.
        pack = json.loads(self.cli("ask", "Where is the lanternfish rehearsal?", "--json", cwd=folder).stdout)
        self.assertEqual(pack["budget"], 4096)
        before = {p.name: p.read_bytes() for p in folder.iterdir()}
        self.start(folder, "--profile", "full")
        self.assertEqual({p.name: p.read_bytes() for p in folder.iterdir()}, before)

    def test_budget_follows_the_workspace_and_explicit_values_win(self):
        small, big = self.base / "diary", self.base / "atlas"
        self.start(small, "--profile", "lite")

        def budget(cwd, *extra):
            return json.loads(self.cli("ask", "current goal", "--json", *extra, cwd=cwd).stdout)["budget"]

        nested = small / "drafts"
        nested.mkdir()
        self.assertEqual(budget(small), 2048)
        self.assertEqual(budget(nested), 2048)
        self.assertEqual(budget(self.base), 2048)  # every folder searched from here is Lite
        self.assertEqual(budget(small, "--budget", "5000"), 5000)
        self.assertEqual(budget(small, "--tokens", "300"), 1200)
        self.start(big)
        self.assertEqual(budget(big), 4096)
        self.assertEqual(budget(self.base), 4096)
        self.assertEqual(budget(small), 2048)

    def test_opt_outs_apply_at_the_start_and_on_a_rerun(self):
        config = self.put(self.home / floor.CONFIG_FILE, '[autonomy]\ndisabled_triggers = ["diagnose"]\n')
        folder = self.base / "studio"
        self.start(folder, "--profile", "lite")
        bootstrap = folder / "AI_BOOTSTRAP.md"
        self.assertEqual(bootstrap.read_text(encoding="utf-8"), floor.lite_bootstrap(disabled={"diagnose"}))
        self.put(bootstrap, bootstrap.read_text(encoding="utf-8") + "\nCall me Captain.\n")
        self.put(config, '[autonomy]\ndisabled_triggers = ["skill-forge"]\n')
        self.start(folder)
        self.assertEqual(bootstrap.read_text(encoding="utf-8"),
                         floor.lite_bootstrap(disabled={"skill-forge"}) + "\nCall me Captain.\n")

    def test_a_bootstrap_from_an_earlier_release_is_refreshed_without_leftovers(self):
        self.put(self.home / floor.CONFIG_FILE, '[autonomy]\ndisabled_triggers = ["audit"]\n')
        for profile in ("lite", "full"):
            folder = self.base / f"older-{profile}"
            self.start(folder, "--profile", "lite")
            bootstrap = self.put(folder / "AI_BOOTSTRAP.md", lite_0_22_0(("audit",)) + "\nCall me Captain.\n")
            self.start(folder, "--profile", profile)
            text = bootstrap.read_text(encoding="utf-8")
            if profile == "lite":
                self.assertEqual(text, floor.lite_bootstrap(disabled={"audit"}) + "\nCall me Captain.\n")
            self.assertEqual(text.count("Call me Captain."), 1)
            for old in ("Read `RULES.md`, `CONTEXT.md`.", "(never drop)", "off unless asked", "New procedure:"):
                self.assertNotIn(old, text, profile)
            self.assertClean(folder)

    def test_conflicting_requests_stop_before_writing(self):
        folder = self.base / "garden"
        for extra in (("--mode", "team"), ("--full",)):
            error = self.start(folder, "--profile", "lite", *extra, code=1).stderr
            self.assertIn("--profile full", error)
        self.assertFalse(folder.exists())
        self.start(folder)
        before = {p.name: p.read_bytes() for p in folder.iterdir()}
        self.assertIn("already uses the full profile", self.start(folder, "--profile", "lite", code=1).stderr)
        self.assertEqual({p.name: p.read_bytes() for p in folder.iterdir()}, before)

    def test_init_supports_both_names_adapters_and_the_full_scaffold(self):
        folder = self.base / "recipes"
        named = ("--name", "Recipes", "--owner", "Sam")
        self.cli("init-project", folder, *named, "--profile", "lite")
        self.assertEqual({p.name for p in folder.iterdir()}, LITE_FILES)
        self.cli("init", folder, *named, "--adapters", "core")
        self.assertEqual({p.name for p in folder.iterdir()}, LITE_FILES | {"AGENTS.md", "CLAUDE.md", "GEMINI.md"})
        self.assertClean(folder)
        self.cli("init", folder, *named, "--full")  # asks for more than Lite has, so it upgrades
        self.assertTrue((folder / "deployment.json").is_file())
        self.assertNotIn("profile", tomllib.loads((folder / "CONTEXT.toml").read_text(encoding="utf-8")))
        self.assertIn("WAYSLATE_CHECK=PASS", self.cli("check", folder).stdout)

    def test_chat_workspace_and_existing_spelling_are_adopted(self):
        folder = self.base / "budget"
        original = "# My project\n\nAnswer briefly.\n"
        self.put(folder / "AI_BOOTSTRAP.md", original)
        self.put(folder / "context.md", "# State\n\nSaving for a bicycle.\n")
        self.put(folder / "Rules.md", "# Rules\n\n- Use euros.\n")
        self.start(folder, "--profile", "lite")
        self.assertEqual({p.name for p in folder.iterdir()}, {"AI_BOOTSTRAP.md", "context.md", "Rules.md", "CONTEXT.toml"})
        self.assertTrue((folder / "AI_BOOTSTRAP.md").read_text(encoding="utf-8").startswith(original))
        self.assertClean(folder)
        adopted = (folder / "AI_BOOTSTRAP.md").read_bytes()
        self.start(folder, "--profile", "full")
        self.assertEqual((folder / "AI_BOOTSTRAP.md").read_bytes(), adopted)  # it already has every section
        self.assertClean(folder)

    def test_registry_upgrade_never_guesses(self):
        text = init_project.registry_text("A", "Sam", "auto", "a", "CONTEXT.md", {"rules": "RULES.md"}, profile="lite")
        upgraded = tomllib.loads(init_project.upgraded_registry(text))
        self.assertEqual(upgraded, tomllib.loads(
            init_project.registry_text("A", "Sam", "auto", "a", "CONTEXT.md", {"rules": "RULES.md"})))
        folder = self.base / "odd"
        self.start(folder, "--profile", "lite")
        odd = (folder / "CONTEXT.toml").read_text(encoding="utf-8").replace("profile =", '"profile" =')
        self.put(folder / "CONTEXT.toml", odd)
        before = {p.name: p.read_bytes() for p in folder.iterdir()}
        self.assertIn("remove its `profile` line", self.start(folder, "--profile", "full", code=1).stderr)
        self.assertEqual({p.name: p.read_bytes() for p in folder.iterdir()}, before)

    def test_upgrade_does_not_follow_a_linked_bootstrap(self):
        folder = self.base / "linked"
        self.start(folder, "--profile", "lite")
        bootstrap = folder / "AI_BOOTSTRAP.md"
        target = self.base / "elsewhere.md"
        bootstrap.rename(target)
        try:
            bootstrap.symlink_to(target)
        except (OSError, NotImplementedError) as error:
            self.skipTest(f"symlinks unavailable: {error}")
        contents = target.read_bytes()
        self.assertIn("symlinked AI_BOOTSTRAP.md", self.start(folder, "--profile", "full", code=1).stderr)
        self.assertEqual(target.read_bytes(), contents)
        self.assertEqual(bootstrap.resolve(), target.resolve())

    def test_a_misspelled_profile_is_reported(self):
        folder = self.base / "typo"
        self.start(folder)
        registry = folder / "CONTEXT.toml"
        self.put(registry, 'profile = "Lite"\n' + registry.read_text(encoding="utf-8"))
        self.assertIn("CONTEXT_PROFILE_UNKNOWN", {f["code"] for f in context_lint.check_registry(folder)})

    def test_code_repository_gets_a_lite_companion(self):
        code = self.put(self.base / "app/package.json", '{"name":"app"}\n').parent
        subprocess.run(["git", "-c", "core.autocrlf=false", "init", "-q", str(code)], env=self.env, check=True)
        self.start(code, "--profile", "lite")
        self.assertEqual({p.name for p in (self.base / "app-context").iterdir()}, LITE_FILES)
        pack = json.loads(self.cli("ask", "current goal", "--json", cwd=code).stdout)
        self.assertEqual(pack["budget"], 2048)
        self.start(code, "--profile", "full")
        self.assertTrue((self.base / "app-context/README.md").is_file())
        self.assertClean(self.base / "app-context")

    def test_example_matches_the_profile_and_is_clean(self):
        example = ROOT / "examples/personal-lite"
        self.assertEqual({p.name for p in example.iterdir()}, LITE_FILES)
        bootstrap = (example / "AI_BOOTSTRAP.md").read_text(encoding="utf-8")
        self.assertEqual(bootstrap, floor.lite_bootstrap())
        self.assertLessEqual(size(bootstrap), 1_000)
        self.assertEqual(tomllib.loads((example / "CONTEXT.toml").read_text(encoding="utf-8"))["profile"], "lite")
        self.assertClean(example)


class Help(Base):
    def test_guide_topics_and_commands(self):
        guide = self.cli("help").stdout
        for heading in ("Start a workspace", "Save a rule", "Ask your files", "web chat",
                        "Choose what runs on its own", "See all commands", "--profile lite"):
            self.assertIn(heading, guide)
        self.assertEqual(set(help_cmd.TOPIC_NAMES),
                         {"start", "rules", "skills", "rag", "lite", "portable", "mcp", "autonomy", "all"})
        for topic in help_cmd.TOPICS:
            self.assertIn(topic, guide)
            self.assertIn(help_cmd.TOPICS[topic], self.cli("help", topic).stdout)
        self.assertEqual(self.cli("help", "all").stdout, self.cli("--help").stdout)
        self.assertEqual(self.cli("help", "LITE").stdout, help_cmd.TOPICS["lite"])

    def test_the_portable_topic_covers_both_ways_to_run(self):
        file, chat = self.cli("help", "portable").stdout.split("\nWithout commands, ")
        for text in ("With commands, ", "Portable is one file", "Python 3.11 or newer", "python3 wayslate.pyz start", "on a cloud machine"):
            self.assertIn(text, file)
        for text in ("START_WITH_AI.md", "Full Web prompt", "Lite Web prompt"):
            self.assertIn(text, chat)
        self.assertIsNone(re.search(r"\bportable\b", chat, re.I))

    def test_any_command_forwards_to_its_own_help(self):
        for command in (("check",), ("doctor",), ("init-project",), ("gov", "plan"), ("rules", "add")):
            self.assertEqual(self.cli("help", *command).stdout, self.cli(*command, "--help").stdout, command)
        parser = build_parser()
        commands = next(a for a in parser._actions if hasattr(a, "choices") and a.choices)
        for name in set(commands.choices) - set(help_cmd.TOPIC_NAMES):
            args = parser.parse_args(["help", name])
            with redirect_stdout(StringIO()) as output:
                self.assertEqual(args.run(args), 0)
            self.assertIn("usage: ", output.getvalue(), name)

    def test_unknown_topic_fails_and_lists_the_choices(self):
        result = self.cli("help", "nonsense", code=2)
        self.assertEqual(result.stdout, "")
        for name in ("nonsense", *help_cmd.TOPIC_NAMES, "check", "rollout"):
            self.assertIn(name, result.stderr)

    def test_every_command_shown_in_the_help_parses(self):
        parser = build_parser()
        text = "\n".join([help_cmd.GUIDE, *help_cmd.TOPICS.values()])
        shown = re.findall(r"^  wayslate (.+?)(?:\s{2,}.*)?$", text, re.M)
        self.assertGreater(len(shown), 20)
        for line in shown:
            words = re.findall(r'"([^"]*)"|(\S+)', line.replace("CLIENT", "vscode").replace("COMMAND", "check"))
            with self.subTest(line):
                parser.parse_args([quoted or plain for quoted, plain in words])

    def test_top_level_help_is_short_and_points_to_the_guide(self):
        text = self.cli("--help").stdout
        self.assertIn("core everyday commands (8):", text)
        listed, groups = text.split("core everyday commands (8):")
        for command in re.findall(r"^    ([a-z][a-z-]*)\b", listed, re.M):
            self.assertRegex(groups, rf"(?<![\w-]){command}(?![\w-])", command)
        self.assertIn("wayslate help", text)
        self.assertEqual(len(re.findall(r"^    start\s", text, re.M)), 1)

    def test_help_reads_and_writes_nothing_in_the_home(self):
        before = sorted(os.fspath(p) for p in self.base.rglob("*"))
        self.cli("help")
        self.cli("help", "autonomy")
        self.assertEqual(sorted(os.fspath(p) for p in self.base.rglob("*")), before)

    def test_extra_arguments_on_non_command_topic_fail(self):
        for extra in (("lite", "extra"), ("rag", "foo"), ("all", "bogus")):
            result = self.cli("help", *extra, code=2)
            self.assertEqual(result.stdout, "")
            self.assertIn("does not take extra arguments", result.stderr)

    def test_rules_list_respects_lite_profile_and_bom_and_crlf_upgrade(self):
        lite_rules = self.cli("rules", "list", "--workspace", str(ROOT / "examples/personal-lite")).stdout
        # The heading itself names the configuration file, whose temporary path can contain any of these words.
        triggers_section = lite_rules.split("=== Automatic triggers", 1)[1].split("\n", 1)[1]
        for skill in floor.LITE_SKILLS:
            self.assertIn(skill, triggers_section)
        for full_only in ("improve", "agent-retro", "review-change", "privacy-gate", "unblock-handoff", "audit"):
            self.assertNotIn(full_only, triggers_section)

        # UTF-8 BOM in Lite AI_BOOTSTRAP.md and CRLF in CONTEXT.toml survive upgrade cleanly.
        ws = self.base / "bom-crlf-lite"
        ws.mkdir()
        self.cli("start", str(ws), "--yes", "--no-sync", "--profile", "lite")
        bootstrap = ws / "AI_BOOTSTRAP.md"
        bootstrap.write_bytes(b"\xef\xbb\xbf" + bootstrap.read_bytes() + b"\nCustom note to preserve.\n")
        reg = ws / "CONTEXT.toml"
        reg.write_bytes(reg.read_bytes().replace(b"\n", b"\r\n"))
        self.cli("start", str(ws), "--yes", "--no-sync", "--profile", "full")
        self.assertIn("Custom note to preserve.", bootstrap.read_text(encoding="utf-8-sig"))
        self.assertNotIn("# Wayslate Lite", bootstrap.read_text(encoding="utf-8-sig"))
        upgraded_raw = reg.read_bytes()
        self.assertIn(b'readme = "README.md"\r\n', upgraded_raw)
        self.assertNotIn(b'readme = "README.md"\n', upgraded_raw.replace(b"\r\n", b""))


if __name__ == "__main__":
    unittest.main()
