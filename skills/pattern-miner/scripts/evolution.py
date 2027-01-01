"""Infer small reviewable transformations from calls, without evaluating source."""

import ast
import json
import re
from collections import Counter, defaultdict
from keyword import iskeyword
from pathlib import Path

from patterns import HISTORY, calls_in_line, candidate, useful
from receivers import keyword_names, receivers

PREFERENCE = "keyword_convention"
HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
NAME = re.compile(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+")


def rule_keyword(name):
    # Unpacked strings may be legal mapping keys but invalid in f(key=value).
    return len(name) < 180 and name.isidentifier() and not iskeyword(name)


def python_calls(tree, path):
    for node, (name, resolved) in receivers(tree, path).items():
        if useful(name) and NAME.fullmatch(name):
            yield (
                name,
                node.lineno,
                node.end_lineno,
                keyword_names(node),
                resolved,
            )


def changed_files(patch, allowed):
    path = None
    ranges = defaultdict(list)
    for line in patch.splitlines():
        if line.startswith("diff --git "):
            path = None
        elif line.startswith("--- a/") and not path:
            path = line[6:].rstrip("\t")
        elif path and (m := HUNK.match(line)) and allowed(path):
            a, b, c, d = m.groups()
            ranges[path].append((int(a), int(b or 1), int(c), int(d or 1)))
    return ranges


def intersects(lo, hi, start, length):
    return (lo <= start + length - 1 and hi >= start) if length else lo <= start < hi


def transformations(before, after, ranges, path):
    old = list(python_calls(ast.parse(before), path))
    new = list(python_calls(ast.parse(after), path))
    for a, b, c, d in ranges:
        left = [v for v in old if intersects(v[1], v[2], a, b)]
        right = [v for v in new if intersects(v[1], v[2], c, d)]
        for name, line, _, keys, bound in left:
            same = [v for v in right if v[0] == name and v[4] == bound]
            if len(same) == 1 and sum(v[0] == name for v in left) == 1:
                added = same[0][3]
                if None not in keys | added and keys < added:
                    for kw in sorted(k for k in added - keys if rule_keyword(k)):
                        yield ("require_keyword", name, kw, bound), line, same[0][1]
            elif (
                len(left) == len(right) == 1
                and name != right[0][0]
                and bound == right[0][4]
            ):
                yield ("replace_call", name, right[0][0], bound), line, right[0][1]


def js_replacements(patch, allowed):
    path = None
    old = new = None
    n = 0
    for line in patch.splitlines():
        if line.startswith("diff --git "):
            path = old = new = None
        elif line.startswith("--- a/") and not path:
            path = line[6:].rstrip("\t")
        elif m := HUNK.match(line):
            a, b, c, d = m.groups()
            old = new = None
            if (
                path
                and not path.endswith(".py")
                and allowed(path)
                and int(b or 1) == int(d or 1) == 1
            ):
                n = int(a)
                new = int(c)
        elif new and line.startswith("-"):
            old = calls_in_line(line[1:])
        elif new and old and line.startswith("+"):
            after = calls_in_line(line[1:])
            if (
                len(after) == len(old) == 1
                and after != old
                and NAME.fullmatch(old[0])
                and NAME.fullmatch(after[0])
            ):
                yield ("replace_call", old[0], after[0], False), path, n, new
            old = new = None


class History:
    def __init__(self):
        self.hits = defaultdict(dict)

    def observe(self, patch, sha, allowed, blobs, stats):
        def add(key, path, a, b):
            self.hits[key].setdefault(
                sha, dict(file=path, line=a, after_line=b, commit=sha)
            )

        for item in js_replacements(patch, allowed):
            add(*item)
        paths = changed_files(patch, lambda p: p.endswith(".py") and allowed(p))
        for i, (path, ranges) in enumerate(paths.items()):
            if i >= 30 or len(ranges) > 150:
                stats["skipped_pairs"] += 1
                continue
            try:
                old, new = blobs(sha, path)
                for key, left, right in transformations(old, new, ranges, path):
                    add(key, path, left, right)
            except (ValueError, SyntaxError, RecursionError):
                stats["skipped_pairs"] += 1

    def candidates(self, minimum, removals):
        result = []
        covered = set()
        for (kind, name, value, bound), commits in sorted(self.hits.items()):
            if len(commits) < minimum:
                continue
            is_kw = kind == "require_keyword"
            key = ("import/" if bound else "") + f"{kind}/{name}/{value}"
            title = (
                f"{name} gained {value} in {len(commits)} fix commits"
                if is_kw
                else f"{name} removed in {len(commits)} fix commits in favor of {value}"
            )
            item = candidate(
                HISTORY,
                key,
                title,
                list(commits.values()),
                hint="Compare the before and after lines. Check the remaining callers for intentional exceptions.",
            )
            item["receiver"] = "import" if bound else "spelling"
            item["rule"] = dict(
                kind=kind,
                call=name,
                **({"keyword": value} if is_kw else {"replacement": value}),
            )
            result.append(item)
            if not is_kw:
                covered.add(name)
        for name, hits in removals.items():
            if name in covered or len(hits) < minimum:
                continue
            item = candidate(
                HISTORY,
                name,
                f"{name} removed in {len(hits)} fix commits",
                hits,
                hint="Inspect the parent lines and replacements. Rule out renames and bulk cleanups.",
            )
            item["removed_call"] = name
            result.append(item)
        return result


class Current:
    def __init__(self):
        self.sites = defaultdict(list)

    def observe(self, path, text):
        if path.endswith(".py"):
            for name, line, _, keys, bound in python_calls(ast.parse(text), path):
                self.sites[name, bound].append((dict(file=path, line=line), keys))
        else:
            for i, line in enumerate(text.splitlines(), 1):
                for name in calls_in_line(line):
                    self.sites[name, False].append((dict(file=path, line=i), None))

    def uncertain(self, name, keyword):
        short = ".".join(name.split(".")[-2:])
        return [
            loc
            for loc, keys in self.sites.get((short, False), ())
            if keys is not None
            and (not keyword or (None not in keys and keyword not in keys))
        ][:100]

    def attach(self, hits, preferences):
        known = set()
        for h in hits:
            rule = h.get("rule", {})
            name = rule.get("call", h.get("removed_call"))
            if not name:
                continue
            keyword = rule.get("keyword")
            bound = h.get("receiver") == "import"
            known.add((name, keyword, bound))
            if bound:
                h["unresolved"] = self.uncertain(name, keyword)
            h["remaining"] = [
                loc
                for loc, keys in self.sites.get((name, bound), ())
                if not keyword
                or (keys is not None and None not in keys and keyword not in keys)
            ]
        if not preferences:
            return
        for (name, bound), sites in self.sites.items():
            eligible = [
                (loc, keys)
                for loc, keys in sites
                if keys is not None and None not in keys
            ]
            if len(eligible) < 4 or len({loc["file"] for loc, _ in eligible}) < 2:
                continue
            counts = Counter(kw for _, keys in eligible for kw in sorted(keys))
            for keyword, n in counts.items():
                if (
                    not rule_keyword(keyword)
                    or n == len(eligible)
                    or n * 4 < 3 * len(eligible)
                    or (name, keyword, bound) in known
                ):
                    continue
                example = [loc for loc, keys in eligible if keyword in keys]
                hit = candidate(
                    PREFERENCE,
                    ("import/" if bound else "") + name + "/" + keyword,
                    f"{n} of {len(eligible)} calls to {name} pass {keyword}",
                    example,
                    hint="Compare the minority sites with the dominant convention before proposing a rule.",
                )
                hit["receiver"] = "import" if bound else "spelling"
                if bound:
                    hit["unresolved"] = self.uncertain(name, keyword)
                hit["rule"] = dict(kind="require_keyword", call=name, keyword=keyword)
                hit["remaining"] = [
                    loc for loc, keys in eligible if keyword not in keys
                ]
                hits.append(hit)


def draft(items, mode, selected):
    usable = [
        c
        for c in items
        if c.get("rule")
        and c.get("decision") != "defer"
        and (not selected or selected == c["id"])
    ]
    if not usable:
        raise ValueError(
            "no matching rule candidate. Inspect --format json and --candidate."
        )
    if mode == "semgrep":
        rules = []
        for c in usable:
            rule = c["rule"]
            name = rule["call"]
            kw = rule.get("keyword")
            languages = sorted(
                {
                    "python"
                    if e["file"].endswith(".py")
                    else "typescript"
                    if Path(e["file"]).suffix in {".ts", ".tsx"}
                    else "javascript"
                    for e in c["evidence"]
                }
            )
            patterns = [{"pattern": name + "(...)"}]
            if kw:
                patterns.append({"pattern-not": name + f"(..., {kw}=$VALUE, ...)"})
                patterns.append({"pattern-not": name + "(..., **$KWARGS, ...)"})
            rules.append(
                dict(
                    id="review-" + c["id"].split("/")[-1],
                    languages=languages,
                    patterns=patterns,
                    severity="WARNING",
                    message=guidance(rule),
                )
            )
            filters = {}
            if c.get("paths"):
                filters["include"] = ["/" + p for p in c["paths"]]
            if c.get("ignore_files"):
                filters["exclude"] = ["/" + p for p in c["ignore_files"]]
            if filters:
                rules[-1]["paths"] = filters
        return json.dumps({"rules": rules}, indent=2)
    destination = "AGENTS.md" if mode == "agents" else "CLAUDE.md"
    lines = [f"## Proposed guidance for {destination}", ""]
    for item in usable:
        lines.append(
            "- "
            + guidance(item["rule"])
            + f" Review exceptions before adoption. (`{item['id']}`)"
        )
        if item.get("paths"):
            lines.append("  Scope · " + ", ".join(item["paths"]))
        if item.get("ignore_files"):
            lines.append("  Exceptions · " + ", ".join(item["ignore_files"]))
    return "\n".join(lines)


def guidance(rule):
    if rule["kind"] == "require_keyword":
        return f"Pass {rule['keyword']} explicitly when calling {rule['call']}."
    return f"Use {rule['replacement']} in place of {rule['call']} for matching callers."
