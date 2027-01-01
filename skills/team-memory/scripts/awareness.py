"""Local Git evidence, review drafts and deterministic checks for approved records."""

import ast
import json
import os
import re
import subprocess
from collections import defaultdict
from datetime import date
from pathlib import Path

from records import check, graph, normalize, pending, unique
from provenance import verify
from receivers import dotted, keyword_names, receivers


def git(root, *args):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_OPTIONAL_LOCKS="0", GIT_NO_LAZY_FETCH="1")
    res = subprocess.run(
        ["git", "--no-pager", "-C", str(root), *args],
        capture_output=True,
        timeout=45,
        env=env,
    )
    check(not res.returncode, "could not read local Git history")
    return res.stdout


def commit(root, rev):
    check((root / ".git").exists(), "expected a Git root")
    return (
        git(root, "rev-parse", "--verify", "--end-of-options", rev + "^{commit}")
        .decode()
        .strip()
    )


def rename_pairs(data):
    parts = iter(data.split(b"\0"))
    for tag in parts:
        if not tag:
            continue
        old = os.fsdecode(next(parts, b""))
        if tag.startswith((b"R", b"C")):
            new = os.fsdecode(next(parts, b""))
            if tag.startswith(b"R") and new and old:
                yield old, new


def aliases(root, depth, head=None):
    """Walk backwards through recent first-parent renames. Never rewrite an entry."""
    if (
        not depth
        or not (root / ".git").exists()
        or not git(root, "rev-list", "--max-count=1", "--all").strip()
    ):
        return {}
    rev = commit(root, head or "HEAD")
    flags = ["-M", "--no-ext-diff", "--no-textconv", "--name-status", "-z"]
    edges = []
    if not head:
        edges.extend(rename_pairs(git(root, "diff", *flags, rev, "--")))
    raw = git(
        root,
        "log",
        "--first-parent",
        "--diff-merges=first-parent",
        "--format=",
        *flags,
        f"--max-count={depth}",
        rev,
        "--",
    )
    edges.extend(rename_pairs(raw))
    current = {}
    for old, new in edges:
        current.setdefault(old, current.get(new, new))
    result = defaultdict(set)
    for old, new in current.items():
        if old != new and (head or not (root / old).exists()):
            result[new].add(old)
    return result


def source_files(root):
    if (root / ".git").exists():
        return sorted(
            set(
                os.fsdecode(p)
                for p in git(
                    root, "ls-files", "-z", "--cached", "--others", "--exclude-standard"
                ).split(b"\0")
                if p
            )
        )
    result = []
    for folder, dirs, files in os.walk(root):
        dirs[:] = [
            d
            for d in dirs
            if not d.startswith(".")
            and d not in ("node_modules", "vendor", "venv", "build", "dist")
        ]
        result.extend((Path(folder) / f).relative_to(root).as_posix() for f in files)
    return sorted(result)


def artifact(root, path, schema):
    data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)
    return verify(root, data, schema)


def impact_paths(report):
    paths = set(report["changed"]) | {
        edge["file"] for edge in report["impact"]["edges"]
    }
    if not paths:
        paths = {row["locator"].rsplit(":", 1)[0] for row in report["leads"]}
    check(
        all(
            isinstance(p, str)
            and not Path(p).is_absolute()
            and ".." not in Path(p).parts
            for p in paths
        ),
        "invalid impact path",
    )
    return sorted(paths)


def draft(root, args):
    kind = "decision"
    extra = {}
    if args.patterns:
        candidates = artifact(root, args.patterns, "pattern-miner/v1")["candidates"]
        hits = [
            c
            for c in candidates
            if c.get("rule")
            and c.get("decision") not in ("defer", "reject")
            and (not args.candidate or c["id"] == args.candidate)
        ]
        check(len(hits) == 1, "select one reviewable pattern with --candidate ID")
        item = hits[0]
        rule = dict(item["rule"])
        if item.get("receiver") == "import":
            rule["binding"] = "import"
        kind = "guideline"
        extra = dict(rule=rule, pattern_id=item["id"])
        title = item["title"]
        source = "Pattern Miner " + item["id"]
        locations = item["evidence"] + item.get("remaining", [])
        paths = item.get("paths") or sorted(
            {e["file"] for e in locations} - set(item.get("ignore_files", []))
        )
        if item.get("ignore_files"):
            extra["exclude_paths"] = item["ignore_files"]
        if item.get("paths") and args.paths:
            for path in args.paths:
                check(
                    any(
                        path == scope
                        or (scope.endswith("/**") and path.startswith(scope[:-2]))
                        for scope in paths
                    ),
                    "cannot expand the mined scope. Rerun pattern-miner for those paths.",
                )
        traces = ", ".join(
            (e["commit"][:10] + "^:" if e.get("commit") else "")
            + e["file"]
            + ":"
            + str(e["line"])
            for e in locations[:4]
        )
        guidance = (
            f"Pass {rule['keyword']} explicitly when calling {rule['call']}."
            if rule["kind"] == "require_keyword"
            else f"Use {rule['replacement']} instead of {rule['call']} for matching callers."
        )
        detail = f"{guidance} Evidence at {traces}. Confirm the intended invariant and exceptions with the team."
    elif args.impact:
        report = artifact(root, args.impact, "what-breaks/v1")
        paths = impact_paths(report)
        check(paths, "no impacted paths")
        title = "Review impact on " + paths[0]
        source = "What Breaks · " + ", ".join(report["changed"][:3] or paths[:1])
        kind = "note"
        detail = f"Verify {len(report['impact']['edges'])} caller locations and {len(report['impact']['tests'])} potential test files. Record the agreed behavior after review."
    else:
        if args.pr:
            pr = json.loads(
                args.pr.read_text(encoding="utf-8"), object_pairs_hook=unique
            )
            title = pr["title"]
            detail = pr.get("body") or ""
            check(isinstance(title, str) and isinstance(detail, str), "invalid PR text")
            source = pr.get("url") or pr.get("html_url") or ("PR #" + str(pr["number"]))
            paths = [
                f if isinstance(f, str) else f.get("path", f.get("filename"))
                for f in pr.get("files", [])
            ]
        else:
            sha = commit(root, args.commit)
            title, detail = (
                git(root, "show", "-s", "--format=%s%x00%b", sha)
                .decode(errors="replace")
                .split("\0", 1)
            )
            source = "Git " + sha
            paths = [
                os.fsdecode(p)
                for p in git(
                    root,
                    "diff-tree",
                    "--root",
                    "--no-commit-id",
                    "--name-only",
                    "-r",
                    "-z",
                    sha,
                ).split(b"\0")
                if p
            ]
        paragraphs = [
            " ".join(p.split()) for p in re.split(r"\n\s*\n", detail) if p.strip()
        ]
        cues = [
            p
            for p in paragraphs
            if re.search(
                r"\b(because|instead|decided|reason|therefore|avoid|ensure|must|rationale|preserve|karar|çünkü)\b",
                p,
                re.I,
            )
        ]
        detail = (
            "\n\n".join((cues or paragraphs)[:3])[:1200]
            or "Rationale missing. Verify the intended trade-off before recording."
        )
    slug = re.sub("[^a-z0-9]+", "-", title.lower())[:80].strip("-")
    return normalize(
        dict(
            id=args.id or slug,
            kind=kind,
            summary=title[:200],
            body=detail,
            source=source,
            topics=args.topics,
            paths=args.paths or paths,
            **extra,
        )
    )


def conflicts(path, text, rule):
    name = rule["call"]
    if path.endswith(".py"):
        for node, (actual, bound) in receivers(ast.parse(text), path).items():
            if rule.get("binding") == "import":
                if not bound or actual != name:
                    continue
            elif name not in (actual, dotted(node.func)):
                continue
            if rule["kind"] == "require_keyword":
                keys = keyword_names(node)
                if rule["keyword"] in keys:
                    continue
                if None in keys:
                    yield node.lineno, None
                else:
                    yield (
                        node.lineno,
                        "missing explicit " + rule["keyword"] + " in " + name,
                    )
            else:
                yield node.lineno, "review " + name + " against " + rule["replacement"]
    elif rule["kind"] == "replace_call" and not rule.get("binding"):
        for no, line in enumerate(text.splitlines(), 1):
            if not line.lstrip().startswith(("//", "/*", "*")) and re.search(
                r"(?<![\w.])" + re.escape(name) + r"\s*\(", line
            ):
                yield (
                    no,
                    "possible use of " + name + " instead of " + rule["replacement"],
                )


def inspect(root, entries, paths, renames, matches, stale_days, inventory=False):
    warnings = []
    findings = []
    checked = 0
    skipped = 0
    for entry in entries:
        key = entry["id"]
        patterns = entry["paths"]
        flags = entry["flags"]
        if "review due" in flags or (
            stale_days
            and (date.today() - date.fromisoformat(entry["decided_on"])).days
            >= stale_days
        ):
            warnings.append(key + " · review age or due date")
        if inventory:
            for pattern in patterns:
                if not any(matches(path, pattern) for path in paths):
                    warnings.append(key + " · no current files for " + pattern)
        rule = entry.get("rule")
        for path in entry["matched_paths"]:
            for prev in sorted(renames.get(path, ())):
                if any(matches(prev, p) and not matches(path, p) for p in patterns):
                    warnings.append(key + " · moved " + prev + " → " + path)
            if (
                not rule
                or pending(entry)
                or any(
                    flag.startswith(("conflict ", "archived", "superseded"))
                    for flag in flags
                )
            ):
                continue
            if Path(path).suffix not in {
                ".py",
                ".js",
                ".jsx",
                ".ts",
                ".tsx",
                ".mjs",
                ".cjs",
            }:
                continue
            if (
                rule["kind"] == "require_keyword" or rule.get("binding")
            ) and not path.endswith(".py"):
                continue
            file = root / path
            try:
                if (
                    not file.is_file()
                    or file.resolve() != file
                    or not file.is_relative_to(root)
                    or ".." in file.parts
                    or file.stat().st_size > 512_000
                ):
                    warnings.append(key + " · not checked " + path)
                    skipped += 1
                    continue
                text = file.read_text(encoding="utf-8")
                for line, reason in conflicts(path, text, rule):
                    if reason is None:
                        warnings.append(
                            f"{key} · {path}:{line} · cannot verify {rule['keyword']} "
                            f"in {rule['call']} with dynamic keyword arguments"
                        )
                        skipped += 1
                        continue
                    findings.append(
                        dict(
                            id=key,
                            file=path,
                            line=line,
                            reason=reason,
                            source=entry["source"],
                            rationale=entry["body"],
                            rule=rule,
                        )
                    )
                checked += 1
            except (OSError, ValueError, SyntaxError, RecursionError):
                warnings.append(key + " · not checked " + path)
                skipped += 1
    status = "partial" if skipped else "checked" if checked else "no-applicable-checks"
    return dict(checks=findings, check_status=status, warnings=sorted(set(warnings)))


def onboard(items, limit):
    _, active = graph(items)
    print("# Team decisions\n")
    for title, subset in [
        (
            "Start here",
            [
                k
                for k in active
                if items[k]["tier"] == 0 and not pending(items[k]) and not active[k]
            ],
        ),
        (
            "Open questions",
            [
                k
                for k in active
                if active[k] or pending(items[k]) or items[k].get("risk")
            ],
        ),
        (
            "Recent scoped decisions",
            [
                k
                for k in active
                if items[k]["tier"] != 0
                and not pending(items[k])
                and not active[k]
                and not items[k].get("risk")
            ],
        ),
    ]:
        print("## " + title + "\n")
        if not subset:
            print("None recorded.\n")
        ordered = sorted(
            subset, key=lambda k: (items[k]["decided_on"], k), reverse=True
        )
        for key in ordered[:limit]:
            e = items[key]
            print(f"- {e['summary']} (`{key}`, {e['decided_on']})")
            line = e["body"].splitlines()[0]
            print(
                "  "
                + line[:260]
                + ("…" if len(line) > 260 or "\n" in e["body"] else "")
            )
            print(
                "  Scope · "
                + ", ".join(e["paths"] or e["topics"])
                + " · "
                + e["source"]
            )
            if pending(e):
                print("  Pending · " + ", ".join(pending(e)))
            if active[key]:
                print("  Conflicts · " + ", ".join(sorted(active[key])))
            if e.get("risk"):
                print("  Risk · " + e["risk"])
        if len(ordered) > limit:
            print(f"\n{len(ordered) - limit} more in INDEX.md.")
        print()
