"""Replay pinned upstream changes from local clones. Never run upstream code."""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

CASES = (
    (
        "click",
        "f67c2bb6c2f055c1c7a57cd46c3697fc26a7742e",
        "src/click/utils.py",
        "tests/test_utils/test_make_default_short_help.py",
    ),
    (
        "flask",
        "de8429ffda8cfb54db175529e2bae72a24e1fa7e",
        "src/flask/testing.py",
        "tests/test_testing.py",
    ),
    (
        "express",
        "9a34acf03cb818ff3f8bc40e44176e277a25cbb9",
        "lib/response.js",
        "test/res.send.js",
    ),
)
ENV = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "PYTHON"))}
ENV.update(
    GIT_CONFIG_GLOBAL=os.devnull,
    GIT_CONFIG_NOSYSTEM="1",
    GIT_TERMINAL_PROMPT="0",
    GIT_NO_LAZY_FETCH="1",
)


def run(*args):
    return subprocess.run(
        args, env=ENV, capture_output=True, text=True, check=True, timeout=120
    ).stdout


def git(root, *args):
    return run("git", "-c", "core.hooksPath=" + os.devnull, "-C", root, *args)


def replay(sources, skills):
    for repo, sha, producer, held_out in CASES:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "replay"
            git(
                tmp,
                "clone",
                "--no-local",
                "--no-checkout",
                str((sources / repo).resolve()),
                path,
            )
            git(path, "checkout", "--detach", sha + "^")
            assert (
                held_out
                in git(path, "diff", "--name-only", sha + "^", sha, "--").splitlines()
            )
            git(path, "restore", "--source", sha, "--", producer)
            assert git(path, "diff", "--name-only", "HEAD").splitlines() == [producer]
            analysis = json.loads(
                run(
                    sys.executable,
                    "-IBS",
                    skills / "what-breaks/scripts/impact.py",
                    "scan",
                    "--repo",
                    path,
                    "--base",
                    "HEAD",
                )
            )
            tests = [t["file"] for t in analysis.get("impact", {}).get("tests", [])]
            leads = {row["locator"].rsplit(":", 1)[0] for row in analysis["leads"]}
            print(
                json.dumps(
                    dict(
                        project=repo,
                        sha=sha,
                        tests=len(tests),
                        expected=held_out,
                        rank=tests.index(held_out) + 1 if held_out in tests else None,
                        raw_lead=held_out in leads,
                        symbols=analysis["symbols"],
                        limits=analysis.get("impact", {}).get("limits", []),
                    )
                )
            )


PINS = {
    "click": "fb0a8e1a6283e5267478120a6cc0a01909fff3b0",
    "flask": "49943b5a94413a530761350f04e896f76e8d620e",
    "express": "2b40687138943154feb41dbf378b3c795db54c72",
}


def sample(sources, skills, holdout):
    """Sample by subject and paths only. Reserve the three worked examples."""
    for project, pin in PINS.items():
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sample"
            git(
                tmp,
                "clone",
                "--no-local",
                "--no-checkout",
                str((sources / project).resolve()),
                path,
            )
            log = git(
                path,
                "log",
                "--no-merges",
                "--max-count=1300",
                "--format=@@%H %s",
                "--name-status",
                "--no-renames",
                pin,
            )
            done = 0
            skip = 5 if holdout else 0
            count = 10 if holdout else 5
            for block in re.split(r"^@@", log, flags=re.M):
                if not block or done == count:
                    continue
                header, *changes = block.splitlines()
                sha, _, subject = header.partition(" ")
                if sha in {c[1] for c in CASES} or not re.match(
                    r"fix(?:[ :(]|$)", subject, re.I
                ):
                    continue
                files = [
                    line.split("\t", 1)
                    for line in changes
                    if "\t" in line and line.endswith((".py", ".js"))
                ]
                source = [
                    (op, name)
                    for op, name in files
                    if name.startswith(("src/", "lib/"))
                ]
                expected = {
                    name
                    for op, name in files
                    if op == "M" and name.startswith(("tests/", "test/"))
                }
                if len(source) != 1 or source[0][0] != "M" or not expected:
                    continue
                if skip:
                    skip -= 1
                    continue
                producer = source[0][1]
                git(path, "checkout", "--detach", sha + "^")
                git(path, "restore", "--source", sha, "--", producer)
                assert git(path, "diff", "--name-only", "HEAD").splitlines() == [
                    producer
                ]
                result = json.loads(
                    run(
                        sys.executable,
                        "-IBS",
                        skills / "what-breaks/scripts/impact.py",
                        "scan",
                        "--base",
                        "HEAD",
                        "--repo",
                        path,
                    )
                )
                tests = [t["file"] for t in result.get("impact", {}).get("tests", [])]
                raw = list(
                    dict.fromkeys(
                        row["locator"].rsplit(":", 1)[0] for row in result["leads"]
                    )
                )
                hits = [tests.index(p) + 1 for p in expected if p in tests]
                print(
                    json.dumps(
                        dict(
                            project=project,
                            sha=sha,
                            expected=sorted(expected),
                            rank=min(hits, default=None),
                            suggested=len(tests),
                            overlap=len(hits),
                            raw_lead=bool(set(raw) & expected),
                        )
                    )
                )
                git(path, "restore", "--source", "HEAD", "--", producer)
                done += 1
            assert done == count, f"Insufficient history for {project}"


def workflows(options):
    scripts = options.skills.resolve()
    for project, sha in PINS.items():
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "project"
            git(
                tmp,
                "clone",
                "--no-local",
                "--no-checkout",
                str((options.sources / project).resolve()),
                path,
            )
            git(path, "checkout", "--detach", sha)

            def tool(script, *args, root=path):
                return run(
                    sys.executable, "-IBS", scripts / script, *args, "--repo", root
                )

            def save(name, text, folder=tmp):
                saved = Path(folder) / name
                saved.write_text(text, encoding="utf-8")
                return saved

            memory = "team-memory/scripts/memory.py"
            miner = "pattern-miner/scripts/mine.py"
            impact = "what-breaks/scripts/impact.py"
            results = tool(
                miner,
                "--format",
                "json",
                "--max-commits",
                "500",
                "--since",
                "2020-01-01",
                "--limit",
                "200",
            )
            mined = json.loads(results)
            rules = [item for item in mined["candidates"] if item.get("rule")]
            print(
                json.dumps(
                    {
                        "project": project,
                        "coverage": mined["coverage"],
                        "rules": [[i["title"], i["remaining_count"]] for i in rules],
                    }
                )
            )
            if project == "click":
                old = "tests/test_utils/test_confirm.py"
                new = "tests/integration/test_termui/test_confirm.py"
                assert git(path, "rev-parse", sha + "^:" + old) == git(
                    path, "rev-parse", sha + ":" + new
                )
                # Local review fixtures, never claims about the project's actual policies.
                draft = tool(
                    memory,
                    "suggest",
                    "--commit",
                    sha,
                    "--id",
                    "moved-test",
                    "--paths",
                    old,
                )
                tool(memory, "capture", "--input", save("move.json", draft), "--write")
                moved = json.loads(tool(memory, "diff", "--paths", new, "--json"))
                assert any(e["id"] == "moved-test" for e in moved["entries"])
                assert any(old in warning for warning in moved["warnings"])
                rule = next(r for r in rules if r["rule"].get("keyword") == "help")
                patterns = save("patterns.json", results)
                proposal = tool(
                    memory,
                    "suggest",
                    "--patterns",
                    patterns,
                    "--candidate",
                    rule["id"],
                    "--id",
                    "option-help",
                )
                tool(
                    memory,
                    "capture",
                    "--input",
                    save("proposal.json", proposal),
                    "--write",
                )
                report = tool(memory, "check", "--json")
                checks = json.loads(report)["checks"]
                assert {(c["file"], c["line"]) for c in checks} == {
                    (s["file"], s["line"]) for s in rule["remaining"]
                }
                # A symbol-only review of an actual checkout, without modifying source.
                scan = json.loads(
                    tool(
                        impact,
                        "scan",
                        "--symbol",
                        "click.option",
                        "--limit",
                        "500",
                        "--patterns",
                        patterns,
                        "--memory",
                        save("records.json", report),
                    )
                )
                assert len(scan["context"]["checks"]) == len(checks) > 0
                assert any(
                    d["id"] == "option-help" for d in scan["context"]["decisions"]
                )
                print(json.dumps(dict(renamed=new, linked_checks=len(checks))))
            elif project == "flask":
                entry = json.loads(tool(memory, "suggest", "--commit", CASES[1][1]))
                assert CASES[1][2] in entry["paths"] and CASES[1][1] in entry["source"]
                assert not (path / "docs/memory").exists()
                print(json.dumps(dict(commit_paths=len(entry["paths"]))))
            elif options.pr:
                pr = json.loads(tool(memory, "suggest", "--pr", options.pr))
                assert "7459" in pr["source"] and "ETag" in pr["body"]
                assert not (path / "docs/memory").exists()
                print(json.dumps(dict(pr=pr["source"])))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sources", type=Path)
    parser.add_argument("--full", action="store_true")
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--sample", action="store_true", help="Replay five additional fixes per project"
    )
    group.add_argument(
        "--holdout", action="store_true", help="Replay the next ten fixes per project"
    )
    parser.add_argument("--pr", type=Path, help="Optional saved Express PR 7459 JSON")
    parser.add_argument(
        "--skills", type=Path, default=Path(__file__).resolve().parents[1] / "skills"
    )
    options = parser.parse_args()
    if options.sample or options.holdout:
        sample(options.sources, options.skills, options.holdout)
    else:
        replay(options.sources, options.skills)
    if options.full:
        workflows(options)
