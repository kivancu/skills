import json

from support import Sandbox


class Miner(Sandbox):
    name = "pattern-miner"
    script = "scripts/mine.py"

    def mine(self, *args):
        return json.loads(
            self.cli("--repo", self.repo, "--format", "json", *args).stdout
        )

    def history(self):
        self.git("init", "-q")
        paths = ["src/a.py", "src/two words.py", "src/c.py"]
        for p in paths:
            self.write(
                p, "# important\nclient.charge('omitted')\nclient.charge('again')\n"
            )
        self.write("tests/test_a.py", "client.test_only()\n")
        self.write("outside.py", "client.other()\n")
        self.commit("original")
        revisions = []
        for p in paths:
            self.write(p, "# important\nclient.charge_once('omitted')\n")
            revisions.append(self.commit("fix(orders): handle duplicate attempts"))
        self.write("src/a.py", "client.charge_once('new args')\n")
        self.write("tests/test_a.py", "")
        self.write("outside.py", "")
        self.commit("bug: preserve call with changed arguments")
        return revisions

    def test_git_real_deletions_and_locations(self):
        revisions = self.history()
        self.git("config", "diff.noprefix", "true")
        data = self.mine(
            "--only", "fix_commit_pattern", "--min-fixes", "1", "--paths", "src"
        )
        self.assertEqual(data["coverage"]["fixes"], 4)
        self.assertEqual(len(data["candidates"]), 1)
        hit = data["candidates"][0]
        self.assertEqual(hit["fix_commits"], 3)
        self.assertEqual(hit["files"], 3)
        self.assertEqual({e["commit"] for e in hit["evidence"]}, set(revisions))
        for e in hit["evidence"]:
            parent = self.git("show", e["commit"] + "^:" + e["file"])
            self.assertIn("client.charge(", parent.splitlines()[e["line"] - 1])
        self.assertNotIn("omitted'", json.dumps(hit))
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_cutoff_and_moved_call(self):
        self.history()
        self.git("mv", "src/a.py", "src/moved.py")
        self.commit("fix: move adapter")
        result = self.mine(
            "--only", "fix_commit_pattern", "--max-commits", "1", "--min-fixes", "1"
        )
        self.assertTrue(result["coverage"]["truncated_history"])
        self.assertEqual(result["candidates"], [])
        self.assertFalse(
            self.mine("--only", "fix_commit_pattern", "--min-fixes", "4")["candidates"]
        )

    def test_demo_is_disposable(self):
        self.env["GIT_DIR"] = str(self.repo / "outer.git")
        self.env["GIT_INDEX_FILE"] = str(self.repo / "outer.index")
        self.assertIn(
            "client.charge removed in 3 fix commits",
            self.cli(script="examples/demo.py").stdout,
        )
        self.assertEqual(list(self.repo.iterdir()), [])

    def test_static_candidates_and_review_state(self):
        for i in range(4):
            self.write(
                f"src/f{i}.py", "def send(client):\n    client.send('do-not-print')\n"
            )
        self.write("tests/test_f0.py", "")
        self.write("vendor/lib.py", "client.send()\n")
        self.write("src/malformed.py", "open(\n")
        self.write("src/other.ts", "client.send('different args');\n")
        self.write("src/last.js", "// client.send(1)\n")
        result = self.mine()
        self.assertEqual(result["coverage"]["history"], "no Git checkout")
        self.assertEqual(result["coverage"]["skipped_files"], 1)
        hits = {h["miner"]: h for h in result["candidates"]}
        calls = hits["repeated_call_chain"]
        self.assertEqual(calls["occurrences"], 5)
        self.assertNotIn("do-not-print", json.dumps(result))
        gaps = hits["missing_test_for_path"]
        self.assertNotIn("src/f0.py", {e["file"] for e in gaps["evidence"]})
        state = self.json_file(
            "review.json", {calls["id"]: "reject", gaps["id"]: "accept"}
        )
        self.write("src/f1.py", "\n\nclient.send('again')\n")
        reviewed = self.mine("--triage", state)
        self.assertEqual(reviewed["coverage"]["rejected"], 1)
        self.assertEqual(reviewed["candidates"][0]["decision"], "accept")

    def test_guarded_calls_empty_handlers_and_branch_outliers(self):
        for i in range(5):
            doing = (
                "    try:\n        client.send()\n    except OSError:\n        pass\n"
                if i < 3
                else "    client.send()\n"
            )
            self.write(
                f"src/file{i}.py",
                "if enabled:\n" + doing + ("    log.complete()\n" if i < 4 else ""),
            )
        result = self.mine(
            "--only", "silent_exception,try_around_call,forgotten_branch"
        )
        hits = {h["miner"]: h for h in result["candidates"]}
        self.assertEqual(hits["silent_exception"]["occurrences"], 3)
        self.assertEqual(hits["try_around_call"]["occurrences"], 5)
        self.assertEqual(
            hits["forgotten_branch"]["evidence"][0]["file"], "src/file4.py"
        )

    def test_names_copied_lines_and_imports(self):
        for i in range(5):
            self.write(
                f"src/adapter{i}.py",
                "import billing\nimport adapters\nimport records\n"
                "tenant_id = 1\naccount_id = 2\nworkspace_id = 3\n",
            )
        results = self.mine(
            "--only",
            "naming_drift,duplicate_block,import_clique",
            "--forbid",
            "src:adapters",
        )
        self.assertEqual(
            {h["miner"] for h in results["candidates"]},
            {"naming_drift", "duplicate_block", "import_clique", "module_dependency"},
        )

    def test_no_git_and_no_project_code(self):
        self.git("init", "-q")
        self.write("unsafe.py", "raise RuntimeError('never import project source')\n")
        target = self.root / "outside.py"
        target.write_text("client.send()\n")
        (self.repo / "linked.py").symlink_to(target)
        result = self.mine("--no-git")
        self.assertEqual(result["coverage"]["history"], "disabled")
        self.assertEqual(result["coverage"]["source_files"], 1)
        self.assertEqual(result["coverage"]["skipped_files"], 1)
        self.cli("--repo", self.repo, "--only", "typo", fail=True)
        self.cli("--repo", self.repo, "--paths", "../", fail=True)
        self.cli("--repo", self.repo, "--since", "soon", fail=True)
