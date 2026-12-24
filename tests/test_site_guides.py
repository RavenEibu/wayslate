"""Exercise the published examples and check the wiki against the shipped kit."""
import html
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

from tests._env import isolated_env
from tools.storage_connector import validate_connector_manifest

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(shutil.which("node"), "Node required to read the browser corpus")
class SiteGuides(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        script = """
          global.window = {};
          require('./site/js/docs-data.js');
          console.log(JSON.stringify(window));
        """
        data = json.loads(subprocess.check_output(["node", "-e", script], cwd=ROOT))
        cls.pages = {k: v["html"] for k, v in data["WAYSLATE_DOCS_PAGES"].items()}
        cls.nav = [item["id"] for group in data["WAYSLATE_DOCS_NAV"] for item in group["items"]]

    def test_navigation_and_procedure_sources(self):
        self.assertCountEqual(self.pages.keys(), self.nav)
        for page, body in self.pages.items():
            keys = re.findall(r'data-entry="([^"]+)"', body)
            self.assertEqual(len(keys), len(set(keys)), page)
            for target in re.findall(r'href="#([^"]+)"', body):
                name, _, slug = target.partition("/")
                self.assertIn(name, self.pages, page)
                if slug:  # a heading that pins its slug, or a row with its own bookmark
                    self.assertRegex(self.pages[name], rf'data-(?:slug|entry)="{re.escape(slug)}"', page)
        for page, patterns in {
            "skills-active": ["modules/*/skills/*/SKILL.md"],
            "skills-catalog": ["modules/skills-learning/catalog/**/SKILL.md"],
            "tools-reference": ["tools/*.py", "modules/team/tools/*.py"],
        }.items():
            expected = [f.relative_to(ROOT).as_posix() for pattern in patterns for f in ROOT.glob(pattern)]
            links = re.findall(r'href="https://github.com/RavenEibu/wayslate/blob/main/([^"]+)"', self.pages[page])
            self.assertCountEqual(expected, links, page)
            self.assertEqual(len(expected), self.pages[page].count("data-entry="))
        for entry in self.pages["skills-active"].split("<section data-entry=")[1:]:
            body = entry.partition("</section>")[0]
            self.assertIn("data-copy", body)
            self.assertIn("Check the result.", body)

    def parse(self, examples):
        """Parse each example with the real parser, without running it, and return the CLI's help."""
        # Capture the real parser before dispatch. Even write examples must only be parsed.
        script = """
import argparse, json, shlex, sys
from unittest.mock import patch
sys.path.insert(0, "tools")
from wayslate.__main__ import main
with patch.object(argparse.ArgumentParser, "parse_args", autospec=True, side_effect=SystemExit) as parse:
    try:
        main()
    except SystemExit:
        parser = parse.call_args.args[0]
for example in json.load(sys.stdin):
    parser.parse_args(shlex.split(example))
print(parser.format_help())
"""
        return subprocess.check_output([sys.executable, "-c", script], cwd=ROOT,
                                       env=isolated_env(self.enterContext(tempfile.TemporaryDirectory())),
                                       input=json.dumps(examples), text=True)

    def test_cli_examples(self):
        examples = re.findall(r'<code class="cli-example">wayslate ([^<]+)</code>', self.pages["cli-reference"])
        help_text = self.parse(examples)
        commands = re.findall(r"^    ([a-z-]+)\s", help_text, re.M)
        self.assertCountEqual(commands, re.findall(r'data-entry="([^"]+)"', self.pages["cli-reference"]))
        self.assertCountEqual(commands, [example.split()[0] for example in examples])

    def test_shell_blocks_and_rules_actions_parse(self):
        examples = []
        for body in self.pages.values():
            for block in re.findall(r'<div class="code-block" data-shell>.*?<pre><code>(.*?)</code>', body, re.S):
                lines = html.unescape(re.sub(r"(?m)(?:^|\\s+)# .*$", "", block)).splitlines()
                examples += [line.removeprefix("wayslate ").split(" > ")[0] for line in lines if line.startswith("wayslate ")]
        actions = self.pages["cli-reference"].split('data-slug="rules-actions"')[1].split("</table>")[0]
        rules = [html.unescape(e) for e in re.findall(r"<code>wayslate (rules [a-z-]+[^<]*)</code>", actions)]
        self.assertGreater(len(rules), 6)
        self.parse(examples + rules)

    def test_mcp_arguments(self):
        rpc = '{"jsonrpc":"2.0","id":1,"method":"tools/list"}\n'
        reply = subprocess.check_output([sys.executable, "tools/bin/wayslate", "mcp"],
                                        cwd=ROOT, input=rpc, text=True,
                                        env=isolated_env(self.enterContext(tempfile.TemporaryDirectory())))
        schemas = {t["name"]: t["inputSchema"] for t in json.loads(reply)["result"]["tools"]}
        rows = re.findall(r'<tr data-entry="(wayslate_\w+)">.*?<code>({.*?})</code>', self.pages["mcp-integration"])
        self.assertCountEqual(schemas.keys(), [name for name, _ in rows])
        for name, raw in rows:
            args = json.loads(html.unescape(raw))
            self.assertLessEqual(set(schemas[name].get("required", [])), args.keys(), name)
            self.assertLessEqual(args.keys(), schemas[name]["properties"].keys(), name)

    def test_connector_examples(self):
        for name in ("storage-git", "storage-gdrive", "storage-local"):
            raw = re.search(r"<pre><code>({.*?})</code>", self.pages[name], re.S)[1]
            self.assertEqual(validate_connector_manifest(json.loads(html.unescape(raw))), [], name)

    def test_documented_connector_check_detects_an_invalid_manifest(self):
        guide = self.pages["storage-local"]
        self.assertIn("wayslate doctor ~/Documents/studio-context", guide)
        raw = re.search(r"<pre><code>({.*?})</code>", guide, re.S)[1]
        manifest = json.loads(html.unescape(raw))
        with tempfile.TemporaryDirectory() as tmp:
            manifest.pop("root_locator")
            (Path(tmp) / "storage-connector.json").write_text(json.dumps(manifest), encoding="utf-8")
            result = subprocess.run([sys.executable, "tools/bin/wayslate", "doctor", tmp],
                                    cwd=ROOT, env=isolated_env(Path(tmp) / "sandbox"), capture_output=True, text=True)
            self.assertEqual(result.returncode, 1)
            self.assertIn("STORAGE_CONNECTOR_INVALID", result.stdout)
            self.assertIn("root_locator", result.stdout)

    @unittest.skipUnless(os.name == "posix" and shutil.which("bash"), "POSIX shell examples")
    def test_tutorial_and_thread_commands(self):
        examples = dict(re.findall(r'data-example="(\w+)".*?<pre><code>(.*?)</code>',
                                   "\n".join(self.pages.values()), re.S))
        with tempfile.TemporaryDirectory() as tmp:
            env = isolated_env(tmp)
            env["PATH"] = str(ROOT / "tools/bin") + os.pathsep + env["PATH"]
            # Keep the same shell variables as a reader copying the blocks in sequence.
            script = "set -eu\n"
            for key in ("demo", "setup", "query", "check", "stale", "recover", "thread", "billing"):
                snippet = html.unescape(examples[key])
                if key == "stale":
                    snippet += ' && exit 99 || test "$?" -eq 1'
                script += f"echo BEGIN-{key}\n{snippet}\n"
            result = subprocess.run(["bash", "-c", script], cwd=ROOT, env=env, text=True,
                                    capture_output=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            output = result.stdout
            self.assertIn("WAYSLATE_CHECK=PASS", output)
            self.assertIn('"citations_valid": true', output.split("BEGIN-stale")[0])
            self.assertIn('"citations_valid": false', output.split("BEGIN-stale")[1])
            self.assertIn("on Monday", output.split("BEGIN-recover")[1])
            self.assertIn('"status": "PAUSED"', output)
            self.assertIn('"status": "ACTIVE"', output)
            self.assertIn("TASK=tasks/invoice-idempotency/current.md", output)


class ReleaseLinks(unittest.TestCase):
    def test_release_and_local_targets(self):
        import tomllib
        version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
        for name in ("index.html", "docs.html", "js/docs-data.js"):
            source = ROOT / "site" / name
            body = source.read_text(encoding="utf-8")
            self.assertIn(version, body)
            if name.endswith(".html"):
                for target in re.findall(r'(?:href|src)="([^"#?]+)', body):
                    self.assertFalse(target.startswith("/"), f"Root-absolute target {target} breaks /wayslate/ Pages")
                    if ":" not in target:
                        self.assertTrue((source.parent / target).exists(), target)

    def test_prerendered_site_build_redirects_budgets_and_packaging(self):
        res = subprocess.run([sys.executable, "tools/site/build.py", "--check"], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

        llms = (ROOT / "site/llms.txt").read_text(encoding="utf-8")
        llms_full = (ROOT / "site/llms-full.txt").read_text(encoding="utf-8")
        sitemap = (ROOT / "site/sitemap.xml").read_text(encoding="utf-8")
        self.assertLessEqual(len(llms), 8000)
        self.assertLessEqual(len(llms_full), 50000)
        self.assertNotIn("<lastmod>", sitemap)
        self.assertIn("https://raveneibu.github.io/wayslate/docs.html", sitemap)

        docs_dir = ROOT / "site/docs"
        html_files = sorted(docs_dir.glob("*.html"))
        self.assertGreaterEqual(len(html_files), 33)
        for page_html in html_files:
            body = page_html.read_text(encoding="utf-8")
            md_path = page_html.with_suffix(".md")
            self.assertTrue(md_path.is_file(), f"Missing Markdown alternate for {page_html.name}")
            self.assertIn(f'type="text/markdown" href="{md_path.name}"', body)
            self.assertIn('aria-current="page"', body)
            self.assertNotIn("\u2014", body)
            self.assertNotIn("&mdash;", body)
            self.assertNotIn("\u2014", md_path.read_text(encoding="utf-8"))
            for target in re.findall(r'(?:href|src)="([^"#?]+)', body):
                self.assertFalse(target.startswith("/"), f"Root-absolute target {target} in {page_html.name}")
                if ":" not in target:
                    self.assertTrue((page_html.parent / target).exists(), f"{page_html.name} -> {target}")

        if shutil.which("node"):
            script = "global.window = {}; require('./site/js/docs-data.js'); console.log(JSON.stringify(window.WAYSLATE_LEGACY_REDIRECTS));"
            redirects = json.loads(subprocess.check_output(["node", "-e", script], cwd=ROOT))
            self.assertGreater(len(redirects), 100)
            for key, dest in redirects.items():
                file_part, _, anchor = dest.partition("#")
                target_file = docs_dir / file_part
                self.assertTrue(target_file.is_file(), f"Broken legacy redirect {key} -> {dest}")
                if anchor:
                    self.assertIn(f'id="{anchor}"', target_file.read_text(encoding="utf-8"), f"Missing anchor {key} -> {dest}")

        # Verify site generator never leaks into setup.py wheel data files or zipapp
        import importlib.util
        spec = importlib.util.spec_from_file_location("wayslate_setup_check", ROOT / "setup.py")
        # Inspect setup.py's collect_data_files logic without invoking setuptools.setup()
        setup_src = (ROOT / "setup.py").read_text(encoding="utf-8")
        self.assertIn('glob("*.py")', setup_src)
        self.assertIn("prune tools/site", (ROOT / "MANIFEST.in").read_text(encoding="utf-8"))
        import zipfile
        with tempfile.TemporaryDirectory() as tmp:
            pyz = Path(tmp) / "wayslate.pyz"
            subprocess.run([sys.executable, "tools/build_zipapp.py", "--output", str(pyz)], cwd=ROOT, check=True, capture_output=True)
            with zipfile.ZipFile(pyz) as zf:
                leaked = [n for n in zf.namelist() if "tools/site" in n or "build_site" in n]
                self.assertEqual(leaked, [], f"Site builder leaked into zipapp: {leaked}")
