"""Check the paths users actually follow in the catalog and installed folders."""

import json
import re
import subprocess
import sys
import unittest

from support import ROOT, SKILLS


class Packages(unittest.TestCase):
    def test_review_examples_reproduce_the_published_outputs(self):
        for folder, script, out in (
            ("examples", "checkout.py", "pull-request.md"),
            ("skills/what-breaks/examples", "demo.py", "impact.md"),
        ):
            with self.subTest(script=script):
                example = ROOT / folder
                text = subprocess.check_output(
                    [sys.executable, "-IBS", example / script], text=True, timeout=25
                )
                self.assertEqual(text, (example / out).read_text(encoding="utf-8"))

    def test_marketplace_resolves_independent_skill_directories(self):
        market = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text())
        entries = {p["name"]: p for p in market["plugins"]}
        self.assertEqual(len(entries), len(market["plugins"]))
        self.assertIn("pqc-audit", entries)
        for name in SKILLS:
            item = entries[name]
            folder = (ROOT / item["source"]).resolve()
            self.assertEqual(folder, ROOT / "skills" / name)
            roots = [(folder / p).resolve() for p in item["skills"]]
            self.assertEqual(roots, [folder])
            self.assertTrue((folder / "SKILL.md").is_file())
            self.assertFalse(any(p.is_symlink() for p in folder.rglob("*")))

    def test_documentation_links_resolve_inside_install(self):
        for base in [ROOT, *(ROOT / "skills" / name for name in SKILLS)]:
            pages = (
                [ROOT / "README.md", *(ROOT / "examples").rglob("*.md")]
                if base == ROOT
                else list(base.rglob("*.md"))
            )
            for page in pages:
                for target in re.findall(
                    r"\]\(([^)\s]+)\)", page.read_text(encoding="utf-8")
                ):
                    if target.startswith(("https://", "#")):
                        continue
                    with self.subTest(page=page, target=target):
                        dest = (page.parent / target.split("#")[0]).resolve()
                        self.assertTrue(dest.is_relative_to(base))
                        self.assertTrue(dest.exists())

    def test_cli_scripts_use_portable_python_syntax(self):
        import ast

        for name in SKILLS:
            for file in (ROOT / "skills" / name).rglob("*.py"):
                with self.subTest(file=file):
                    ast.parse(
                        file.read_text(encoding="utf-8"),
                        filename=str(file),
                        feature_version=(3, 10),
                    )
