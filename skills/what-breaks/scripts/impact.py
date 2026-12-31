#!/usr/bin/env python3
"""Collect candidate references or check and render an agent-authored impact report."""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from related import related  # noqa: E402
from provenance import snapshot  # noqa: E402
from review import context, diagram, review, violations  # noqa: E402
from tracing import SOURCE, Graph  # noqa: E402

DIMENSIONS = (
    "api_consumer",
    "data_schema",
    "state_cache",
    "jobs_events",
    "config_secrets",
    "security_privacy",
    "observability",
    "rollout_rollback",
    "tests",
)
MAX_BYTES = 2_000_000
SKIP = {".git", "node_modules", ".venv", "__pycache__", "dist", "build", "vendor"}
DECLARATION = re.compile(
    r"^[+-]\s*(?:(?:export|default|async|public|private|static)\s+)*"
    r"(?:def|class|function|interface|type|const|enum|func|struct)\s+([A-Za-z_]\w*)",
    re.M,
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def git(root, *args):
    result = subprocess.run(
        ["git", "--no-pager", "-C", str(root), *args],
        env={**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_NO_LAZY_FETCH": "1"},
        capture_output=True,
        timeout=45,
    )
    require(
        result.returncode == 0,
        f"Git {args[0]} failed. Check the repository and revision.",
    )
    return result.stdout


def revision(root, rev):
    require((root / ".git").exists(), "use the Git checkout root for revision checks")
    require(isinstance(rev, str) and bool(rev), "missing revision")
    return (
        git(root, "rev-parse", "--verify", "--end-of-options", f"{rev}^{{commit}}")
        .decode()
        .strip()
    )


def local_file(root, rel):
    require(
        rel
        and not Path(rel).is_absolute()
        and "\\" not in rel
        and not any(x in ("", ".", "..", ".git") for x in rel.split("/")),
        f"invalid relative path: {rel}",
    )
    path = root
    for part in rel.split("/"):
        path = path / part
        require(not path.is_symlink(), f"symlink in evidence path: {rel}")
    return path


def scan(root, symbols, base, limit, depth, history, versions):
    """Search a working tree. Never print source lines or execute a project helper."""
    require(symbols or base, "provide --symbol or --base")
    changed = []
    inferred = []
    graph = Graph(symbols, depth, limit)
    cached = {}
    if base:
        sha = revision(root, base)
        flags = ["diff", "--no-ext-diff", "--no-textconv", "--no-renames", "--no-color"]
        changed = [
            os.fsdecode(s)
            for s in git(root, *flags, "--name-only", "-z", sha, "--").split(b"\0")
            if s
        ]
        patch = git(root, *flags, "-U0", sha, "--").decode(errors="replace")
        inferred = sorted(set(DECLARATION.findall(patch)))
        sources = [
            p
            for p in changed
            if Path(p).suffix in SOURCE and not SKIP.intersection(Path(p).parts)
        ]
        if len(sources) > 120:
            graph.notices.add("Detailed change analysis limited to 120 source files")
        for rel in sources[:120]:
            try:
                file = local_file(root, rel)
                if file.exists() and (
                    not file.is_file() or file.stat().st_size > MAX_BYTES
                ):
                    raise ValueError("oversize")
                current = file.read_text(encoding="utf-8") if file.exists() else ""
                blob = git(
                    root, "--literal-pathspecs", "ls-tree", "-lz", sha, "--", rel
                )
                before = ""
                if blob:
                    if (
                        not blob.startswith(b"100")
                        or int(blob.split(b"\t")[0].split()[-1]) > MAX_BYTES
                    ):
                        raise ValueError("non-regular")
                    before = git(root, "cat-file", "blob", sha + ":" + rel).decode()
                delta = git(root, "--literal-pathspecs", *flags, "-U0", sha, "--", rel)
                graph.add(rel, current)
                cached[rel] = current
                if versions is not None and rel.endswith(".py"):
                    try:
                        versions[rel] = (
                            violations(before, rel),
                            violations(current, rel),
                        )
                    except (SyntaxError, ValueError, RecursionError):
                        graph.notices.add("Some issue origins could not be compared")
                inferred.extend(sorted(graph.change(rel, before, current, delta)))
            except (ValueError, OSError, RecursionError):
                graph.notices.add("Some changed files could not be inspected")
    terms = list(dict.fromkeys(symbols + inferred))
    require(
        all(s.strip() and "\n" not in s and len(s) <= 200 for s in symbols),
        "use nonempty single-line symbols of up to 200 characters",
    )
    patterns = {
        s: re.compile(r"(?<!\w)" + re.escape(s) + r"(?!\w)") for s in terms[:32]
    }
    if (root / ".git").exists():
        paths = []
        listing = git(
            root,
            "ls-files",
            "-t",
            "-z",
            "--cached",
            "--others",
            "--exclude-standard",
            "--",
        )
        for entry in listing.split(b"\0"):
            if not entry:
                continue
            rel = os.fsdecode(entry[2:])
            paths.append(rel)
            if versions is not None and entry.startswith(b"? "):
                versions[rel] = None  # Untracked consumers have no compared base.
        scope = "tracked and non-ignored untracked files"
    else:
        paths = [
            str((Path(d) / f).relative_to(root))
            for d, dirs, files in walk(root)
            for f in files
        ]
        scope = "local files without Git ignore rules"
    hits = []
    inspected = set()
    skipped = scanned = 0
    truncated = False
    for rel in sorted(set(paths)):
        name = Path(rel).name.lower()
        if (
            SKIP.intersection(Path(rel).parts)
            or name.startswith(".env")
            or name.endswith((".pem", ".key"))
        ):
            skipped += 1
            continue
        try:
            path = local_file(root, rel)
            if not path.is_file() or path.stat().st_size > MAX_BYTES:
                skipped += 1
                continue
            text = cached[rel] if rel in cached else path.read_text(encoding="utf-8")
        except (ValueError, OSError):
            skipped += 1
            continue
        if "\0" in text:
            skipped += 1
            continue
        scanned += 1
        inspected.add(rel)
        if rel not in cached and patterns:
            graph.add(rel, text)
        if not patterns or truncated:
            continue
        for number, line in enumerate(text.splitlines(), 1):
            matched = [term for term, regex in patterns.items() if regex.search(line)]
            if not matched:
                continue
            if len(hits) >= limit:
                truncated = True
                break
            hits.append({"locator": f"{rel}:{number}", "terms": matched})
    impact = graph.build()
    if base and changed:
        history_data = b""
        if history:
            try:
                history_data = git(
                    root,
                    "log",
                    "--no-merges",
                    "--no-renames",
                    "--no-ext-diff",
                    "--no-textconv",
                    "--format=%x00commit=%H%x00",
                    "-z",
                    "--name-only",
                    f"--max-count={history}",
                    sha,
                    "--",
                )
            except (ValueError, subprocess.SubprocessError):
                impact["limits"].append("Co-change history unavailable")
        related(impact, inspected, changed, history_data)
    evidence = (
        set(changed)
        | {e["file"] for e in impact["edges"]}
        | {t["file"] for t in impact["tests"]}
    )
    evidence.update(h["locator"].rsplit(":", 1)[0] for h in hits)
    return {
        "schema": "what-breaks/v1",
        "provenance": snapshot(
            root,
            evidence,
            dict(mode="diff" if base else "symbols", symbols=symbols, depth=depth),
            sha if base else None,
        ),
        "impact": impact,
        "scope": scope,
        "hint": None
        if patterns
        else "No producers resolved. Supply --symbol for changed keys or values.",
        "changed": changed,
        "symbols": list(patterns),
        "omitted_symbols": max(0, len(terms) - len(patterns)),
        "searched_files": scanned,
        "skipped_files": skipped,
        "truncated": truncated,
        "leads": hits,
    }


def walk(root):
    for folder, dirs, files in os.walk(root):
        dirs[:] = sorted(name for name in dirs if name not in SKIP)
        yield folder, dirs, files


def check_ref(root, ref):
    """Resolve concrete locators against the designated working tree or Git object."""
    loc = field(ref, "locator")
    kind = field(ref, "artifact_type")
    if kind == "diff":
        match = re.fullmatch(r"git:([^\s:]+?)\.\.([^\s:]+)", loc)
        require(match and "..." not in loc, "expected git:BASE..HEAD")
        left, right = (revision(root, s) for s in match.groups())
        content = git(root, "diff", "--no-ext-diff", "--no-textconv", left, right, "--")
        require(content, "empty diff")
    else:
        require(
            kind
            in {
                "file",
                "test",
                "contract",
                "code_flow",
                "config",
                "log",
                "trace",
                "query",
                "ticket",
                "other",
            },
            f"unsupported artifact type {kind}",
        )
        match = re.fullmatch(r"([^:\r\n]+)(?::(\d+)(?:-(\d+))?)?", loc)
        require(match, "expected local path[:line[-line]]")
        rel, first, last = match.groups()
        path = local_file(root, rel)
        if "revision" in ref:
            sha = revision(root, ref["revision"])
            tree = git(root, "--literal-pathspecs", "ls-tree", "-z", sha, "--", rel)
            require(tree.startswith(b"100"), f"missing regular file at revision: {rel}")
            obj = f"{sha}:{rel}"
            require(
                int(git(root, "cat-file", "-s", obj)) <= MAX_BYTES, "file too large"
            )
            content = git(root, "cat-file", "blob", obj)
        else:
            require(path.is_file(), f"missing evidence file: {rel}")
            require(path.stat().st_size <= MAX_BYTES, f"file too large: {rel}")
            content = path.read_bytes()
        if first:
            require(
                1 <= int(first) <= int(last or first) <= len(content.splitlines()),
                f"line out of range: {loc}",
            )
    if "sha256" in ref:
        require(
            hashlib.sha256(content).hexdigest() == ref["sha256"], f"stale digest: {loc}"
        )


def field(obj, key):
    val = obj.get(key) if isinstance(obj, dict) else None
    require(isinstance(val, str) and val.strip(), f"missing or empty {key}")
    return val


def rows(obj, key):
    val = obj.get(key) if isinstance(obj, dict) else None
    require(isinstance(val, list), f"expected list: {key}")
    return val


def keyed(obj, key, id_key):
    data = rows(obj, key)
    out = {field(row, id_key): row for row in data}
    require(len(out) == len(data), f"duplicate {id_key}")
    return out


def validate(report, root):
    require(
        field(report, "schema_version") == "impact_report_v1", "unsupported version"
    )
    field(report, "report_id")
    field(report, "title")
    refs = keyed(report, "artifact_refs", "ref_id")
    for ref in refs.values():
        check_ref(root, ref)
    change = report.get("change")
    field(change, "summary")
    field(change, "boundary")
    sources = rows(change, "source_refs")
    require(sources and set(sources) <= refs.keys(), "unresolved source references")
    dims = keyed(report, "dimensions", "dimension")
    require(
        set(dims) == set(DIMENSIONS), "cover each of the nine dimensions exactly once"
    )
    affected = set()
    for name, item in dims.items():
        status = field(item, "status")
        require(
            status in {"affected", "unknown", "none_found"},
            f"invalid status for {name}",
        )
        require(
            field(item, "confidence") in {"low", "medium", "high"}, "invalid confidence"
        )
        field(item, "summary")
        links = rows(item, "evidence")
        if status == "affected":
            require(links, f"missing evidence for {name}")
            affected.add(name)
        if status == "unknown":
            field(item, "follow_up")
        for link in links:
            require(field(link, "ref_id") in refs, f"unresolved evidence for {name}")
            require(
                field(link, "claim_type") in {"observation", "inference"},
                "invalid claim type",
            )
        for key in ("failure_modes", "affected_surfaces"):
            if key in item:
                require(
                    all(isinstance(v, str) and v.strip() for v in rows(item, key)),
                    f"invalid {key}",
                )
    for v in keyed(report, "verification_items", "verification_id").values():
        require(
            field(v, "dimension") in dims and isinstance(v.get("required"), bool),
            "invalid verification",
        )
        field(v, "objective")
        field(v, "method")
        if "evidence_refs" in v:
            require(
                set(rows(v, "evidence_refs")) <= refs.keys(),
                "unresolved verification evidence",
            )
    unknowns = keyed(report, "unknowns", "unknown_id")
    for u in unknowns.values():
        field(u, "question")
        field(u, "owner_or_source")
        require(
            u.get("blocks", "none")
            in {"planning", "implementation", "release", "none"},
            "invalid blocker",
        )
    summary = report.get("summary")
    require(
        field(summary, "risk_level") in {"low", "medium", "high", "critical"},
        "invalid risk",
    )
    require(
        set(rows(summary, "affected_dimensions")) == affected,
        "affected dimensions disagree",
    )
    require(
        isinstance(summary.get("release_blocked"), bool),
        "missing release_blocked boolean",
    )
    if any(u.get("blocks") == "release" for u in unknowns.values()):
        require(summary["release_blocked"], "open release blocker contradicts summary")
    return refs


def render(report, refs):
    summary = report["summary"]
    change = report["change"]
    out = [
        f"# {report['title']}",
        "",
        f"Risk **{summary['risk_level']}** · Release blocked **{'yes' if summary['release_blocked'] else 'no'}**",
        "",
        change["summary"],
        change["boundary"],
        summary.get("notes", ""),
        "",
    ]
    for item in report["dimensions"]:
        out.extend(
            [
                f"## {item['dimension']} · {item['status']} ({item['confidence']})",
                "",
                item["summary"],
            ]
        )
        for evidence in item["evidence"]:
            loc = refs[evidence["ref_id"]]
            at = " @ " + loc["revision"] if "revision" in loc else ""
            out.append(f"- {evidence['claim_type']} `{loc['locator']}{at}`")
        for failure in item.get("failure_modes", []):
            out.append(f"- Risk · {failure}")
        if item.get("follow_up"):
            out.append(f"- Check · {item['follow_up']}")
        out.append("")
    out.append("## Verification")
    for v in report["verification_items"]:
        tag = "required" if v["required"] else "optional"
        out.append(f"- [ ] {v['objective']} ({tag}) — {v['method']}")
    if report["unknowns"]:
        out.extend(["", "## Unresolved"])
        out.extend(
            f"- {u['question']} — {u['owner_or_source']}" for u in report["unknowns"]
        )
    return "\n".join(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("scan", "validate", "render"):
        subparser = sub.add_parser(command)
        subparser.add_argument("--repo", type=Path, default=Path.cwd())
        if command == "scan":
            subparser.add_argument("--symbol", action="append", default=[])
            subparser.add_argument(
                "--base", help="Compare the working tree to this Git revision"
            )
            subparser.add_argument("--limit", default=80, type=int)
            subparser.add_argument("--depth", default=4, type=int)
            subparser.add_argument(
                "--history",
                default=200,
                type=int,
                help="base commits to check for related tests, zero disables",
            )
            subparser.add_argument(
                "--format", choices=["json", "pr", "mermaid"], default="json"
            )
            subparser.add_argument("--patterns", type=Path)
            subparser.add_argument("--memory", type=Path)
        else:
            subparser.add_argument("report", type=Path)
            if command == "render":
                subparser.add_argument(
                    "--format", choices=("markdown", "verification"), default="markdown"
                )
    args = parser.parse_args()
    root = args.repo.resolve(strict=True)
    require(root.is_dir(), "expected a repository directory")
    if args.command == "scan":
        require(args.limit > 0, "limit must be positive")
        require(0 < args.depth <= 20, "use a depth of 1 to 20")
        require(0 <= args.history <= 5000, "history must be between 0 and 5000")
        versions = {} if args.patterns or args.memory else None
        result = scan(
            root, args.symbol, args.base, args.limit, args.depth, args.history, versions
        )
        result["context"] = context(result, args.patterns, args.memory, root, versions)
        if args.format == "json":
            print(json.dumps(result, indent=2))
        else:
            print((review if args.format == "pr" else diagram)(result))
        return
    report = json.loads(args.report.read_text(encoding="utf-8"))
    refs = validate(report, root)
    if args.command == "validate":
        print(f"OK · {len(refs)} evidence locations checked")
    elif args.format == "verification":
        print(
            json.dumps(
                {
                    "report_id": report["report_id"],
                    "items": report["verification_items"],
                    "unresolved_unknowns": report["unknowns"],
                },
                indent=2,
            )
        )
    else:
        print(render(report, refs))


if __name__ == "__main__":
    try:
        main()
    except (
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        OSError,
        subprocess.SubprocessError,
    ) as exc:
        sys.exit(f"error: {exc}")
