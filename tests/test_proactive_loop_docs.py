"""Tests verifying proactive turn continuity, auto-learning, auto-skills, and language defaults across Wayslate entry docs and site."""
from __future__ import annotations

import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent

KEY_DOCS = [
    ROOT / "START_WITH_AI.md",
    ROOT / "SKILLS_INDEX.md",
    ROOT / "README.md",
    ROOT / "docs" / "README.md",
    ROOT / "docs" / "cli.md",
    ROOT / "docs" / "i18n.md",
    ROOT / "docs" / "features-matrix.md",
    ROOT / "core" / "CORE_RULES.md",
    ROOT / "core" / "PROACTIVE_LOOP.md",
    ROOT / "core" / "EXECUTION_TOPOLOGY.md",
    ROOT / "core" / "STORAGE_CONNECTORS.md",
    ROOT / "core" / "AI_BOOTSTRAP.template.md",
    ROOT / "site" / "index.html",
    ROOT / "site" / "docs.html",
    ROOT / "site" / "css" / "style.css",
    ROOT / "site" / "js" / "app.js",
    ROOT / "site" / "js" / "docs-data.js",
]


class ProactiveLoopDocsTests(unittest.TestCase):
    def test_proactive_loop_spec_exists_and_covers_all_cases(self) -> None:
        text = (ROOT / "core" / "PROACTIVE_LOOP.md").read_text(encoding="utf-8")
        for token in (
            "Per-Turn Context Loop",
            "Single provider",
            "Multiple providers",
            "auto",
            "Default (Easy / Solo)",
            "Advanced / Team",
            "Proactive Auto-Skills",
            "TASK_CHECKPOINT_BLOCKED",
            "Multiple Tasks & Multi-User Workspaces",
            "TASK FINDING != GENERAL KNOWLEDGE",
            "PRIVATE NOTE != SHARED TECHNICAL AUTHORITY",
            "second non-owner identity",
        ):
            self.assertIn(token, text, f"Missing expected section/concept: {token}")

    def test_start_with_ai_and_core_rules_are_proactive_by_default(self) -> None:
        start_txt = (ROOT / "START_WITH_AI.md").read_text(encoding="utf-8")
        core_txt = (ROOT / "core" / "CORE_RULES.md").read_text(encoding="utf-8")
        self.assertIn("proactively update `CONTEXT`", start_txt)
        self.assertIn("auto-skills", start_txt.lower())
        self.assertIn("Growing to Multiple Tasks and Teammates", start_txt)
        self.assertIn("Tasks/", start_txt)
        self.assertIn("proactively update `CONTEXT`", core_txt)
        self.assertIn("Always proactive by default", core_txt)
        self.assertIn("`auto`", core_txt)

    def test_start_with_ai_raw_links_resolve_in_repo_and_forbid_empty_stubs(self) -> None:
        import tomllib
        version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
        start_txt = (ROOT / "START_WITH_AI.md").read_text(encoding="utf-8")
        pattern = r"https://raw\.githubusercontent\.com/RavenEibu/wayslate/(?:main|v" + re.escape(version) + r")/([A-Za-z0-9._/\-]+)"
        raw_paths = sorted(set(re.findall(pattern, start_txt)))
        self.assertGreaterEqual(len(raw_paths), 5, "START_WITH_AI.md must link canonical raw core files")
        for rel in raw_paths:
            self.assertTrue((ROOT / rel).is_file(), f"Broken raw GitHub target in START_WITH_AI.md: {rel}")
        self.assertIn("NO empty stubs", start_txt)
        self.assertIn("core/CORE_RULES.md", raw_paths)
        self.assertIn("core/PROACTIVE_LOOP.md", raw_paths)
        self.assertIn("core/STORAGE_CONNECTORS.md", raw_paths)

    def test_public_docs_and_site_have_clean_prose_without_em_dashes(self) -> None:
        extra = [ROOT / "docs" / "site-navigation-plan.md", ROOT / "site" / "llms.txt", ROOT / "site" / "llms-full.txt"]
        docs_dir = ROOT / "site" / "docs"
        if docs_dir.is_dir():
            extra.extend(sorted(docs_dir.glob("*.html")))
            extra.extend(sorted(docs_dir.glob("*.md")))
        for path in [*KEY_DOCS, *extra]:
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("—", text, f"Unexpected em dash in {path}")
            self.assertNotIn("&mdash;", text, f"Unexpected &mdash; in {path}")

    def test_action_time_rules_card_stays_bounded_and_mapped_to_core_rules(self) -> None:
        template_path = ROOT / "core" / "AI_BOOTSTRAP.template.md"
        template = template_path.read_text(encoding="utf-8")
        self.assertLessEqual(
            len(template.encode("utf-8")),
            7600,
            "AI_BOOTSTRAP.template.md must leave headroom under the 8000-byte ROOT_BOOTSTRAP_BUDGET",
        )
        core_rules = (ROOT / "core" / "CORE_RULES.md").read_text(encoding="utf-8")
        core_nums = set(re.findall(r"^## (\d+)\.", core_rules, re.M))
        match = re.search(r"## Action-time rules card.*?\n\n.*?\n\n((?:\d+\..*\n)+)", template)
        self.assertIsNotNone(match, "Action-time rules card missing from AI_BOOTSTRAP.template.md")
        items = [line for line in match.group(1).strip().splitlines() if line.strip()]
        self.assertLessEqual(len(items), 10, "Action-time rules card must stay <= 10 lines")
        card_refs = set(re.findall(r"`CORE_RULES` #(\d+)", match.group(1)))
        self.assertEqual(card_refs, core_nums, "Action-time rules card must map 1:1 to CORE_RULES.md headings")

    def test_rules_card_covers_closing_steps_missing_tools_blocked_writes_and_withheld_values(self) -> None:
        template = (ROOT / "core" / "AI_BOOTSTRAP.template.md").read_text(encoding="utf-8")
        self.assertLessEqual(len(template.encode("utf-8")), 5_500)
        card = template.split("## Action-time rules card\n", 1)[1].split("\n## ", 1)[0]
        self.assertIn("handoff or closing step.", card)
        rules = dict(re.findall(r"^(\d+)\. (.*)$", card, re.M))
        self.assertEqual(list(rules), [str(number) for number in range(1, 10)])
        self.assertIn("With no tools attached, answer in words and never write a tool call as text", rules["3"])
        self.assertIn("If you cannot write, print the update and say `TASK_CHECKPOINT_BLOCKED`", rules["5"])
        self.assertIn("If you withhold a value, name only its kind, also when you explain why", rules["7"])
        for number, rule in rules.items():
            self.assertTrue(rule.endswith(f"(`CORE_RULES` #{number})."), rule)
        core_rules = (ROOT / "core" / "CORE_RULES.md").read_text(encoding="utf-8")
        privacy = core_rules.split("\n## 7. ", 1)[1].split("\n## 8. ", 1)[0]
        self.assertIn("Never repeat the value later in the reply, not even to explain what you withheld.", privacy)


if __name__ == "__main__":
    unittest.main()
