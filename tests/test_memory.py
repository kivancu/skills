import json

from support import Sandbox


class Memory(Sandbox):
    name = "team-memory"
    script = "scripts/memory.py"

    def setUp(self):
        super().setUp()
        self.store = self.repo / "docs/memory"
        self.example = json.loads((self.install / "examples/decision.json").read_text())
        self.record = {
            "id": "wait",
            "summary": "Wait for settlement.",
            "source": "ADR 12",
            "body": "The provider can still settle after a timeout.",
            "topics": ["payments"],
            "paths": ["src/payments/**/order.py"],
        }

    def call(self, command, *args, fail=False):
        return self.cli(command, "--repo", self.repo, *args, fail=fail)

    def save(self, record, **opts):
        return self.call(
            "capture",
            "--input",
            self.json_file("request.json", record),
            "--write",
            **opts,
        )

    def query(self, *args, command="recall"):
        return json.loads(self.call(command, *args, "--json").stdout)["entries"]

    def test_disposable_demo(self):
        demo = self.cli(script="examples/demo.py")
        self.assertIn(self.example["summary"], demo.stdout)
        self.assertIn(self.example["risk"], demo.stdout)
        self.assertEqual(list(self.repo.iterdir()), [])

    def test_short_summary_does_not_skip_rules_or_lose_evidence(self):
        self.git("init", "-q")
        rel = "src/payments/order.py"
        self.write(rel, "client.charge(order,key=order.id)\n")
        for i in range(5):
            self.save(dict(self.record, id=f"note-{i}"))
        self.save(
            dict(
                self.record,
                id="retry-key",
                kind="guideline",
                rule=dict(kind="require_keyword", call="client.charge", keyword="key"),
            )
        )
        base = self.commit("record decisions")
        self.write(rel, "client.charge(order)\n")
        for limit in ("1", "5", "6"):
            data = json.loads(
                self.call(
                    "diff", "--strict", "--limit", limit, "--json", fail=True
                ).stdout
            )
            self.assertEqual([c["id"] for c in data["checks"]], ["retry-key"])
            check = data["checks"][0]
            self.assertEqual(
                (check["source"], check["rationale"]), ("ADR 12", self.record["body"])
            )
            self.assertEqual(len(data["entries"]), int(limit))
        self.commit("change")
        history = json.loads(
            self.call("diff", "--base", base, "--head", "HEAD", "--json").stdout
        )
        self.assertEqual(history["check_status"], "historical-only")
        self.assertFalse(history["checks"])
        self.assertFalse(self.git("status", "--porcelain"))

    def test_keyword_unpacking_distinguishes_missing_present_and_unknown(self):
        self.save(
            dict(
                self.record,
                kind="guideline",
                rule=dict(kind="require_keyword", call="client.charge", keyword="key"),
            )
        )
        path = "src/payments/order.py"
        self.write(
            path,
            "client.charge(order, **{})\n"
            "client.charge(order, **{'currency': 'TRY'})\n"
            "client.charge(order, **{**{'key': order.id}})\n"
            "client.charge(order, key=order.id, **options)\n"
            "client.charge(order, **{**options, 'key': order.id})\n"
            "client.charge(order, **{'currency': 'TRY', **options})\n"
            "client.charge(order, **{name: order.id})\n",
        )
        data = json.loads(self.call("check", "--json").stdout)
        self.assertEqual([c["line"] for c in data["checks"]], [1, 2])
        self.assertEqual(data["check_status"], "partial")
        self.assertEqual(len(data["warnings"]), 2)
        for line in (6, 7):
            self.assertTrue(any(f"{path}:{line}" in w for w in data["warnings"]))
        self.write(path, "client.charge(order, **options)\n")
        for command in ("check", "diff"):
            args = ("--paths", path) if command == "diff" else ()
            result = self.call(command, *args, "--strict", "--json", fail=True)
            data = json.loads(result.stdout)
            self.assertEqual(data["checks"], [])
            self.assertEqual(data["check_status"], "partial")
            self.assertIn(self.record["id"], data["warnings"][0])
            self.assertIn("key", data["warnings"][0])
        self.write(path, "client.charge(order, **{'key': order.id})\n")
        clean = json.loads(self.call("check", "--strict", "--json").stdout)
        self.assertEqual(clean["check_status"], "checked")
        self.assertEqual(clean["warnings"], [])

    def test_empty_store_survives_a_fresh_checkout(self):
        self.git("init", "-q")
        self.call("init", "--write")
        self.commit("initialize shared memory")
        clone = self.root / "fresh"
        self.git("clone", "-q", "--local", str(self.repo), str(clone))
        self.assertIn("0 entries", self.cli("doctor", "--repo", clone).stdout)

    def test_preview_capture_and_duplicate_protection(self):
        self.call("init")
        preview = self.call(
            "capture", "--input", self.json_file("request.json", self.example)
        )
        self.assertIn(self.example["summary"], preview.stdout)
        self.assertFalse(self.store.exists())
        self.save(self.example)
        self.call("doctor")
        entry = next(self.store.glob("entries/*/*.md"))
        self.assertIn(self.example["body"], entry.read_text())
        self.assertIn(self.example["risk"], (self.store / "RISKS.md").read_text())
        self.save(dict(self.example, body="replacement"), fail=True)
        self.assertNotIn("replacement", entry.read_text())
        self.call("init", "--write")
        self.assertEqual(len(self.query()), 1)

    def test_path_matching_and_unrelated_changes(self):
        self.save(self.record)
        for path in ("src/payments/order.py", "src/payments/a/b/order.py"):
            self.assertEqual(
                self.query("--paths", path, command="diff")[0]["id"], "wait"
            )
        self.assertEqual(
            self.query("--paths", "src/catalog/order.py", command="diff"), []
        )
        self.assertEqual(self.query("--topics", "unrelated"), [])

    def test_diff_includes_removed_and_renamed_paths(self):
        self.git("init", "-q")
        self.save(self.record)
        path = self.write("src/payments/order.py", "value = 1\n")
        base = self.commit("set up")
        self.assertEqual(self.query(command="diff"), [])
        path.rename(self.repo / "new_name.py")
        self.assertEqual(self.query(command="diff")[0]["id"], "wait")
        self.commit("rename")
        self.assertEqual(
            self.query("--base", base, "--head", "HEAD", command="diff")[0]["id"],
            "wait",
        )
        self.call("diff", "--base", "no-such-revision", fail=True)

    def test_risk_and_both_sides_of_a_conflict_survive_limit(self):
        self.save(self.record)
        self.save(
            dict(
                self.record,
                id="counter",
                topics=["ops"],
                paths=["other/*"],
                conflicts_with=["wait"],
            )
        )
        self.save(dict(self.record, id="risk", risk="The queue can fill up."))
        self.save(
            dict(
                self.record,
                id="unrelated",
                paths=["docs/*"],
                topics=["docs"],
                risk="Other",
            )
        )
        result = self.query("--topics", "payments", "--limit", "1")
        flags = {entry["id"]: entry["flags"] for entry in result}
        self.assertEqual(set(flags), {"wait", "counter", "risk"})
        self.assertIn("conflict counter", flags["wait"])
        self.assertIn("conflict wait", flags["counter"])

    def test_pending_approval_does_not_enter_core(self):
        self.save(dict(self.record, tier=0, teams=["api", "ui"], ratified_by=["api"]))
        self.assertNotIn("settlement", (self.store / "CORE.md").read_text())
        self.assertIn("pending ui", self.query("--topics", "payments")[0]["flags"])
        self.assertNotIn("wait", [e["id"] for e in self.query("--topics", "other")])

    def test_replacement_requires_prior_approvals(self):
        self.save(self.example)
        old = self.example["id"]
        replacement = dict(self.record, id="replacement", supersedes=old)
        self.save(replacement, fail=True)
        self.save(
            dict(replacement, teams=["checkout"], ratified_by=["checkout"]), fail=True
        )
        self.assertEqual(self.query()[0]["id"], old)
        result = self.save(
            dict(
                replacement,
                teams=self.example["teams"],
                ratified_by=self.example["teams"],
            )
        )
        self.assertEqual(result.stderr.count("Related decision"), 1)
        self.assertEqual([e["id"] for e in self.query()], ["replacement"])
        history = {e["id"]: e for e in self.query("--history")}
        self.assertIn("superseded by replacement", history[old]["flags"])
        self.assertNotIn(old, (self.store / "RISKS.md").read_text())
        self.call("doctor")

    def test_core_replacement_keeps_single_team_approval(self):
        self.save(dict(self.record, tier=0, teams=["backend"], ratified_by=["backend"]))
        self.assertIn("settlement", (self.store / "CORE.md").read_text())
        self.save(dict(self.record, id="replace", supersedes="wait"), fail=True)
        self.call("doctor")

    def test_dependency_follows_successor(self):
        self.save(self.record)
        self.save(dict(self.record, id="ui", topics=["view"], depends_on=["wait"]))
        self.save(dict(self.record, id="new", supersedes="wait"))
        self.assertEqual(
            {e["id"] for e in self.query("--topics", "view")}, {"ui", "new"}
        )

    def test_invalid_entries_leave_no_store(self):
        for changes in (
            {"id": "../escape"},
            {"teams": ["../admin"]},
            {"topics": []},
            {"paths": ["../foo"]},
            {"paths": ["/tmp/data"]},
            {"decided_on": "2026-02-30"},
            {"depends_on": ["unknown"]},
            {"conflicts_with": ["wait"]},
            {"ratified_by": ["unknown"]},
        ):
            with self.subTest(changes=changes):
                self.save(dict(self.record, **changes), fail=True)
        self.assertFalse(self.store.exists())
        token = "not" + "-for-" + "sharing"
        response = self.save(dict(self.record, body="password=" + token), fail=True)
        self.assertNotIn(token, response.stdout + response.stderr)
        self.assertFalse(self.store.exists())

    def test_linked_parent_and_entry_folder_rejected(self):
        external = self.root / "external"
        external.mkdir()
        (self.repo / "docs").symlink_to(external, target_is_directory=True)
        self.save(self.record, fail=True)
        (self.repo / "docs").unlink()
        self.call("init", "--write")
        (self.store / "entries/shared").symlink_to(external, target_is_directory=True)
        self.save(self.record, fail=True)
        self.assertEqual(list(external.iterdir()), [])

    def test_rebuild_generated_views_and_preserve_manual_work(self):
        self.save(self.record)
        index = self.store / "INDEX.md"
        index.unlink()
        self.call("doctor", fail=True)
        self.call("index")
        self.assertFalse(index.exists())
        self.call("index", "--write")
        self.call("doctor")
        index.write_text("Unrelated work")
        self.save(dict(self.record, id="second"), fail=True)
        self.assertEqual(index.read_text(), "Unrelated work")
        self.assertEqual(len(list(self.store.glob("entries/*/*.md"))), 1)

    def test_lock_blocks_concurrent_writer(self):
        self.call("init", "--write")
        lock = self.store / ".write.lock"
        lock.write_text("other process")
        self.save(self.record, fail=True)
        self.assertEqual(lock.read_text(), "other process")
        self.assertEqual(self.query(), [])
