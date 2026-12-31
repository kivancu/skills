"""Check the paths users actually follow in the catalog and installed folders."""

import json
import re
import subprocess
import sys
import unittest

from support import ROOT, SKILLS

ALL_SKILLS = (*SKILLS, "pqc-audit")
REVIEW_SKILLS = ("what-breaks", "pattern-miner", "team-memory")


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
        for name in ALL_SKILLS:
            item = entries[name]
            folder = (ROOT / item["source"]).resolve()
            self.assertEqual(folder, ROOT / "skills" / name)
            roots = [(folder / p).resolve() for p in item["skills"]]
            self.assertEqual(roots, [folder])
            self.assertTrue((folder / "SKILL.md").is_file())
            self.assertFalse((folder / "evals").exists())
            self.assertFalse(any(p.is_symlink() for p in folder.rglob("*")))

    def test_documentation_links_resolve_inside_install(self):
        for base in [ROOT, *(ROOT / "skills" / name for name in ALL_SKILLS)]:
            pages = (
                [
                    ROOT / "README.md",
                    ROOT / "evals/README.md",
                    *(ROOT / "examples").rglob("*.md"),
                ]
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

        for name in ALL_SKILLS:
            for file in (ROOT / "skills" / name).rglob("*.py"):
                with self.subTest(file=file):
                    ast.parse(
                        file.read_text(encoding="utf-8"),
                        filename=str(file),
                        feature_version=(3, 8 if name == "pqc-audit" else 10),
                    )

    def test_shared_logic_stays_identical_in_standalone_installs(self):
        for script in ["provenance.py", "receivers.py"]:
            copies = {
                (ROOT / "skills" / name / "scripts" / script).read_bytes()
                for name in REVIEW_SKILLS
            }
            self.assertEqual(len(copies), 1, script)

    def test_eval_inventory_and_separate_activation_graders(self):
        cases = json.loads((ROOT / "evals/cases.json").read_text())
        self.assertEqual(set(cases), {*REVIEW_SKILLS, "pqc-audit"})
        for name, case in cases.items():
            self.assertNotIn(name, case["prompt"])
            self.assertTrue(case["near_miss"] and case["checks"])
        for phase in ["phase-a-finds-planted-issues", "phase-b-plans-from-findings"]:
            folder = ROOT / "evals/pqc-audit" / phase
            self.assertTrue((folder / "case.yaml").is_file())
            self.assertTrue((folder / "place-files.sh").is_file())
            graders = [g.read_text() for g in (folder / "graders").glob("*.md")]
            self.assertTrue(any("type: llm" in g for g in graders))
            activation = next(g for g in graders if "type: tool_used" in g)
            pattern = re.search("input_match: '(.+)'", activation).group(1)
            self.assertRegex('{"skill":"pqc-review:pqc-audit"}', pattern)
            self.assertNotRegex('{"skill":"pqc-review:what-breaks"}', pattern)
