#!/usr/bin/env python3
"""Rank recurring code patterns and Git fixes without writing to the checkout."""

import argparse
import json
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

# Also support python -I, which omits the script directory from sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from patterns import (  # noqa: E402
    HISTORY,
    OPTIONAL,
    STATIC,
    Patterns,
    calls_in_line,
    candidate,
)

EXTENSIONS = {".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}
IGNORE = {
    "node_modules",
    "dist",
    "build",
    "venv",
    "__pycache__",
    "vendor",
    "coverage",
    "migrations",
}
FIX = re.compile(r"\b(?:fix(?:es|ed)?|hotfix|bug(?:fix)?|patch|regression)\b", re.I)
HUNK = re.compile(r"^@@ -(\d+)(?:,\d+)? \+")


def git(root, *args):
    result = subprocess.run(
        ["git", "--no-pager", "-c", "core.quotePath=false", "-C", str(root), *args],
        env={**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_NO_LAZY_FETCH": "1"},
        timeout=45,
        capture_output=True,
    )
    if result.returncode:
        raise ValueError(f"git {args[0]} failed. Verify repository, dates and history.")
    return result.stdout


def since(value):
    match = re.fullmatch(r"(\d+)(d|w|mo|y)", value)
    if match:
        unit = {"d": "days", "w": "weeks", "mo": "months", "y": "years"}[match[2]]
        return f"{match[1]}.{unit}.ago"
    if not re.fullmatch(r"\d{4}-\d\d-\d\d", value):
        raise argparse.ArgumentTypeError("expected 90d, 2w, 6mo, 1y or YYYY-MM-DD")
    from datetime import date

    return date.fromisoformat(value).isoformat()


def source(rel, prefixes):
    path = Path(rel)
    return (
        path.suffix in EXTENSIONS
        and not rel.endswith((".min.js", ".d.ts"))
        and not any(p.startswith(".") or p in IGNORE for p in path.parts)
        and (not prefixes or any(path.is_relative_to(p) for p in prefixes))
    )


def test_file(rel):
    path = Path(rel)
    return (
        bool({"test", "tests", "__tests__"}.intersection(path.parts))
        or path.stem.startswith("test_")
        or path.stem.endswith(("_test", ".spec", ".test"))
    )


def local_paths(root, tracked):
    if tracked:
        return sorted(
            {
                os.fsdecode(name)
                for name in git(
                    root,
                    "ls-files",
                    "-z",
                    "--cached",
                    "--others",
                    "--exclude-standard",
                    "--",
                ).split(b"\0")
                if name
            }
        )
    paths = []
    for folder, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d not in IGNORE and not d.startswith(".")]
        paths.extend(str((Path(folder) / name).relative_to(root)) for name in names)
    return sorted(paths)


def net_removals(patch, prefixes):
    """Count net deletions once per commit, ignoring moves and changed arguments."""
    additions = Counter()
    deleted = defaultdict(list)
    path = None
    line = None
    for raw in patch.splitlines():
        if raw.startswith("diff --git "):
            line = path = None
        elif line is None and raw.startswith(("--- a/", "+++ b/")):
            rel = raw[6:].rstrip("\t")
            path = rel if source(rel, prefixes) and not test_file(rel) else None
        elif match := HUNK.match(raw):
            line = int(match[1])
        elif path and line is not None:
            if raw.startswith("-"):
                for name in calls_in_line(raw[1:]):
                    deleted[name].append((path, line))
                line += 1
            elif raw.startswith("+"):
                additions.update(calls_in_line(raw[1:]))
            elif raw.startswith(" "):
                line += 1
    for name, locations in deleted.items():
        if len(locations) > additions[name]:
            yield name, locations[0]


def history(root, args, stats):
    if not git(root, "rev-list", "--all", "--max-count=1").strip():
        stats["history"] = "no commits"
        return []
    lines = (
        git(
            root,
            "log",
            "--no-merges",
            f"--max-count={args.max_commits + 1}",
            f"--since={args.since}",
            "--format=%H%x00%s",
            "HEAD",
            "--",
        )
        .decode(errors="replace")
        .split("\n")
    )
    lines = [line for line in lines if "\x00" in line]
    stats.update(
        history="HEAD",
        commits=min(len(lines), args.max_commits),
        fixes=0,
        truncated_history=len(lines) > args.max_commits,
        since=args.since,
        shallow=git(root, "rev-parse", "--is-shallow-repository").strip() == b"true",
    )
    occurrences = defaultdict(list)
    for line in lines[: args.max_commits]:
        sha, subject = line.split("\0", 1)
        if not FIX.search(subject):
            continue
        stats["fixes"] += 1
        patch = git(
            root,
            "show",
            "--no-ext-diff",
            "--no-textconv",
            "--no-renames",
            "--src-prefix=a/",
            "--dst-prefix=b/",
            "--format=",
            "--no-color",
            "-U0",
            sha,
            "--",
            *(str(p) for p in args.paths),
        )
        for name, (path, number) in net_removals(
            patch.decode(errors="replace"), args.paths
        ):
            occurrences[name].append({"commit": sha, "file": path, "line": number})
    return [
        candidate(
            HISTORY,
            name,
            f"{name} removed in {len(hits)} fix commits",
            hits,
            hint="Inspect the parent lines and replacements. Rule out renames and bulk cleanups.",
        )
        for name, hits in occurrences.items()
        if len(hits) >= args.min_fixes
    ]


def analyze(args):
    root = args.repo.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("expected a repository directory")
    for path in args.paths:
        if (
            path.is_absolute()
            or ".." in path.parts
            or not (root / path).resolve().is_relative_to(root)
        ):
            raise ValueError("paths must be relative to the repository")
    enabled = set(args.only.split(",") if args.only else (*STATIC, HISTORY))
    if args.forbid:
        enabled.add("module_dependency")
    if enabled - set((*STATIC, *OPTIONAL, HISTORY)):
        raise ValueError("unknown miner, see --help")
    rules = []
    for rule in args.forbid:
        if not re.fullmatch(r"[\w/-]+:[\w-]+", rule):
            raise ValueError("expected --forbid source/folder:module")
        rules.append(rule.split(":"))
    if "module_dependency" in enabled and not rules:
        raise ValueError("module_dependency needs --forbid")
    stats = {"history": "disabled", "source_files": 0, "skipped_files": 0}
    results = []
    has_git = (root / ".git").exists() and not args.no_git
    if HISTORY in enabled and not args.no_git:
        if has_git:
            results.extend(history(root, args, stats))
        else:
            stats["history"] = "no Git checkout"
    if enabled - {HISTORY}:
        analyzer = Patterns(enabled, rules)
        paths = [rel for rel in local_paths(root, has_git) if source(rel, [])]
        tests = {
            Path(p)
            .stem.removeprefix("test_")
            .removesuffix("_test")
            .removesuffix(".test")
            .removesuffix(".spec")
            for p in paths
            if test_file(p) and (root / p).is_file()
        }
        for rel in paths:
            if not source(rel, args.paths) or test_file(rel):
                continue
            path = root / rel
            try:
                if (
                    path.resolve() != path
                    or not path.is_file()
                    or path.stat().st_size > 512_000
                ):
                    stats["skipped_files"] += 1
                    continue
                text = path.read_text(encoding="utf-8")
                if "\0" in text or any(
                    len(line) > 10_000 for line in text.splitlines()
                ):
                    stats["skipped_files"] += 1
                    continue
                analyzer.observe(rel, text, tests)
                stats["source_files"] += 1
            except (OSError, UnicodeError, SyntaxError, RecursionError):
                stats["skipped_files"] += 1
        results.extend(analyzer.collect())
        stats["limits"] = sorted(analyzer.limits)
    decisions = {}
    if args.triage:
        decisions = json.loads(args.triage.read_text(encoding="utf-8"))
        if not isinstance(decisions, dict) or any(
            x not in ("accept", "defer", "reject") for x in decisions.values()
        ):
            raise ValueError("triage must map ids to accept, defer or reject")
    for item in results:
        item["decision"] = decisions.get(item["id"], "review")
    results.sort(key=lambda c: (-c["score"], c["id"]))
    stats["rejected"] = sum(c["decision"] == "reject" for c in results)
    visible = [c for c in results if c["decision"] != "reject"]
    stats["omitted_candidates"] = max(0, len(visible) - args.limit)
    return {"coverage": stats, "candidates": visible[: args.limit]}


def markdown(result):
    print("# Pattern candidates\n")
    print("Coverage", json.dumps(result["coverage"], sort_keys=True))
    for hit in result["candidates"]:
        print(f"\n## {hit['title']}\n")
        print(
            f"`{hit['id']}` · score {hit['score']} · {hit['decision']} · {hit['occurrences']} occurrences\n"
        )
        for ev in hit["evidence"][:5]:
            commit = ev["commit"][:10] + "^:" if "commit" in ev else ""
            line = f":{ev['line']}" if "line" in ev else ""
            print(f"- `{commit}{ev['file']}{line}`")
        print("\n" + hit["review"])
    if not result["candidates"]:
        print("\nNo candidates met the thresholds in this scope.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument(
        "--only",
        help="Comma-separated names: " + ", ".join((*STATIC, HISTORY, *OPTIONAL)),
    )
    parser.add_argument("--paths", type=Path, nargs="+", default=[])
    parser.add_argument("--since", type=since, default="2y")
    parser.add_argument("--max-commits", type=int, default=500)
    parser.add_argument("--min-fixes", type=int, default=3)
    parser.add_argument("--no-git", action="store_true")
    parser.add_argument(
        "--forbid", action="append", default=[], metavar="FOLDER:MODULE"
    )
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--triage", type=Path)
    parser.add_argument("--format", choices=("markdown", "json"), default="markdown")
    args = parser.parse_args()
    if min(args.limit, args.min_fixes, args.max_commits) < 1:
        parser.error("limits must be positive")
    result = analyze(args)
    if args.format == "json":
        print(json.dumps(result, indent=2))
    else:
        markdown(result)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        sys.exit(f"error: {error}")
