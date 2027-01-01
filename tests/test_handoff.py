"""Run the three installed folders in isolation and exchange explicit artifacts."""

import json
import shutil
import subprocess
import sys

from support import ROOT, Sandbox


class Recall(Sandbox):
    name = "team-memory"
    script = "scripts/memory.py"

    def mem(self, command, *args, fail=False):
        return self.cli(command, "--repo", self.repo, *args, fail=fail)

    def capture(self, **updates):
        note = dict(
            id="once",
            summary="One payment per order",
            body="Timeouts may settle later.",
            source="Review 12",
            topics=["payment"],
            paths=["src/checkout/**"],
            review_by="2001-01-01",
        )
        note.update(updates)
        self.mem("capture", "--input", self.json_file("note.json", note), "--write")

    def test_two_moves_then_later_edit_and_reuse_of_original(self):
        self.git("init", "-q")
        old = "src/checkout/browser.py"
        self.write(old, "def send():\n    return False\n")
        self.capture()
        self.commit("baseline")
        self.git("mv", old, "middle.py")
        self.commit("move once")
        self.git("mv", "middle.py", "current.py")
        self.commit("move twice")
        self.write("current.py", "def send():\n    return True\n")
        looked = json.loads(self.mem("diff", "--json").stdout)
        self.assertEqual(looked["entries"][0]["id"], "once")
        self.assertEqual(looked["entries"][0]["matched_paths"], ["current.py"])
        self.assertIn(old, self.mem("doctor", "--strict", fail=True).stdout)
        self.assertFalse(
            json.loads(self.mem("diff", "--json", "--rename-depth", "0").stdout)[
                "entries"
            ]
        )
        self.write(old, "unrelated=1\n")
        self.assertFalse(json.loads(self.mem("diff", "--json").stdout)["entries"])

    def test_rule_check_and_review_age_are_independent(self):
        self.write(
            "src/checkout/file.py",
            "client.charge(order)\nclient.charge(order, key=key)\nclient.charge(order, **opts)\n",
        )
        self.capture(
            rule={"kind": "require_keyword", "call": "client.charge", "keyword": "key"}
        )
        report = json.loads(self.mem("check", "--json", "--strict", fail=True).stdout)
        self.assertEqual([c["line"] for c in report["checks"]], [1])
        self.assertTrue(report["warnings"])
        self.assertIn("review due", report["entries"][0]["flags"])
        self.assertIn("Review 12", self.mem("onboard").stdout)
        self.assertIn("One payment per order", self.mem("onboard").stdout)
        self.write("src/checkout/file.py", "client.charge(order, key=key)\n")
        self.assertFalse(json.loads(self.mem("check", "--json").stdout)["checks"])

    def test_unapproved_or_conflicted_rules_are_not_applied(self):
        self.write("src/checkout/app.js", "client.charge(order)\n")
        rule = dict(
            kind="replace_call", call="client.charge", replacement="client.charge_once"
        )
        self.capture(rule=rule, teams=["api", "ops"])
        self.capture(id="different", conflicts_with=["once"], rule=rule)
        data = json.loads(self.mem("check", "--json").stdout)
        self.assertFalse(data["checks"])
        self.assertTrue(
            all(any("conflict" in f for f in e["flags"]) for e in data["entries"])
        )

    def test_pr_and_commit_suggestions_never_save_or_run_body(self):
        self.git("init", "-q")
        self.write("orders.py", "state='pending'\n")
        sha = self.commit(
            "Keep timeouts pending\n\nBecause the first request can settle."
        )
        pr = dict(
            number=12,
            title="Keep captures pending",
            body="Noise\n\nBecause timeouts can settle.\n\nMore noise",
            files=[{"path": "orders.py"}],
        )
        pr_file = self.json_file("pr.json", pr)
        for arg, val, ref in [
            ("--pr", pr_file, "PR #12"),
            ("--commit", sha, "Git " + sha),
        ]:
            data = json.loads(self.mem("suggest", arg, val).stdout)
            self.assertEqual(data["paths"], ["orders.py"])
            self.assertIn("Because", data["body"])
            self.assertEqual(data["source"], ref)
            self.assertNotIn("Noise", data["body"])
        secret = "secret=" + "synthetic-invalid-data"
        err = self.mem(
            "suggest",
            "--pr",
            self.json_file("dirty.json", dict(pr, body=secret)),
            fail=True,
        )
        self.assertNotIn(secret, err.stderr)
        self.assertFalse((self.repo / "docs").exists())
        self.assertFalse(self.git("status", "--porcelain"))

    def test_consumers_reject_wrong_schemas_and_unsafe_scopes(self):
        for option in ["--patterns", "--impact"]:
            self.mem(
                "suggest",
                option,
                self.json_file("wrong.json", {"schema": "bogus"}),
                fail=True,
            )
        self.capture()
        self.mem("diff", "--paths", "../escape.py", fail=True)
        self.mem(
            "diff",
            "--impact",
            self.json_file(
                "invalid.json",
                {
                    "schema": "what-breaks/v1",
                    "changed": ["../escape.py"],
                    "impact": {"edges": []},
                },
            ),
            fail=True,
        )
        self.mem("check", "--stale-days", "-1", fail=True)


class Together(Sandbox):
    name = "team-memory"
    script = "scripts/memory.py"

    def setUp(self):
        super().setUp()
        self.git("init", "-q")
        for name in ("pattern-miner", "what-breaks"):
            shutil.copytree(ROOT / "skills" / name, self.root / name / "independent")
        for name in ("web", "app", "card", "bank"):
            self.write(
                f"src/{name}.py",
                "def charge(client, order):\n    return client.charge(order)\n",
            )
        self.commit("four callers")
        for name in ("web", "app", "card"):
            self.write(
                f"src/{name}.py",
                "def charge(client, order):\n    return client.charge(order, key=order.id)\n",
            )
            self.commit("fix: use a stable key")
        self.write(
            "src/bank.py",
            "def charge(client, order):\n    return client.charge(order.copy())\n",
        )

    def other(self, name, script, *args, fail=False):
        cli = self.root / name / "independent" / "scripts" / script
        result = subprocess.run(
            [sys.executable, "-IBS", cli, "--repo", self.repo, *args],
            env=self.env,
            cwd=self.root,
            text=True,
            capture_output=True,
            timeout=30,
        )
        self.assertEqual(result.returncode != 0, fail, result.stderr)
        return result.stdout

    def scan(self, *args):
        script = self.root / "what-breaks/independent/scripts/impact.py"
        return self.cli(
            "scan", "--base", "HEAD", "--repo", self.repo, *args, script=script
        ).stdout

    def mine(self, *args):
        return json.loads(
            self.other(
                "pattern-miner",
                "mine.py",
                "--format",
                "json",
                "--only",
                "fix_commit_pattern",
                *args,
            )
        )

    def test_three_way_exchange_and_fix(self):
        impact = self.json_file("impact.json", json.loads(self.scan()))
        self.assertEqual(
            json.loads(
                self.cli("suggest", "--repo", self.repo, "--impact", impact).stdout
            )["paths"],
            ["src/bank.py"],
        )
        mined = self.mine("--impact", impact)
        hit = mined["candidates"][0]
        self.assertEqual(hit["overlap"], ["src/bank.py"])
        patterns = self.json_file("patterns.json", mined)
        note = json.loads(
            self.cli(
                "suggest",
                "--repo",
                self.repo,
                "--patterns",
                patterns,
                "--paths",
                "src/**",
            ).stdout
        )
        self.assertEqual(note["pattern_id"], hit["id"])
        note["body"] = "One retry must never create two charges."
        note["summary"] = "Pass key=order.id for this payment."
        self.assertFalse((self.repo / "docs").exists())
        self.cli(
            "capture",
            "--repo",
            self.repo,
            "--input",
            self.json_file("approved.json", note),
            "--write",
        )
        result = json.loads(
            self.cli("diff", "--impact", impact, "--json", "--repo", self.repo).stdout
        )
        self.assertEqual(result["checks"][0]["file"], "src/bank.py")
        memory = self.json_file("memory.json", result)
        linked = json.loads(self.scan("--memory", memory, "--patterns", patterns))[
            "context"
        ]
        self.assertEqual(linked["decisions"][0]["id"], note["id"])
        self.assertEqual(
            linked["patterns"][0]["remaining"], [dict(file="src/bank.py", line=2)]
        )
        self.assertEqual(linked["checks"][0]["line"], 2)
        draft = self.scan("--memory", memory, "--patterns", patterns, "--format", "pr")
        self.assertIn("src/bank.py:2", draft)
        self.assertIn("key=order.id", draft)
        mined = self.mine("--impact", impact, "--memory", memory)
        self.assertEqual(mined["candidates"][0]["recorded_in"], [note["id"]])
        self.write(
            "src/bank.py",
            "def charge(client, order):\n    return client.charge(order, key=order.id)\n",
        )
        fixed = json.loads(self.cli("check", "--repo", self.repo, "--json").stdout)
        self.assertEqual(fixed["checks"], [])
        self.assertEqual(self.mine()["candidates"][0]["remaining_count"], 0)
        stale = json.loads(self.scan("--memory", memory, "--patterns", patterns))[
            "context"
        ]
        self.assertFalse(stale["patterns"] or stale["checks"] or stale["decisions"])
        self.assertEqual(len(stale["warnings"]), 2)
        self.cli("diff", "--repo", self.repo, "--impact", impact, fail=True)
        self.cli("suggest", "--repo", self.repo, "--patterns", patterns, fail=True)
        self.other("pattern-miner", "mine.py", "--memory", memory, fail=True)

    def test_legacy_reports_do_not_reintroduce_unverified_claims(self):
        old = self.mine()
        old["provenance"]["files"] = {}
        incomplete = self.json_file("incomplete.json", old)
        self.assertIn(
            "unverified",
            json.loads(self.scan("--patterns", incomplete))["context"]["warnings"][0],
        )
        old.pop("provenance", None)
        report = self.json_file("legacy.json", old)
        linked = json.loads(self.scan("--patterns", report))["context"]
        self.assertFalse(linked["patterns"])
        self.assertIn("unverified", linked["warnings"][0])
        self.assertIn(
            "pattern-miner", self.scan("--patterns", report, "--format", "pr")
        )

    def test_draft_keeps_scope_exclusions_and_new_vs_existing(self):
        item = self.mine()["candidates"][0]
        triage = self.json_file(
            "review.json",
            {item["id"]: dict(decision="accept", ignore_files=["src/web.py"])},
        )
        scoped = self.json_file(
            "scoped.json", self.mine("--paths", "src", "--triage", triage)
        )
        note = json.loads(
            self.cli("suggest", "--repo", self.repo, "--patterns", scoped).stdout
        )
        self.assertEqual(note["paths"], ["src/**"])
        self.assertEqual(note["exclude_paths"], ["src/web.py"])
        self.cli(
            "suggest",
            "--repo",
            self.repo,
            "--patterns",
            scoped,
            "--paths",
            "other/**",
            fail=True,
        )
        self.cli(
            "capture",
            "--repo",
            self.repo,
            "--input",
            self.json_file("reviewed.json", note),
            "--write",
        )
        for p in ("web", "card"):
            self.write(
                f"src/{p}.py",
                "def charge(client, order):\n    return client.charge(order)\n",
            )
        data = json.loads(self.cli("check", "--repo", self.repo, "--json").stdout)
        self.assertEqual(
            {c["file"] for c in data["checks"]}, {"src/card.py", "src/bank.py"}
        )
        mem = self.json_file("memory.json", data)
        current = json.loads(self.scan("--memory", mem))["context"]
        self.assertEqual(
            {c["file"]: c["origin"] for c in current["checks"]},
            {"src/card.py": "introduced", "src/bank.py": "existing"},
        )
        self.assertNotIn("rationale", current["checks"][0])
        replacement = dict(note, id="new-decision", supersedes=note["id"])
        self.cli(
            "capture",
            "--repo",
            self.repo,
            "--input",
            self.json_file("replacement.json", replacement),
            "--write",
        )
        updated = json.loads(self.scan("--memory", mem))["context"]
        self.assertFalse(updated["checks"])
        self.assertIn("stale team-memory", updated["warnings"][0])

    def test_untracked_consumer_has_no_compared_base(self):
        self.write(
            "src/bank.py",
            "def charge(client,order):\n    return client.charge(order.copy())\n",
        )
        self.write(
            "src/new.py",
            "from bank import charge\ncharge(client,order)\nclient.charge(order)\n",
        )
        report = self.json_file("patterns.json", self.mine())
        data = json.loads(self.scan("--patterns", report))
        pattern = data["context"]["patterns"][0]
        by_file = {
            s["file"]: o for s, o in zip(pattern["remaining"], pattern["origins"])
        }
        self.assertEqual(by_file, {"src/bank.py": "existing", "src/new.py": "unknown"})

    def test_imported_call_and_unpacked_keywords_survive_all_three_tools(self):
        prefix = (
            "from shop import payments as api\n"
            "clients = [api.name for api in providers]\n"
        )
        for name in ("app", "web", "desk"):
            self.write(f"pay/{name}.py", prefix + "api.charge(order)\n")
        mobile = self.write(
            "pay/mobile.py", prefix + "api.charge(order, **{'key': order.id})\n"
        )
        self.commit("new gateway")
        for name in ("app", "web", "desk"):
            self.write(f"pay/{name}.py", prefix + "api.charge(order, key=order.id)\n")
            self.commit("fix: pass order key")
        mobile.write_text(prefix + "api.charge(order, **{})\n")
        self.write("pay/other.py", "import battery as api\napi.charge(order)\n")
        patterns = self.mine("--paths", "pay")
        (candidate,) = patterns["candidates"]
        self.assertEqual(candidate["receiver"], "import")
        self.assertEqual(candidate["remaining"], [dict(file="pay/mobile.py", line=3)])
        draft = self.cli(
            "suggest",
            "--repo",
            self.repo,
            "--patterns",
            self.json_file("p.json", patterns),
        )
        self.cli(
            "capture",
            "--repo",
            self.repo,
            "--input",
            self.json_file("rule.json", json.loads(draft.stdout)),
            "--write",
        )
        for expression in ("**{}", "**options"):
            mobile.write_text(prefix + f"api.charge(order, {expression})\n")
            report = json.loads(self.cli("check", "--repo", self.repo, "--json").stdout)
            scan = json.loads(self.scan("--memory", self.json_file("m.json", report)))
            if expression == "**{}":
                self.assertEqual(
                    [c["file"] for c in report["checks"]], ["pay/mobile.py"]
                )
                self.assertEqual(scan["context"]["checks"][0]["origin"], "introduced")
            else:
                self.assertEqual(report["check_status"], "partial")
                self.assertFalse(scan["context"]["checks"])
                self.assertTrue(
                    any("partial" in w for w in scan["context"]["warnings"])
                )

    def test_import_identity_survives_a_reviewed_rule(self):
        for name in ["card", "mobile", "desk", "web"]:
            self.write(f"pay/{name}.py", "import payments as api\napi.charge(order)\n")
        self.write(
            "pay/other.py", "import battery as payments\npayments.charge(order)\n"
        )
        self.write(
            "pay/unresolved.py",
            "def pay(payments,order):\n    payments.charge(order)\n",
        )
        self.commit("new payment service")
        for name in ["card", "mobile", "desk"]:
            self.write(
                f"pay/{name}.py",
                "import payments as api\napi.charge(order, key=order.id)\n",
            )
            self.commit("fix: retry safety")
        report = self.mine("--paths", "pay")
        self.assertEqual(
            report["candidates"][0]["remaining"], [dict(file="pay/web.py", line=2)]
        )
        note = json.loads(
            self.cli(
                "suggest",
                "--repo",
                self.repo,
                "--patterns",
                self.json_file("mine.json", report),
            ).stdout
        )
        self.assertEqual(note["rule"]["binding"], "import")
        self.cli(
            "capture",
            "--repo",
            self.repo,
            "--input",
            self.json_file("approved.json", note),
            "--write",
        )
        data = json.loads(self.cli("check", "--repo", self.repo, "--json").stdout)
        self.assertEqual([c["file"] for c in data["checks"]], ["pay/web.py"])
