"""Golden HTML-to-Markdown fixtures and consistency checks for the documentation site generator."""
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests._env import isolated_env

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("wayslate_site_build", ROOT / "tools" / "site" / "build.py")
site_build = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(site_build)

GOLDEN = {
    "title then paragraph": (
        """<div class="callout invariant">
          <div class="callout-title">MOTTO // ONE &middot; TWO</div>
          <p><strong>Your knowledge.</strong> It stays.</p>
        </div>
        <h2>Next</h2>""",
        "**MOTTO // ONE \u00b7 TWO**\n\n**Your knowledge.** It stays.\n\n## Next\n",
    ),
    "title then list": (
        '<div class="callout tip"><div class="callout-title">Pick one</div>'
        "<ul><li><strong>First?</strong> Read.</li><li>Second</li></ul></div>",
        "**Pick one**\n\n- **First?** Read.\n- Second\n",
    ),
    "inline markup and padding inside the title": (
        '<div class="callout"><div class="callout-title">\n  Run <code>check</code> <strong>now</strong>,'
        ' see <a href="#gates">gates</a>\n</div><p>Body.</p></div>',
        "**Run `check` now, see [gates](gates.md)**\n\nBody.\n",
    ),
    "nested em with whitespace inside the title": (
        '<div class="callout"><div class="callout-title">Run <em> now </em></div><p>Body.</p></div>',
        "**Run now**\n\nBody.\n",
    ),
    "nested div inside the title": (
        '<div class="callout"><div class="callout-title"><div>Inner</div> title</div><p>Body.</p></div><p>After.</p>',
        "**Inner title**\n\nBody.\n\nAfter.\n",
    ),
    "plain divs emit no emphasis": (
        '<div class="doc-table-wrap"><p>Plain.</p></div>',
        "Plain.\n",
    ),
    "skipped code head keeps div nesting": (
        '<div class="callout"><div class="code-block"><div class="code-head"><span>X</span></div>'
        '<pre><code>run</code></pre></div><div class="callout-title">Title</div><p>Body.</p></div>',
        "```text\nrun\n```\n\n**Title**\n\nBody.\n",
    ),
}


class TestFragmentToMarkdown(unittest.TestCase):
    def test_golden_fragments(self):
        for label, (fragment, expected) in GOLDEN.items():
            with self.subTest(label):
                parser = site_build.FragmentToMarkdown({"gates"})
                parser.feed(fragment)
                self.assertEqual(parser.render(), expected)

    def test_every_authored_callout_title_is_a_closed_bold_line(self):
        seen = 0
        for source in sorted((ROOT / "site" / "src" / "pages").glob("*.html")):
            titles = re.findall(r'<div class="callout-title">(.*?)</div>', source.read_text(encoding="utf-8"), re.S)
            if not titles:
                continue
            lines = (ROOT / "site" / "docs" / f"{source.stem}.md").read_text(encoding="utf-8").splitlines()
            for title in titles:
                seen += 1
                expected = f"**{site_build.sanitize_no_em_dash(site_build.html_mod.unescape(title)).strip()}**"
                with self.subTest(page=source.stem, title=title):
                    self.assertIn(expected, lines)
        self.assertGreater(seen, 0)


def heading_anchors(text):
    """The anchors a Markdown viewer gives a page, written apart from the generator so that both must agree."""
    anchors, fenced = [], False
    for line in text.splitlines():
        if line.startswith("```"):
            fenced = not fenced
        elif not fenced and re.match(r"#{1,6} ", line):
            label = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", line.lstrip("#").strip()).lower()
            base = "".join(c for c in label if c.isalnum() or c in "_- ").replace(" ", "-")
            repeats = sum(a == base or re.fullmatch(re.escape(base) + r"-\d+", a) is not None for a in anchors)
            anchors.append(f"{base}-{repeats}" if base in anchors else base)
        elif not fenced and (old := re.fullmatch(r'<a id="([\w-]+)"></a>', line)):  # the old anchor of a renamed heading
            anchors.append(old[1])
    return set(anchors)


class TestGeneratedLinks(unittest.TestCase):
    def test_every_markdown_anchor_is_a_real_heading(self):
        docs = ROOT / "site" / "docs"
        anchors = {page.name: heading_anchors(page.read_text(encoding="utf-8")) for page in docs.glob("*.md")}
        checked = 0
        for page in sorted(docs.glob("*.md")):
            for target in re.findall(r"\]\(([^)\s]+)\)", page.read_text(encoding="utf-8")):
                name, _, anchor = target.partition("#")
                if ":" in target or not anchor:
                    continue
                checked += 1
                with self.subTest(page=page.name, target=target):
                    self.assertIn(anchor, anchors[name or page.name])
        self.assertGreater(checked, 30)

    def test_a_row_without_a_heading_links_to_its_page(self):
        parser = site_build.FragmentToMarkdown({"gates"}, {"gates": {"old-slug": "new-title"}})
        parser.feed('<p><a href="#gates/old-slug">a</a> <a href="#gates/some-row">b</a></p>')
        self.assertEqual(parser.render(), "[a](gates.md#new-title) [b](gates.md)\n")


class TestSingleSource(unittest.TestCase):
    """The version, the setup prompt and the page frame live in one place, and --check notices any other copy."""

    def check(self, root):
        return subprocess.run([sys.executable, "tools/site/build.py", "--check"], cwd=root, capture_output=True,
                              text=True, encoding="utf-8", env=isolated_env(root / "sandbox"))

    def test_check_fails_when_a_hand_written_page_drifts(self):
        version = site_build.read_version()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            skip = shutil.ignore_patterns("__pycache__", "assets", "*.egg-info")
            for name in ("tools", "modules", "core", "contracts", "templates", "site"):
                shutil.copytree(ROOT / name, root / name, ignore=skip)
            for name in ("pyproject.toml", "START_WITH_AI.md"):
                shutil.copyfile(ROOT / name, root / name)
            clean = self.check(root)
            self.assertEqual(clean.returncode, 0, clean.stdout + clean.stderr)
            for name, old, new, report in (
                ("site/index.html", f">{version} · Apache", ">0.0.1 · Apache", "stale: site/index.html"),
                ("site/js/app.js", f'"v{version}"', '"v0.0.1"', "stale: site/js/app.js"),
                ("site/index.html", 'aria-label="Primary"', 'aria-label="Main"', "header differs"),
                ("site/enterprise.html", "Ko-fi", "Coffee", "footer differs"),
                ("site/enterprise.html", "Search docs\" autocomplete", "Find\" autocomplete", "search box differs"),
                ("site/index.html", f">{version} · Apache 2.0", ">Apache 2.0", "expected exactly one version"),
            ):
                with self.subTest(name=name, report=report):
                    page = root / name
                    original = page.read_text(encoding="utf-8")
                    self.assertEqual(original.count(old), 1)
                    page.write_text(original.replace(old, new), encoding="utf-8", newline="\n")
                    drift = self.check(root)
                    page.write_text(original, encoding="utf-8", newline="\n")
                    self.assertNotEqual(drift.returncode, 0)
                    self.assertIn(report, drift.stderr)

    def test_the_setup_prompt_is_readable_without_javascript(self):
        prompt = re.search(r"```text\n(.*?)```", (ROOT / "START_WITH_AI.md").read_text(encoding="utf-8"), re.S)[1].strip()
        for name in ("start-with-ai.html", "start-with-ai.md"):
            self.assertIn(prompt, (ROOT / "site/docs" / name).read_text(encoding="utf-8"), name)
        # The language picker replaces that block, so its English text must be the same one.
        self.assertIn(json.dumps(prompt.splitlines()[0]), (ROOT / "site/js/app.js").read_text(encoding="utf-8"))


class TestProfileMatrix(unittest.TestCase):
    """Two sizes by the ways to run Wayslate, with the same names in the repository and on the site."""

    HEAD = ["Size", "Without commands (in a chat)", "With commands: portable (wayslate.pyz)",
            "With commands: installed (wayslate)"]
    GUIDES = ("README.md", "docs/README.md", "docs/cli.md")

    def test_the_start_page_and_the_quickstart_show_one_table_of_size_by_way_to_run(self):
        for name in ("site/index.html", "site/src/pages/quickstart.html"):
            page = (ROOT / name).read_text(encoding="utf-8")
            tables = [table for table in re.findall(r"<table[^>]*>.*?</table>", page, re.S) if "<strong>Lite</strong>" in table]
            with self.subTest(name):
                self.assertEqual(len(tables), 1)
                head, *rows = [[re.sub(r"<[^>]+>", "", cell) for cell in re.findall(r"<t[hd](?: [^>]*)?>(.*?)</t[hd]>", row, re.S)]
                               for row in re.findall(r"<tr[^>]*>(.*?)</tr>", tables[0], re.S)]
                self.assertEqual(head, self.HEAD)
                self.assertEqual([len(row) for row in rows], [4, 4])
                for (size, chat, portable, installed), label in zip(rows, ("Lite", "Full")):
                    self.assertTrue(size.startswith(label))
                    self.assertIn("Paste", chat)
                    self.assertEqual(portable, f"python3 wayslate.pyz {installed.removeprefix('wayslate ')}")
                    self.assertEqual("--profile lite" in installed, label == "Lite")

    def test_the_repository_guides_show_the_same_table(self):
        for name in self.GUIDES:
            tables = re.findall(r"^\| Size \|.*\n(?:\|.*\n)+", (ROOT / name).read_text(encoding="utf-8"), re.M)
            with self.subTest(name):
                self.assertEqual(len(tables), 1)
                head, _, *rows = [[re.sub(r"\[([^\]]*)\]\([^)]*\)|[`*]", r"\1", cell).strip() for cell in line.strip("|").split("|")]
                                  for line in tables[0].splitlines()]
                self.assertEqual(head, self.HEAD)
                self.assertEqual([len(row) for row in rows], [4, 4])
                for (size, chat, portable, installed), label in zip(rows, ("Lite", "Full")):
                    self.assertTrue(size.startswith(label))
                    self.assertIn(f"{label} Web prompt", chat)
                    self.assertTrue(installed.startswith(portable.replace("python3 wayslate.pyz", "wayslate")), installed)
                    self.assertEqual("--profile lite" in portable, label == "Lite")

    def test_portable_names_only_the_single_file(self):
        """A chat runs without commands. Its two texts are the Full Web prompt and the Lite Web prompt."""
        retired = re.compile(r"(?:wayslate|lite) portable|portable (?:prompt|starter|way to use|\(recommended)|in a chat, portable"
                             r"|chat has no commands|it has no commands", re.I)
        names = (*self.GUIDES, "START_WITH_AI.md", "docs/features-matrix.md", "core/STORAGE_CONNECTORS.md",
                 "core/EXECUTION_TOPOLOGY.md", "tools/wayslate/help_cmd.py", "site/index.html", "site/llms.txt", "site/src/nav.json")
        for page in (*(ROOT / name for name in names), *sorted((ROOT / "site/src/pages").glob("*.html"))):
            with self.subTest(page.name):
                text = re.sub(r"</?(?:strong|em|code)>|[`*]", "", page.read_text(encoding="utf-8"))
                self.assertEqual(retired.findall(text), [])

    def test_no_public_page_recommends_a_1b_model(self):
        pages = [ROOT / "README.md", *(ROOT / "docs").glob("*.md"), ROOT / "site/index.html", ROOT / "site/llms.txt",
                 *(ROOT / "site/docs").glob("*.md")]
        for page in pages:
            with self.subTest(page.name):
                self.assertIsNone(re.search(r"\b1B(?: to |-)4B\b", page.read_text(encoding="utf-8")))


@unittest.skipUnless(shutil.which("node"), "Node required to run the copy button's code")
class TestCopiedCommands(unittest.TestCase):
    def copied(self, *sources):
        function = re.search(r"^  function shellCommands\(source\) \{.*?^  \}", (ROOT / "site/js/app.js").read_text(encoding="utf-8"),
                             re.S | re.M)[0]
        script = f"{function}\nconsole.log(JSON.stringify({json.dumps(sources)}.map(shellCommands)));"
        return json.loads(subprocess.check_output(["node", "-e", script], text=True, encoding="utf-8"))

    def test_comments_are_left_out_and_arguments_are_kept(self):
        self.assertEqual(self.copied(
            "# One\nwayslate check .\n\n# Two\nwayslate doctor .",
            "pipx upgrade wayslate   # or: uv\nwayslate upgrade",
            "wayslate slice A.md --section \"#3\" # last",
            "wayslate learn x -m 'issue # 4'",
            "echo a#b $# \\# \"it's # here\"",
            "wayslate check .  # end\n# only a note",
        ), [
            "wayslate check .\n\nwayslate doctor .",
            "pipx upgrade wayslate\nwayslate upgrade",
            "wayslate slice A.md --section \"#3\"",
            "wayslate learn x -m 'issue # 4'",
            "echo a#b $# \\# \"it's # here\"",
            "wayslate check .",
        ])

    def test_every_shell_example_with_a_comment_is_marked(self):
        block = re.compile(r'<div class="code-block[^"]*"([^>]*)>\s*<div class="code-head">.*?<pre[^>]*><code>(.*?)</code>', re.S)
        for page in sorted((ROOT / "site/src/pages").glob("*.html")):
            for attributes, code in block.findall(page.read_text(encoding="utf-8")):
                shell = re.search(r"^(?:wayslate|pipx|uv|pip|python3|clients/genx/genx) ", code, re.M)
                with self.subTest(page=page.stem, code=code[:60]):
                    if shell and re.search(r"(?:^|\s)# ", code):
                        self.assertIn("data-shell", attributes)
                    if "data-shell" in attributes:
                        self.assertNotIn("&lt;&lt;", code)  # a "#" line of a here-document is text, not a comment


if __name__ == "__main__":
    unittest.main()
