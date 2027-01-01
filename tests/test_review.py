"""Functional tests for caller tracing, change inference, ranking and draft quality."""

import json

from support import Sandbox


class Tracing(Sandbox):
    name = "what-breaks"
    script = "scripts/impact.py"

    def setUp(self):
        super().setUp()
        self.git("init", "-q")

    def scan(self, *args, fail=False):
        return self.cli("scan", "--repo", self.repo, "--base", "HEAD", *args, fail=fail)

    def test_return_only_rename_aliased_multihop_and_mapping_risk(self):
        p = self.write("src/shop/status.py", 'def state():\n    return "failed"\n')
        self.write("src/shop/__init__.py", "from .status import state as status\n")
        self.write("src/other.py", "def state():\n    return 42\n")
        self.write(
            "src/shop/ui.py",
            'from shop import status as read\nlabels={"failed":"retry"}\ndef show():\n    return labels[read()]\n',
        )
        self.write(
            "src/shop/handler.py",
            "from .ui import show\ndef receipt():\n    return show()\n",
        )
        self.write(
            "tests/test_receipt.py",
            "import shop.handler as h\ndef test_render():\n    assert h.receipt()\n",
        )
        self.write("tests/test_other.py", "from other import state\nassert state()\n")
        self.commit("initial status")
        p.write_text('def state():\n    return "pending"\n')
        report = json.loads(self.scan().stdout)["impact"]
        self.assertEqual(report["producers"], ["src/shop/status.py:state"])
        self.assertEqual([e["depth"] for e in report["edges"]], [1, 2, 3])
        self.assertEqual(
            [e["file"] for e in report["tests"]], ["tests/test_receipt.py"]
        )
        self.assertEqual(
            report["risks"],
            [{"file": "src/shop/ui.py", "line": 4, "missing": ["pending"]}],
        )
        self.assertEqual(report["contracts"][0]["removed"], ["failed"])
        reduced = json.loads(self.scan("--depth", "1").stdout)["impact"]
        self.assertFalse(reduced["tests"])
        self.assertTrue(reduced["limits"])
        self.assertIn("n0 --> n1", self.scan("--format", "mermaid").stdout)
        pr = self.scan("--format", "pr").stdout
        self.assertIn("src/shop/ui.py:4", pr)
        self.assertIn("tests/test_receipt.py:3", pr)
        self.assertNotIn("labels[read()]", pr)

    def test_awaited_contract_change_prioritizes_mail_over_a_direct_fallback(self):
        source = self.write(
            "gateway.py",
            'async def receipt():\n    return {"state":"paid","total":1}\n',
        )
        self.write(
            "invoice.py",
            "from gateway import receipt as fetch\n"
            "async def subject():\n"
            "    data: dict = await fetch()\n"
            "    return data['state'].upper()\n"
            "async def reassigned():\n"
            "    data = await fetch()\n"
            "    data = other()\n"
            "    return data['state']\n"
            "async def guarded():\n"
            "    return (await fetch())['state'] if ready else ''\n",
        )
        self.write(
            "worker.py",
            "from invoice import subject\nasync def deliver():\n    send(await subject())\n",
        )
        self.write(
            "tests/test_banner.py",
            "from gateway import receipt\nasync def test_label():\n"
            "    assert (await receipt()).get('state','waiting')\n",
        )
        self.write(
            "tests/test_mail.py",
            "from worker import deliver\nasync def test_mail():\n    await deliver()\n",
        )
        self.write(
            "summary.py",
            "from gateway import receipt\nasync def record():\n"
            "    return (await receipt())['state']\n",
        )
        self.commit("async receipt summary")
        source.write_text(source.read_text().replace('"state"', '"status"'))
        data = json.loads(self.scan().stdout)["impact"]
        self.assertEqual(
            {(r["file"], r["line"]) for r in data["risks"]},
            {("invoice.py", 4), ("summary.py", 3)},
        )
        self.assertEqual(
            [r["file"] for r in data["fallbacks"]], ["tests/test_banner.py"]
        )
        self.assertEqual(data["tests"][0]["file"], "tests/test_mail.py")
        self.assertEqual(data["risk_paths"][0]["first_test"], "tests/test_mail.py")

    def test_removed_key_beats_a_fallback_and_ranks_the_reachable_test(self):
        src = self.write(
            "gateway.py",
            'def state():\n    return "failed"\ndef receipt():\n    return {"state":state(),"total":1}\n',
        )
        invoice = self.write(
            "invoice.py",
            'from gateway import receipt as build\ndef subject():\n    data=build()\n    return data["state"].upper()\n',
        )
        self.write(
            "export.py",
            'from gateway import receipt\nstatus=receipt()["state"]\ntotal=receipt()["total"]\n',
        )
        self.write(
            "shadow.py",
            'from gateway import receipt\ndef display():\n    data=receipt()\n    data=other()\n    return data["state"]\n',
        )
        self.write(
            "guarded.py",
            'from gateway import receipt\ndef display():\n    data=receipt()\n    return data["state"] if "state" in data else data["status"]\n',
        )
        self.write(
            "parameter.py",
            'from gateway import receipt\ndef display(receipt):\n    return receipt()["state"]\n',
        )
        self.write(
            "widget.py",
            'from gateway import state\nCOPY={"failed":"Try again"}\ndef caption():\n    return COPY.get(state(), "Processing")\n',
        )
        self.write(
            "worker.py",
            "from invoice import subject\ndef deliver():\n    mail(subject())\n",
        )
        self.write("tests/test_a.py", "from widget import caption\ncaption()\n")
        self.write("tests/test_mail.py", "from worker import deliver\ndeliver()\n")
        self.commit("send receipts")
        src.write_text(
            src.read_text().replace('"state"', '"status"').replace("failed", "pending")
        )
        data = json.loads(self.scan().stdout)["impact"]
        self.assertEqual(
            {(r["file"], r["line"]) for r in data["risks"]},
            {("invoice.py", 4), ("export.py", 2)},
        )
        self.assertEqual(data["tests"][0]["file"], "tests/test_mail.py")
        self.assertEqual(data["fallbacks"][0]["file"], "widget.py")
        pr = self.scan("--format", "pr").stdout
        self.assertLess(pr.index("invoice.py:4"), pr.index("widget.py:4"))
        self.assertIn("KeyError", pr)
        self.assertIn("worker.py:deliver", pr)
        invoice.write_text(
            invoice.read_text().replace(
                'data["state"]', 'data.get("status", data.get("state"))'
            )
        )
        updated = json.loads(self.scan().stdout)["impact"]
        self.assertEqual([r["file"] for r in updated["risks"]], ["export.py"])

    def test_predicate_labels_are_not_outputs_and_direct_lookup_excludes_other_maps(
        self,
    ):
        src = self.write(
            "view.py",
            'LABELS={"pending":"Waiting"}\nOTHER={"processing":"Other"}\ndef status(s):\n    return s\ndef page(s):\n    return LABELS[status(s)]\n',
        )
        self.commit("initial")
        src.write_text(
            src.read_text().replace(
                "return s\n", 'return "processing" if s=="pending" else s\n'
            )
        )
        data = json.loads(self.scan().stdout)["impact"]
        self.assertEqual(data["contracts"][0]["added"], ["processing"])
        self.assertEqual(
            data["risks"], [{"file": "view.py", "line": 6, "missing": ["processing"]}]
        )

    def test_sequential_reads_and_mutations(self):
        src = self.write(
            "source.py", 'def receipt():\n    return {"state": 1, "total": 2}\n'
        )
        self.write(
            "reads.py",
            'from source import receipt\ndef render():\n    data=receipt()\n    total=data["total"]\n    return data["state"], total\n',
        )
        self.write(
            "mutate.py",
            'from source import receipt\ndef render():\n    data=receipt()\n    data["state"] = "paid"\n    return data["state"]\n',
        )
        self.commit("send receipt")
        src.write_text(src.read_text().replace('"state"', '"status"'))
        self.assertEqual(
            json.loads(self.scan().stdout)["impact"]["risks"],
            [dict(file="reads.py", line=5, missing=["state"])],
        )

    def test_simple_mapping_helper_uses_the_read_line_ignoring_other_dictionaries(self):
        src = self.write("source.py", 'def state():\n    return "paid"\n')
        page = self.write(
            "page.py",
            'from source import state\nOTHER={"pending":0}\ndef label(value):\n    messages={"paid":1}\n    return messages[value]\ndef render():\n    return label(state())\n',
        )
        self.commit("old label")
        src.write_text(src.read_text().replace("paid", "pending"))
        data = json.loads(self.scan().stdout)["impact"]
        self.assertEqual(
            data["risks"], [dict(file="page.py", line=5, missing=["pending"])]
        )
        self.assertEqual(
            data["risk_paths"][0]["consumers"], ["page.py:label", "page.py:render"]
        )
        page.write_text(page.read_text().replace('"paid":1', '"paid":1,"pending":2'))
        self.assertFalse(json.loads(self.scan().stdout)["impact"]["risks"])

    def test_database_enum_event_and_sensitive_fields(self):
        enums = self.write(
            "model.py", "from enum import Enum\nclass State(Enum):\n    OLD='old'\n"
        )
        self.write(
            "reader.py", "from model import State\ndef label():\n    return State.OLD\n"
        )
        events = self.write(
            "events.py",
            'def publish(bus):\n    bus.emit("paid")\n    return {"token":"hiddenvalue"}\n',
        )
        sql = self.write("db.sql", "CREATE TABLE orders (id INTEGER)\n")
        self.commit("base")
        enums.write_text(enums.read_text().replace("OLD='old'", "NEW='new'"))
        events.write_text(
            events.read_text()
            .replace("paid", "pending")
            .replace("hiddenvalue", "privatevalue")
        )
        sql.write_text("ALTER TABLE orders ADD COLUMN status TEXT\n")
        result = self.scan()
        data = json.loads(result.stdout)["impact"]
        self.assertIn("reader.py", {e["file"] for e in data["edges"]})
        self.assertEqual(
            {c["kind"] for c in data["contracts"]},
            {"database", "enum", "event", "response"},
        )
        self.assertNotIn("privatevalue", result.stdout)
        self.assertNotIn("hiddenvalue", result.stdout)

    def test_test_candidates_survive_raw_limit_and_avoid_other_receivers(self):
        src = self.write(
            "lib/respond.js", "res.send = function send(x) {\n    return true\n}\n"
        )
        self.write("test/aa.js", "other.send()\n" * 16)
        self.write("test/ab.js", "res.send()\n" * 15)
        self.write("test/res.send.js", "res.send(1)\n")
        self.commit("baseline")
        src.write_text(src.read_text().replace("true", "false"))
        data = json.loads(self.scan("--limit", "1").stdout)
        self.assertTrue(data["truncated"])
        self.assertEqual(data["impact"]["tests"][0]["file"], "test/res.send.js")
        self.assertEqual(data["impact"]["tests"][0]["resolution"], "text")
        self.assertEqual(len(json.loads(self.scan().stdout)["impact"]["tests"]), 2)

    def test_cycles_terminate_and_bad_context_fails(self):
        src = self.write(
            "lib.py", "def a():\n    return b()\ndef b():\n    return a()\n"
        )
        self.commit("mutually recursive")
        src.write_text(src.read_text().replace("return b()", "return b()+1"))
        self.assertEqual(len(json.loads(self.scan().stdout)["impact"]["edges"]), 2)
        self.scan("--depth", "0", fail=True)
        for option in ("--memory", "--patterns"):
            self.scan(
                option, self.json_file("wrong.json", {"schema": "other/v1"}), fail=True
            )

    def test_repeated_fixture_calls_do_not_hide_other_test_modules(self):
        src = self.write("store.py", "def price():\n    return 1\n")
        self.write("tests/conftest.py", "from store import price\nprice()\n")
        self.write("tests/test_bulk.py", "from store import price\n" + "price()\n" * 6)
        self.write("tests/test_single.py", "from store import price\nprice()\n")
        self.commit("two price tests and a fixture")
        src.write_text("def price():\n    return 2\n")
        report = json.loads(self.scan("--limit", "2").stdout)["impact"]
        self.assertEqual(
            [t["file"] for t in report["tests"]],
            ["tests/test_bulk.py", "tests/test_single.py"],
        )
        self.assertTrue(report["limits"])
        full = json.loads(self.scan().stdout)["impact"]
        self.assertEqual(len(full["edges"]), 8)
        self.assertIn("tests/conftest.py", [t["file"] for t in full["tests"]])

    def test_historical_tests_are_weak_evidence_from_the_base_only(self):
        records = []
        for i in range(3):
            self.write("service.py", f"def price():\n    return {i}\n")
            self.write("tests/test_store.py", f"assert api.total() == {i}\n")
            records.append(self.commit("update store"))
        self.write("service.py", "def price():\n    return 3\n")
        hit = json.loads(self.scan().stdout)["impact"]["tests"][0]
        self.assertEqual(
            (hit["file"], hit["line"], hit["resolution"]),
            ("tests/test_store.py", None, "co-change"),
        )
        self.assertEqual(set(hit["examples"]), set(records))
        self.assertEqual(
            json.loads(self.scan("--history", "0").stdout)["impact"]["tests"], []
        )
        self.assertIn("changed together in 3", self.scan("--format", "pr").stdout)
        prior = json.loads(
            self.cli("scan", "--repo", self.repo, "--base", records[1]).stdout
        )
        self.assertFalse(prior["impact"]["tests"])


class Evolution(Sandbox):
    name = "pattern-miner"
    script = "scripts/mine.py"

    def data(self, *args):
        return json.loads(
            self.cli("--repo", self.repo, "--format", "json", *args).stdout
        )

    def test_comprehension_bindings_do_not_replace_outer_imports(self):
        for i in range(9):
            self.write(
                f"good{i}.py",
                "from shop import payments as api\napi.charge(order, key=order.id)\n",
            )
        self.write(
            "mobile.py",
            "from shop import payments as api\n"
            "labels = [api.label for api in clients]\n"
            "charges = {api.charge(order) for api in others}\n"
            "results = {api.name: api.charge(order) for api in clients}\n"
            "jobs = (api.charge(order) for api in clients)\n"
            "api.charge(order, **{})\n"
            "orders = [api for api in api.charge(order)]\n",
        )
        self.write(
            "rebound.py",
            "from shop import payments as api\n"
            "clients = [(api := c) for c in providers]\napi.charge(order)\n",
        )
        result = self.data("--no-git", "--only", "keyword_convention")
        rule = next(c for c in result["candidates"] if c["receiver"] == "import")
        self.assertEqual(rule["rule"]["call"], "shop.payments.charge")
        self.assertEqual(
            sorted((s["file"], s["line"]) for s in rule["remaining"]),
            [("mobile.py", 6), ("mobile.py", 7)],
        )

    def test_unpacked_mapping_keys_must_be_valid_rule_arguments(self):
        for name in ("web", "card", "app"):
            self.write(
                f"{name}.py",
                "api.charge(order, **{'key': order.id, 'custom-header': 1, 'class': 2})\n",
            )
        self.write("mobile.py", "api.charge(order, **{})\n")
        report = self.data("--no-git", "--only", "keyword_convention")
        self.assertEqual([c["rule"]["keyword"] for c in report["candidates"]], ["key"])

    def adapters(self):
        self.git("init", "-q")
        for method in ["a", "b", "c", "d"]:
            self.write(f"{method}.py", "client.charge(\n    order,\n)\n")
        self.write("dynamic.py", "client.charge(order, **options)\n")
        self.write("other.py", "client.reverse(order)\n")
        self.commit("add the adapters")
        for method in ["a", "b", "c"]:
            self.write(
                f"{method}.py",
                "client.charge(\n    order,\n    idempotency_key=order.id,\n)\n",
            )
            self.commit("fix: deduplicate orders")

    def test_three_argument_changes_and_one_outlier(self):
        self.adapters()
        data = self.data()
        fixes = [c for c in data["candidates"] if c["miner"] == "fix_commit_pattern"]
        self.assertEqual(len(fixes), 1)
        candidate = fixes[0]
        self.assertEqual(
            candidate["rule"],
            {
                "kind": "require_keyword",
                "call": "client.charge",
                "keyword": "idempotency_key",
            },
        )
        self.assertEqual(candidate["remaining"], [{"file": "d.py", "line": 1}])
        self.assertEqual(candidate["fix_commits"], 3)
        for hit in candidate["evidence"]:
            before = self.git("show", hit["commit"] + "^:" + hit["file"])
            after = self.git("show", hit["commit"] + ":" + hit["file"])
            self.assertNotIn("idempotency_key", before)
            self.assertIn("idempotency_key", after)
        self.assertFalse(
            [c for c in data["candidates"] if c["miner"] == "keyword_convention"]
        )

    def test_qualified_receivers_scope_and_exceptions(self):
        self.git("init", "-q")

        def adapter(path, source="payments.gateway", alias="client", fixed=False):
            key = ", key=order.id" if fixed else ""
            self.write(
                path,
                f"from {source} import client as {alias}\n{alias}.charge(order{key})\n",
            )

        for name in ("a", "b", "c", "legacy"):
            adapter(f"payments/{name}.py")
        adapter("payments/mobile.py", alias="api")
        adapter("battery/dock.py", source="battery.gateway")
        self.write(
            "payments/unknown.py", "def pay(client, order):\n    client.charge(order)\n"
        )
        self.commit("add modules")
        for name in "abc":
            adapter(f"payments/{name}.py", fixed=True)
            self.commit("fix: add key")
        args = ["--only", "fix_commit_pattern"]
        item = self.data(*args)["candidates"][0]
        self.assertEqual(
            {r["file"] for r in item["remaining"]},
            {"payments/mobile.py", "payments/legacy.py"},
        )
        self.assertEqual(
            [e["file"] for e in item["unresolved"]], ["payments/unknown.py"]
        )
        self.assertEqual(item["rule"]["call"], "payments.gateway.client.charge")
        overrides = self.json_file(
            "triage.json",
            {
                item["id"]: {
                    "decision": "accept",
                    "ignore_files": ["payments/legacy.py"],
                }
            },
        )
        args.extend(["--paths", "payments", "--triage", overrides])
        for kind in ("agents", "claude", "semgrep"):
            out = self.cli("--repo", self.repo, *args, "--format", kind).stdout
            self.assertIn("payments/legacy.py", out)
            self.assertIn("payments/**", out)
            if kind == "semgrep":
                self.assertEqual(
                    json.loads(out)["rules"][0]["paths"]["include"], ["/payments/**"]
                )
        self.assertEqual(
            self.data(*args)["candidates"][0]["remaining"],
            [{"file": "payments/mobile.py", "line": 2}],
        )

    def test_rule_feedback_and_machine_readable_drafts(self):
        self.adapters()
        hit = self.data("--only", "keyword_convention")["candidates"][0]
        self.assertEqual(hit["remaining_count"], 1)
        triage = self.json_file(
            "triage.json", {hit["id"]: {"decision": "accept", "ignore_files": ["d.py"]}}
        )
        args = ["--only", "keyword_convention", "--triage", triage]
        filtered = self.data(*args)["candidates"][0]
        self.assertEqual((filtered["remaining_count"], filtered["ignored"]), (0, 1))
        for mode in ("agents", "claude", "semgrep"):
            rendered = self.cli(
                "--repo", self.repo, *args, "--format", mode, "--candidate", hit["id"]
            ).stdout
            self.assertIn("idempotency_key", rendered)
            self.assertIn("d.py", rendered)
            if mode == "semgrep":
                self.assertEqual(
                    json.loads(rendered)["rules"][0]["paths"]["exclude"], ["/d.py"]
                )
        self.assertFalse((self.repo / "AGENTS.md").exists())
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_replacement_leaves_known_callers(self):
        self.git("init", "-q")
        for stem in "abcd":
            self.write(stem + ".js", "client.send(x)\n")
        self.commit("add adapters")
        for stem in "abc":
            self.write(stem + ".js", "client.deliver(x)\n")
            self.commit("fix: deliver reliably")
        hit = self.data("--only", "fix_commit_pattern")["candidates"][0]
        self.assertEqual(hit["rule"]["replacement"], "client.deliver")
        self.assertEqual(hit["remaining"], [{"file": "d.js", "line": 1}])

    def test_constant_value_change_is_not_an_added_keyword(self):
        self.git("init", "-q")
        for stem in "abc":
            self.write(stem + ".py", "client.get(url, timeout=10)\n")
        self.commit("initial")
        for stem in "abc":
            self.write(stem + ".py", "client.get(url, timeout=20)\n")
            self.commit("fix timeout")
        self.assertFalse(self.data("--only", "fix_commit_pattern")["candidates"])
