#!/usr/bin/env python3
"""Preview, save or recall reviewed project decisions in docs/memory."""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from datetime import date
from fnmatch import fnmatchcase
from functools import cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from records import (  # noqa: E402
    STORE,
    check,
    flags,
    graph,
    location,
    normalize,
    owned,
    pending,
    read_entries,
    serialize,
    unique,
    views,
)


def matches(path, pattern):
    parts = Path(path).parts
    glob = Path(pattern).parts

    @cache
    def visit(i, j):
        if j == len(glob):
            return i == len(parts)
        if glob[j] == "**":
            return visit(i, j + 1) or (i < len(parts) and visit(i + 1, j))
        return i < len(parts) and fnmatchcase(parts[i], glob[j]) and visit(i + 1, j + 1)

    return visit(0, 0)


def changes(root, base, head):
    check((root / ".git").exists(), "choose a Git root or provide explicit files")

    def git(*args):
        result = subprocess.run(
            ["git", "--no-pager", "-C", str(root), *args],
            capture_output=True,
            env={**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_NO_LAZY_FETCH": "1"},
            timeout=30,
        )
        check(result.returncode == 0, "could not read the requested Git diff")
        return result.stdout

    def commit(rev):
        return (
            git("rev-parse", "--verify", "--end-of-options", rev + "^{commit}")
            .decode()
            .strip()
        )

    left = commit(base)
    diff = left + "..." + commit(head) if head else left
    paths = git(
        "diff",
        "--no-renames",
        "--no-ext-diff",
        "--no-textconv",
        "--name-only",
        "-z",
        diff,
        "--",
    )
    return [os.fsdecode(p) for p in paths.split(b"\0") if p]


def select(items, paths, topics, teams, limit, history, is_diff):
    replaced, active = graph(items)
    scores = {}
    reasons = {}
    mandatory = set()
    requested = bool(paths or topics or teams) or is_diff
    for key, e in items.items():
        if key not in active and not history:
            continue
        hits = [g for g in e["paths"] if any(matches(p, g) for p in paths)]
        matched_topics = set(topics) & set(e["topics"])
        matched_teams = set(teams) & set(e["teams"])
        core = e["tier"] == 0 and not pending(e) and key in active and not active[key]
        if not (hits or matched_topics or matched_teams):
            if is_diff or (requested and not core) or (e["tier"] == 2 and not history):
                continue
        score = max(
            (3 if g in paths else 2 if g.endswith("/**") else 1 for g in hits),
            default=0,
        )
        age = max(0, (date.today() - date.fromisoformat(e["decided_on"])).days)
        score += (
            2 * bool(matched_topics)
            + bool(matched_teams)
            + (e["priority"] == "high")
            + max(0, 1 - age / 365)
        )
        scores[key] = score
        reasons[key] = sorted(set(hits) | matched_topics | matched_teams) or [
            "core" if core else "recent"
        ]
        if core or e.get("risk") or active.get(key):
            mandatory.add(key)
    ordered = sorted(scores, key=lambda k: (-scores[k], k))
    if history:
        ordered.sort(key=lambda k: items[k]["decided_on"], reverse=True)
    chosen = set(ordered[:limit]) | mandatory
    for key in list(chosen):
        for dep in items[key].get("depends_on", []):
            while dep in replaced:
                dep = replaced[dep]
            if dep in active:
                chosen.add(dep)
                reasons.setdefault(dep, ["dependency"])
    queue = list(chosen)
    while queue:
        key = queue.pop()
        for peer in active.get(key, set()) - chosen:
            chosen.add(peer)
            queue.append(peer)
            reasons.setdefault(peer, ["conflict"])
    results = []
    for key in [*ordered, *sorted(chosen - set(ordered))]:
        if key not in chosen:
            continue
        e = items[key]
        tags = flags(e, active.get(key, set()))
        if key in replaced:
            tags.append("superseded by " + replaced[key])
        if e["status"] == "archived":
            tags.append("archived")
        results.append(
            {
                **e,
                "file": (STORE / location(e)).as_posix(),
                "flags": tags,
                "matched": reasons[key],
            }
        )
    return {"entries": results, "also_related": [k for k in ordered if k not in chosen]}


def recall(items, root, args):
    diff = args.command == "diff"
    paths = args.paths
    if diff:
        check(
            not paths or (not args.base and not args.head),
            "choose explicit files or Git revisions",
        )
        paths = paths or changes(root, args.base or "HEAD", args.head)
    result = select(
        items, paths, args.topics, args.teams, args.limit, args.history, diff
    )
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return
    for entry in result["entries"]:
        print(f"## {entry['id']} · {entry['summary']}")
        if entry["flags"]:
            print(" · ".join(entry["flags"]))
        print(entry["body"])
        if entry.get("risk"):
            print("Risk ·", entry["risk"])
        print(f"Source · {entry['source']} · {entry['file']}\n")
    if not result["entries"]:
        print("No decisions matched the requested scope.")
    if result["also_related"]:
        print("Also related ·", ", ".join(result["also_related"]))


def plan(store, items, args, *, announce=True):
    new = None
    if args.command == "capture":
        entry = normalize(
            json.loads(args.input.read_text(encoding="utf-8"), object_pairs_hook=unique)
        )
        check(
            entry["id"] not in items,
            "entry already exists. Use a new id and supersedes for a replacement.",
        )
        check(entry["status"] == "active", "new entries must be active")
        _, active = graph(items)
        if entry.get("supersedes"):
            check(entry["supersedes"] in active, "predecessor is no longer active")
        for key in sorted(active):
            other = items[key]
            if (
                announce
                and other["kind"] == entry["kind"]
                and set(entry["topics"]) & set(other["topics"])
            ):
                print(f"Related {other['kind']} · {key}", file=sys.stderr)
        items[entry["id"]] = entry
        new = store / location(entry)
        check(
            not new.parent.is_symlink() and not new.is_symlink() and not new.exists(),
            "unsafe entry target",
        )
    updates = {}
    if new:
        updates[new] = serialize(entry)
    if args.command == "init" and not items:
        # Git omits empty directories. Preserve an empty store across clones.
        marker = store / "entries" / ".gitkeep"
        if not marker.exists():
            updates[marker] = ""
    for name, content in views(items).items():
        path = store / name
        check(not path.is_symlink(), f"refusing linked {name}")
        if path.exists():
            check(owned(path), f"preserve manual edits to {name} before regenerating")
            if content == path.read_text(encoding="utf-8"):
                continue
        updates[path] = content
    return new, updates


def write(new, updates):
    # Publish a complete file in one step. Never replace an existing entry.
    for path, content in updates.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
            temp = Path(f.name)
            f.write(content.encode())
        try:
            if path == new or not path.exists():
                os.link(temp, path)
            else:
                check(owned(path), "refusing to replace a manual file")
                os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)


def run(args):
    root = args.repo.resolve(strict=True)
    check(root.is_dir(), "expected a project root")
    store = root / STORE
    for folder in (root / "docs", store, store / "entries"):
        check(
            not folder.is_symlink() and (not folder.exists() or folder.is_dir()),
            "memory directories must be local directories without symlinks",
        )
    if args.command in ("recall", "diff"):
        check(args.limit > 0, "limit must be positive")
        check(
            (store / "entries").is_dir(),
            "no team memory here. Check the repository root.",
        )
        recall(read_entries(store), root, args)
        return
    if args.command == "doctor":
        check((store / "entries").is_dir(), "no team memory here")
        items = read_entries(store)
        _, updates = plan(store, items, args)
        check(
            not updates, "stale or missing views: " + ", ".join(p.name for p in updates)
        )
        _, active = graph(items)
        for key in sorted(active):
            tags = flags(items[key], active[key])
            if tags:
                print(key, " · ".join(tags))
        print(f"OK · {len(items)} entries, {len(active)} active")
        return
    if args.command == "index":
        check((store / "entries").is_dir(), "no team memory here")
    new, updates = plan(store, read_entries(store), args)
    if not args.write:
        print("Preview only. No changes written.")
        for path in updates:
            print(path.relative_to(root))
        if new:
            print(updates[new])
        return
    store.mkdir(parents=True, exist_ok=True)
    lock = store / ".write.lock"
    with lock.open("x"):
        try:
            # Reload under the lock so two captures cannot drop each other's index rows.
            fresh, output = plan(store, read_entries(store), args, announce=False)
            check(
                (new, updates) == (fresh, output),
                "memory changed during capture. Review and retry.",
            )
            (store / "entries").mkdir(exist_ok=True)
            write(new, updates)
        finally:
            lock.unlink()
    print(
        "Updated ·",
        ", ".join(str(p.relative_to(root)) for p in updates) or "already current",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("init", "capture", "recall", "diff", "index", "doctor"):
        p = sub.add_parser(name)
        p.add_argument("--repo", type=Path, default=Path.cwd())
        if name in ("init", "capture", "index"):
            p.add_argument("--write", action="store_true", help="apply the preview")
        if name == "capture":
            p.add_argument("--input", type=Path, required=True)
        if name in ("recall", "diff"):
            p.add_argument("--paths", "--files", nargs="+", default=[])
            p.add_argument("--limit", type=int, default=5)
            p.add_argument("--json", action="store_true")
        if name == "diff":
            p.add_argument("--base")
            p.add_argument("--head")
            p.set_defaults(topics=[], teams=[], history=False)
        if name == "recall":
            p.add_argument("--topics", nargs="+", default=[])
            p.add_argument("--teams", nargs="+", default=[])
            p.add_argument("--history", action="store_true")
    run(parser.parse_args())


if __name__ == "__main__":
    try:
        main()
    except (ValueError, TypeError, OSError, subprocess.SubprocessError) as exc:
        sys.exit(f"error: {exc}")
