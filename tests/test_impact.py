import hashlib
import json
import shutil
import subprocess
import sys
from copy import deepcopy

from support import Sandbox


class Impact(Sandbox):
    name = "what-breaks"
    script = "scripts/impact.py"

    def setUp(self):
        super().setUp()
        self.examples = self.install / "examples"
        self.report = json.loads((self.examples / "report.json").read_text())
        shutil.copytree(self.examples / "shop", self.repo, dirs_exist_ok=True)

    def validate(self, report, **opts):
        return self.cli(
            "validate",
            self.json_file("input.json", report),
            "--repo",
            self.repo,
            **opts,
        )

    def test_example_matches_readme_and_verification_view(self):
        args = ["render", self.examples / "report.json", "--repo", self.repo]
        self.assertEqual(
            self.cli(*args).stdout, (self.examples / "report.md").read_text()
        )
        view = json.loads(self.cli(*args, "--format", "verification").stdout)
        self.assertEqual(view["items"], self.report["verification_items"])
        self.assertEqual(view["unresolved_unknowns"], self.report["unknowns"])

    def test_sample_reproduces_the_reported_timeout_failure(self):
        result = subprocess.run(
            [
                sys.executable,
                "-BS",
                "-c",
                "from receipt import checkout_receipt\n"
                "print(checkout_receipt(False))\ncheckout_receipt(True)",
            ],
            cwd=self.repo,
            env=self.env,
            capture_output=True,
            text=True,
            timeout=5,
        )
        self.assertEqual(result.stdout.strip(), "Payment complete")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("KeyError: 'pending'", result.stderr)

    def test_literal_only_change_resolves_the_enclosing_producer(self):
        self.git("init", "-q")
        self.commit("initial")
        self.write(
            "checkout.py",
            'def capture_status(timed_out):\n    return "failed" if timed_out else "paid"\n',
        )
        args = ("scan", "--repo", self.repo, "--base", "HEAD")
        result = json.loads(self.cli(*args).stdout)
        self.assertEqual(result["symbols"], ["capture_status"])
        self.assertEqual(result["impact"]["contracts"][0]["added"], ["failed"])
        self.assertIn(
            "test_checkout.py", [x["file"] for x in result["impact"]["tests"]]
        )
        result = json.loads(self.cli(*args, "--symbol", "failed").stdout)
        self.assertIn("receipt.py:5", [r["locator"] for r in result["leads"]])

    def test_file_and_line_bounds(self):
        for locator in (
            "missing.py",
            "checkout.py:0",
            "checkout.py:2-1",
            "checkout.py:1-3",
            "checkout.py:500",
            "../outside.py",
            "/etc/hosts",
            "https://example.invalid",
        ):
            with self.subTest(locator=locator):
                self.report["artifact_refs"][0]["locator"] = locator
                self.validate(self.report, fail=True)

    def test_links_cannot_escape_target(self):
        (self.repo / "other").symlink_to(self.root, target_is_directory=True)
        outside = self.root / "other.py"
        outside.write_text("should not be read")
        self.report["artifact_refs"][0]["locator"] = "other/other.py"
        self.assertIn("symlink", self.validate(self.report, fail=True).stderr)

    def test_digest_checks_content_even_when_lines_exist(self):
        self.report["artifact_refs"][0]["sha256"] = hashlib.sha256(
            (self.repo / "checkout.py").read_bytes()
        ).hexdigest()
        self.validate(self.report)
        self.write("checkout.py", "x = 1\ny = 2\n")
        self.assertIn("stale", self.validate(self.report, fail=True).stderr)

    def test_committed_evidence_over_deleted_file(self):
        self.git("init", "-q")
        before = self.commit("original")
        (self.repo / "checkout.py").unlink()
        self.commit("remove checkout")
        self.report["artifact_refs"][0]["revision"] = before
        self.report["artifact_refs"].append(
            {"artifact_type": "diff", "ref_id": "change", "locator": "git:HEAD~1..HEAD"}
        )
        self.validate(self.report)
        for rev in ("HEAD", "nonexistent", "--help"):
            self.report["artifact_refs"][0]["revision"] = rev
            self.validate(self.report, fail=True)
        self.report["artifact_refs"][0]["revision"] = before
        self.report["artifact_refs"][-1]["locator"] = "git:HEAD..HEAD"
        self.validate(self.report, fail=True)

    def test_incoherent_reports(self):
        changes = [
            lambda r: r["dimensions"].pop(),
            lambda r: r["dimensions"].append(r["dimensions"][0]),
            lambda r: r["dimensions"][0].update(evidence=[]),
            lambda r: r["dimensions"][3].pop("follow_up"),
            lambda r: r["dimensions"][0]["evidence"][0].update(ref_id="bogus"),
            lambda r: r["verification_items"][0].update(evidence_refs=["missing"]),
            lambda r: r["summary"].update(affected_dimensions=[]),
            lambda r: r["summary"].update(release_blocked=False),
            lambda r: r["change"].update(source_refs=["unknown"]),
            lambda r: r["artifact_refs"].append(r["artifact_refs"][0]),
        ]
        for index, modify in enumerate(changes):
            with self.subTest(case=index):
                payload = deepcopy(self.report)
                modify(payload)
                self.validate(payload, fail=True)

    def test_scan_finds_old_and_new_callers(self):
        self.git("init", "-q")
        self.write(".gitignore", "ignored.py\n")
        self.commit("base revision")
        self.write("ignored.py", "capture_status()\n")
        self.write("checkout.py", "def payment_state(flag):\n    return flag\n")
        self.write("untracked.py", "payment_state(1)\n")
        output = json.loads(
            self.cli("scan", "--repo", self.repo, "--base", "HEAD").stdout
        )
        self.assertEqual(output["changed"], ["checkout.py"])
        self.assertEqual(set(output["symbols"]), {"capture_status", "payment_state"})
        locations = {e["locator"] for e in output["leads"]}
        self.assertTrue({"test_checkout.py:5", "untracked.py:1"} <= locations)
        self.assertNotIn("ignored.py:1", locations)
        self.cli("scan", "--repo", self.repo, "--base", "bad-ref", fail=True)

    def test_scan_limited_and_no_source_disclosure(self):
        self.write(".env", "capture_status=secret\n")
        self.write("a.txt", "capture_status token-should-stay-local\n")
        self.write("b.txt", "capture_status_long_name\n")
        args = ["scan", "--symbol", "capture_status", "--repo", self.repo]
        result = self.cli(*args)
        self.assertNotIn("token-should-stay-local", result.stdout)
        self.assertNotIn(".env", result.stdout)
        self.assertNotIn("b.txt", result.stdout)
        self.assertTrue(json.loads(self.cli(*args, "--limit", "1").stdout)["truncated"])
