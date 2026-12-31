"""Offline checks for a copied Marketing Angles installation and the paired evaluation."""

import json
from itertools import product
import re
import sys
import unittest
from unittest.mock import patch

from support import ROOT, Sandbox

EVAL = ROOT / "evals/marketing-angles"
sys.path.insert(0, str(EVAL))
try:
    import judge
    import report
    import run
finally:
    sys.path.pop(0)


class Installation(Sandbox):
    name = "marketing-angles"

    def test_independent_reference_graph(self):
        files = {p for p in self.install.rglob("*") if p.is_file()}
        interface = self.install / "agents/openai.yaml"
        self.assertIn("$marketing-angles", interface.read_text())
        entry = self.install / "SKILL.md"
        self.assertIn("\nname: marketing-angles\n", entry.read_text())
        seen = {interface}
        pending = [entry]
        while pending:
            page = pending.pop()
            if page in seen:
                continue
            seen.add(page)
            if page == self.install / "scripts/prices.py":
                continue
            self.assertEqual(page.suffix, ".md")
            text = page.read_text()
            self.assertNotRegex(
                text,
                r"/Users/|/private/tmp/|[A-Za-z]:\\Users\\|sk-[a-zA-Z0-9_-]{20,}|BEGIN PRIVATE KEY|holdout\.json",
            )
            for target in re.findall(r"\]\(([^)\s]+)\)", text):
                if target.startswith("https://"):
                    continue
                path, _, fragment = target.partition("#")
                dest = (page.parent / path).resolve() if path else page
                with self.subTest(link=target):
                    self.assertTrue(dest.is_relative_to(self.install))
                    self.assertIn(dest, files)
                    if fragment:
                        titles = re.findall(r"^#+ (.+)$", dest.read_text(), re.M)
                        self.assertIn(
                            fragment, [t.lower().replace(" ", "-") for t in titles]
                        )
                    pending.append(dest)
        self.assertEqual(
            files, seen, "Only referenced docs and the interface belong in the install"
        )

    def test_one_research_record_and_two_development_cases_per_card(self):
        refs = self.install / "references"
        catalog = refs.joinpath("selection.md").read_text()
        links = re.findall(r"\[(\d\d) [^]]+\]\((\w+\.md)#(\d\d)\)", catalog)
        expected = [f"{n:02}" for n in range(1, 21)]
        self.assertEqual([number for number, _, _ in links], expected)
        entries = {}
        for name in {file for _, file, _ in links}:
            for section in re.split(r"^## ", (refs / name).read_text(), flags=re.M)[1:]:
                code, body = section.split("\n", 1)
                self.assertNotIn(code, entries)
                entries[code] = name
                source, remainder = body.split("**Product check.**")
                self.assertIn(f"/photo/{int(code)})", source)
                self.assertGreaterEqual(source.count("](https://"), 2)
                parts = re.split(r"\*\*(?:Use when|Avoid|Draft|Test)\*\*", remainder)
                self.assertEqual(len(parts), 5)
                self.assertTrue(all(p.strip() for p in parts))
                self.assertIn("](https://", parts[0])
        self.assertEqual(entries, {ref: name for _, name, ref in links})
        cases = run.load("development.json")
        self.assertCountEqual(
            [d["id"] for d in cases],
            [f"D{i}{letter}" for i in expected for letter in "ab"]
            + [f"X{i}" for i in range(1, 9)]
            + [f"R{i}" for i in range(1, 13)],
        )

    def test_example_handoff_preserves_claims_and_actions(self):
        text = (self.install / "references/evidence.md").read_text()
        brief = json.loads(text.split(chr(96) * 3 + "json\n")[1].split(chr(96) * 3)[0])
        facts = {f["id"] for f in brief["facts"] if f["source"]}
        ideas = {a["id"]: set(a["proof"]) for a in brief["angles"]}
        assets = {a["id"]: a for a in brief["assets"]}
        for asset in assets.values():
            self.assertTrue(asset["cta"] and asset["destination"])
            self.assertTrue(set(asset["facts"]) <= ideas[asset["angle"]] <= facts)
        for step in brief["steps"]:
            self.assertIn(step["asset"], assets)
            self.assertTrue(step["stop"] and step["error"])
        self.assertIn(brief["test"]["candidate"], assets)
        self.assertEqual(brief["brief"]["goal"], brief["test"]["outcome"])

    def test_localized_workshop_keeps_total_and_date(self):
        text = (self.install / "examples/workshop.md").read_text()
        turkish, english = [
            s for s in text.splitlines() if s.startswith("> ") and "900" in s
        ]
        self.assertRegex(turkish, "12 Mayıs.*900 TL")
        self.assertRegex(english, "12 May.*TRY 900")
        self.assertIn("14.00–16.00 TSİ", text)
        self.assertIn("2 to 4 pm Istanbul", english)


class PriceChecks(Sandbox):
    name = "marketing-angles"
    script = "scripts/prices.py"
    flags = ("--same-scope", "--same-tax", "--all-fees")

    def quote(self, monthly, annual, *flags):
        return json.loads(self.cli(monthly, annual, *flags).stdout)

    def test_holds_comparison_when_one_or_more_checks_are_unknown(self):
        self.assertEqual(self.quote("400", "4200")["status"], "hold")
        for missing in self.flags:
            args = [arg for arg in self.flags if arg != missing]
            actual = self.quote("400", "4200", *args)
            self.assertEqual(
                actual, {"status": "hold", "missing": [missing[2:].replace("-", "_")]}
            )

    def test_savings_premiums_zero_and_rounding(self):
        for m, y, state, delta, rate in (
            ("300", "3000", "saving", "600", "16.7"),
            ("19", "199", "saving", "29", "12.7"),
            ("0", "90", "premium", "90", None),
            ("20", "270", "premium", "30", "12.5"),
            ("25", "300", "equal", "0", "0.0"),
            ("1", "0", "saving", "12", "100.0"),
            ("100", "0.01", "saving", "1199.99", None),
            ("100", "1199.99", "saving", "0.01", None),
            ("1.25", "14.25", "saving", "0.75", "5.0"),
        ):
            with self.subTest(monthly=m, annual=y):
                result = self.quote(m, y, *self.flags)
                self.assertEqual(
                    (result["status"], result["difference"], result["percent"]),
                    (state, delta, rate),
                )
                self.assertEqual(result["annual_upfront"], y)

    def test_invalid_money_never_becomes_a_price(self):
        for bad in ("-5", "NaN", "2e3", "3,000", "1.11111", "Infinity"):
            self.cli(bad, "99", *self.flags, fail=True)


class Experiment(unittest.TestCase):
    def test_balanced_independent_prompts(self):
        cases = run.load("holdout.json")
        self.assertCountEqual(
            [(c["sector"], c["task"], c["locale"]) for c in cases],
            list(
                product(
                    ("b2b", "retail", "services", "subscription"),
                    ("create", "learn", "audit"),
                    ("tr", "en"),
                )
            ),
        )
        self.assertEqual(len({c["product"] for c in cases}), 24)
        dev = run.load("development.json") + json.loads(
            (ROOT / "tests/marketing_angles/boundaries.json").read_text()
        )
        self.assertEqual(
            len({c["prompt"] for c in [*cases, *dev]}), len(cases) + len(dev)
        )
        jobs = run.agenda("holdout")
        self.assertEqual(len(set(k for k, _, _ in jobs)), 144)
        self.assertEqual(sum(m == "on" for _, _, m in jobs[::2]), 36)
        for (a, x, m), (b, y, n) in zip(jobs[::2], jobs[1::2]):
            name = a.rsplit("-", 1)[0]
            self.assertEqual(name, b.rsplit("-", 1)[0])
            self.assertEqual(x, y)
            self.assertEqual({m, n}, {"off", "on"})
            self.assertNotEqual(
                judge.order(name, "creative"), judge.order(name, "evidence")
            )
            self.assertNotIn("marketing-angles", x)

    def test_control_and_treatment_use_clean_projects(self):
        locations = []

        def inspect(cmd, cwd, **kwargs):
            self.assertFalse(any(loc.exists() for loc in locations))
            locations.append(cwd)
            folder = cwd / ".claude/skills/marketing-angles"
            if folder.exists():
                self.assertEqual(
                    (folder / "SKILL.md").read_bytes(),
                    (run.PACKAGE / "SKILL.md").read_bytes(),
                )
                self.assertFalse((folder / "evals").exists())
            skills = ["marketing-angles"] if folder.exists() else []
            events = [
                {"subtype": "init", "skills": skills, "model": run.MODEL},
                {"type": "result", "result": "first answer", "num_turns": 1},
            ]
            return run.subprocess.CompletedProcess(
                cmd, 0, "\n".join(map(json.dumps, events)), ""
            )

        with patch.object(run.subprocess, "run", side_effect=inspect) as mock:
            for mode in ["on", "off", "route", "judge"]:
                self.assertNotIn("error", run.invoke("brief", mode))
            on, off, route, review = [c.args[0] for c in mock.call_args_list]
            self.assertEqual(on[:-1], off[:-1])
            self.assertEqual(route, off)
            self.assertTrue(on[-1].endswith(off[-1]))
            self.assertEqual(review[review.index("--tools") + 1], "")
        self.assertFalse(any(loc.exists() for loc in locations))

    def test_scoring_cannot_average_away_a_missing_requirement(self):
        def grade():
            return {
                "scores": [3] * 6,
                "critical": "",
                "question": False,
                "coverage": True,
            }

        votes = {
            role: {"A": grade(), "B": grade(), "vote": "A", "why": "check"}
            for role in report.ROLES
        }
        name = "pair"
        treatment = next(
            k for k, v in judge.order(name, "creative").items() if v == "on"
        )
        self.assertEqual(report.combine(name, votes)["preference"], 0)
        for bad in (
            {"coverage": False},
            {"scores": [0] + [3] * 5},
            {"critical": "false proof"},
            {"question": True},
        ):
            votes["creative"][treatment] = {**grade(), **bad}
            result = report.combine(name, votes)
            self.assertFalse(result["on"]["usable"])
            self.assertTrue(result["off"]["usable"])
        with self.assertRaises(ValueError):
            judge.decode(
                json.dumps(
                    {**votes["creative"], "A": {**grade(), "scores": [True] * 6}}
                )
            )

    def test_majority_and_preference_are_separate(self):
        def answer(ok):
            return {
                "usable": ok,
                "means": [2] * 6,
                "coverage": True,
                "question": False,
                "flags": [],
            }

        rows = [
            {
                "case": {"id": "case"},
                "pair": str(i),
                "on": answer(i != 0),
                "off": answer(i == 0),
                "preference": pref,
                "votes": [pref, pref],
            }
            for i, pref in enumerate([-1, 1, 0])
        ]
        stats = report.summarize(rows)
        self.assertEqual(stats["brief_wtl"], [0, 1, 0])
        self.assertEqual([stats[m]["brief_pass"] for m in report.ARMS], [0, 1])
        with self.assertRaises(ValueError):
            report.summarize(rows[:2])

    def test_session_rejects_an_unmatched_prompt(self):
        data = {
            "key": "a",
            "mode": "off",
            "model": run.MODEL,
            "registered": False,
            "prompt_sha256": "other",
        }
        with self.assertRaisesRegex(ValueError, "input mismatch"):
            report.check_session(data, "a", "off", "brief")


class RecordedComparison(unittest.TestCase):
    def test_rejected_run_is_reproducible_and_separate(self):
        data = EVAL / "previous"
        records = [
            json.loads(x) for x in (data / "recorded.jsonl").read_text().splitlines()
        ]
        pairs, sessions = report.evaluate(records, previous=True)
        stats = report.totals(pairs, sessions)
        self.assertFalse(stats["model_gate"])
        next_set = [
            json.loads(x)
            for x in (EVAL / "second/recorded.jsonl").read_text().splitlines()
        ]
        later, uses = report.evaluate(next_set, previous="second")
        self.assertFalse(report.totals(later, uses)["model_gate"])
        products = {p["case"]["product"] for p in later + pairs}
        self.assertEqual(len(products), 48)
        self.assertTrue(
            products.isdisjoint(d["product"] for d in run.load("holdout.json"))
        )
        old = {p["case"]["product"] for p in pairs}
        self.assertTrue(
            old.isdisjoint({d["product"] for d in run.load("holdout.json")})
        )
        with self.assertRaisesRegex(ValueError, "Different package"):
            report.evaluate(records)

    def test_replaying_a_vote_against_a_modified_answer_fails(self):
        records = [json.loads(x) for x in report.RECORDING.read_text().splitlines()]
        records[1]["data"]["result"] += " extra"
        with self.assertRaisesRegex(ValueError, "input mismatch"):
            report.evaluate(records)

    def test_model_comparison_has_complete_matching_pairs(self):
        data = [json.loads(x) for x in report.RECORDING.read_text().splitlines()]
        pairs, sessions = report.evaluate(data)
        stats = report.totals(pairs, sessions)
        self.assertEqual(stats["all"]["pairs"], 72)
        self.assertEqual(stats["usage"]["on"]["invocations"], 72)
        self.assertEqual(stats["usage"]["off"]["invocations"], 0)
        self.assertTrue(stats["model_gate"])
        pairs[0]["on"]["flags"] = ["false proof"]
        self.assertFalse(report.totals(pairs, sessions)["model_gate"])
