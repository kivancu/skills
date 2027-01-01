"""Fallback evidence for tests reached by frameworks or dynamic dispatch."""

import os
from collections import Counter, defaultdict
from pathlib import Path

from tracing import test_path, test_support


def related(data, paths, changed, log):
    tests = {
        path
        for path in paths
        if test_path(path)
        and Path(path).suffix in {".py", ".js", ".jsx", ".ts", ".tsx", ".cjs", ".mjs"}
    }
    existing = {row["file"] for row in data["tests"]}
    sources = {p for p in changed if not test_path(p)}
    if not sources or not tests:
        return
    clues = {}
    # Keep filename matches distinct from a verified reference or a line of code.
    names = {Path(p).stem.lower().lstrip("_"): p for p in sorted(sources)}
    for entry in data["producers"]:
        path, symbol = entry.rsplit(":", 1)
        for part in symbol.split("."):
            names[part.lower().lstrip("_")] = path
    for path in sorted(tests - existing):
        name = (
            Path(path)
            .stem.lower()
            .removeprefix("test_")
            .removesuffix("_test")
            .removesuffix(".test")
            .removesuffix(".spec")
            .lstrip("_")
        )
        if len(name) >= 3 and name in names and name != "init":
            clues[path] = dict(
                file=path, via=names[name], resolution="filename", line=None, depth=None
            )

    counts = Counter()
    cochanges = defaultdict(list)
    for block in log.split(b"\0commit=")[1:]:
        revision, _, raw = block.partition(b"\0")
        files = {os.fsdecode(p) for p in raw.lstrip(b"\n\0").split(b"\0") if p}
        if not files or len(files) > 40:
            continue
        counts.update(files)
        for path in (files & tests) - existing:
            for source in files & sources:
                cochanges[path, source].append(revision.decode("ascii"))
    ranked = []
    for (path, source), commits in cochanges.items():
        if len(commits) < 3:
            continue
        score = len(commits) ** 2 / (counts[path] * counts[source])
        ranked.append((-score, -len(commits), path, source))
    for _, _, path, source in sorted(ranked):
        if path in clues:
            continue
        history = cochanges[path, source]
        clues[path] = dict(
            file=path,
            via=source,
            resolution="co-change",
            line=None,
            depth=None,
            commits=len(history),
            examples=history[:3],
        )
    data["tests"].extend(clues[path] for path in sorted(clues, key=test_support)[:3])
    if len(clues) > 3:
        data["limits"].append(
            "Additional filename and co-change suggestions limited to three"
        )
