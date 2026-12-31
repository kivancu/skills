"""Optional local inputs and paste-ready review outputs."""

import ast
from collections import defaultdict
import json
import re

from provenance import verify
from receivers import receivers


def artifact(root, path, schema, key, warnings):
    data = json.loads(path.read_text(encoding="utf-8"))
    if (
        not isinstance(data, dict)
        or data.get("schema") != schema
        or not isinstance(data.get(key), list)
        or not all(isinstance(x, dict) for x in data[key])
    ):
        raise ValueError(f"expected {schema} with {key}")
    try:
        return verify(root, data, schema)
    except ValueError as exc:
        warnings.append(str(exc))
        return {key: []}


def violations(text, path):
    """Index calls by enclosing function to compare the same rule on both sides."""
    tree = ast.parse(text)
    names = receivers(tree, path)
    calls = defaultdict(list)

    def visit(node, scope):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            scope = (*scope, node.name)
        if isinstance(node, ast.Call):
            name, _ = names[node]
            if name:
                calls[name, scope].append(
                    (node.lineno, {kw.arg for kw in node.keywords})
                )
        for child in ast.iter_child_nodes(node):
            visit(child, scope)

    visit(tree, ())
    return calls


def origin(site, rule, changed, base, versions):
    """Only label an introduction when the old and current sites can be compared."""
    if not base:
        return "unknown"
    path = site["file"]
    if path in versions and versions[path] is None:
        return "unknown"
    if path not in changed:
        return "existing"
    if path not in versions or not rule or not path.endswith(".py"):
        return "unknown"
    before, after = versions[path]
    for identity, sites in after.items():
        if (
            identity[0] != rule["call"]
            or len(sites) != 1
            or sites[0][0] != site["line"]
        ):
            continue
        previous = before.get(identity, [])
        if not previous:
            return (
                "introduced"
                if not any(k[0] == identity[0] for k in before)
                else "unknown"
            )
        if len(previous) > 1:
            return "unknown"
        if rule["kind"] == "require_keyword":
            keys = previous[0][1]
            if None in keys:
                return "unknown"
            if rule["keyword"] in keys:
                return "introduced"
        return "existing"
    return "unknown"


def context(result, patterns, memory, root, versions):
    paths = set(result["changed"]) | {e["file"] for e in result["impact"]["edges"]}
    if not paths:
        paths.update(h["locator"].rsplit(":", 1)[0] for h in result["leads"])
    linked = {"patterns": [], "decisions": [], "checks": [], "warnings": []}

    def classify(row, rule):
        meta = result["provenance"]
        if meta["scope"]["mode"] != "diff":
            return "unknown"
        return origin(row, rule, result["changed"], meta["base"], versions)

    if patterns:
        for item in artifact(
            root, patterns, "pattern-miner/v1", "candidates", linked["warnings"]
        )["candidates"]:
            hits = [r for r in item.get("remaining", []) if r["file"] in paths]
            if item.get("decision") in {"defer", "reject"}:
                continue
            if hits:
                linked["patterns"].append(
                    dict(
                        id=item["id"],
                        title=item["title"],
                        remaining=hits,
                        origins=[classify(h, item.get("rule")) for h in hits],
                    )
                )
    if memory:
        source = artifact(root, memory, "team-memory/v1", "entries", linked["warnings"])
        if source.get("check_status") in {"historical-only", "partial"}:
            linked["warnings"].append(
                "team-memory code checks: "
                + source["check_status"]
                + ". Verify the affected files locally."
            )
        for item in source["entries"]:
            if (
                set(item.get("matched_paths", [])) & paths
                or item.get("tier") == 0
                or "conflict" in item.get("matched", [])
            ):
                linked["decisions"].append(
                    {k: item[k] for k in ("id", "summary", "flags", "file")}
                )
        linked["checks"] = [
            dict(
                {k: c[k] for k in ("id", "file", "line", "reason")},
                origin=classify(c, c.get("rule")),
            )
            for c in source.get("checks", [])
            if c.get("file") in paths
        ]
    return linked


def clean(value):
    return re.sub(r"[^\w ./():,=+!?'-]", "_", str(value))[:200]


def diagram(report):
    edges = report["impact"]["edges"]
    names = dict.fromkeys(report["impact"]["producers"])
    for edge in edges:
        names[edge["producer"]] = names[edge["consumer"]] = None
    ids = {name: f"n{i}" for i, name in enumerate(names)}
    lines = ["flowchart LR"]
    for name, key in ids.items():
        lines.append(f'  {key}["{clean(name)}"]')
    if not ids:
        lines.append('  empty["No producers resolved"]')
    seen = set()
    for e in edges:
        pair = e["producer"], e["consumer"]
        if pair in seen:
            continue
        seen.add(pair)
        arrow = "-.->" if e["resolution"] in ("text", "unique name") else "-->"
        lines.append(f"  {ids[pair[0]]} {arrow} {ids[pair[1]]}")
    return "\n".join(lines)


def review(report):
    data = report["impact"]
    links = report["context"]
    out = [
        "## Change impact",
        "",
        f"**Producers** {len(data['producers'])} · **Caller locations** {len(data['edges'])} · **Test files to review** {len(data['tests'])}",
        "",
    ]
    for warning in links["warnings"]:
        out.append("- **Evidence warning** " + clean(warning))
    for chain in data["risk_paths"][:5]:
        keys = ", ".join(chain["missing"])
        steps = " → ".join(f"`{clean(step)}`" for step in chain["consumers"])
        out.append(
            f"- **Introduced risk** · `{clean(chain['producer'])}` (line {chain['producer_line']}) → `{clean(chain['file'])}:{chain['line']}` may raise `KeyError` on `{keys}`. Follow {steps}."
        )
        if chain["first_test"]:
            out.append(f"  Test first · `{clean(chain['first_test'])}`")
    for site in data["fallbacks"][:5]:
        out.append(
            f"- **Fallback** · `{clean(site['file'])}:{site['line']}` uses `.get` for `{', '.join(site['missing'])}`. Check the default and downstream behavior."
        )
    for c in data["contracts"][:20]:
        out.append(
            f"- {c['kind']} · `{clean(c['file'])}:{c['line']}` ({c['side']}) · removed {', '.join(c['removed']) or '—'} · added {', '.join(c['added']) or '—'}"
        )
    for item in links["decisions"]:
        flags = " · " + clean(", ".join(item["flags"])) if item["flags"] else ""
        out.append(
            f"- Decision `{clean(item['id'])}` · {clean(item['summary'])}{flags}"
        )
    for c in links["checks"]:
        out.append(
            f"- {c['origin'].capitalize()} · Review `{clean(c['id'])}` at `{clean(c['file'])}:{int(c['line'])}` · {clean(c['reason'])}"
        )
    for item in links["patterns"]:
        out.append(
            f"- Pattern · {clean(item['title'])} · "
            + ", ".join(
                f"`{clean(site['file'])}:{int(site['line'])}` ({status})"
                for site, status in zip(item["remaining"][:5], item["origins"])
            )
        )
    if data["edges"]:
        out.extend(["", "### Callers", ""])
        for e in data["edges"][:8]:
            out.append(
                f"- `{clean(e['file'])}:{e['line']}` → `{clean(e['producer'])}` · {e['resolution']}"
            )
        if len(data["edges"]) > 8:
            out.append(f"- {len(data['edges']) - 8} additional locations in JSON.")
    if len(data["edges"]) <= 35 and len(data["producers"]) <= 20:
        out.extend(["", "```mermaid", diagram(report), "```", ""])
    else:
        out.append("Large graph omitted. Inspect the Mermaid or JSON output.")
    out.extend(["### Verification", ""])
    for t in data["tests"][:12]:
        line = f":{t['line']}" if t["line"] else ""
        why = (
            f"changed together in {t['commits']} earlier commits"
            if t["resolution"] == "co-change"
            else t["resolution"]
        )
        out.append(f"- [ ] `{clean(t['file'])}{line}` via `{clean(t['via'])}` ({why})")
    if len(data["tests"]) > 12:
        out.append(f"- {len(data['tests']) - 12} more candidate files in JSON.")
    if not data["tests"]:
        out.append(
            "- [ ] No tests resolved. Check indirect coverage and add a regression case."
        )
    if data["contracts"]:
        out.append(
            "- [ ] Exercise old and new consumers before switching the writer. Verify rollback with new data."
        )
    out.extend(
        [
            "",
            "Candidates only. Dashed links use name or text matches. No tests were run.",
        ]
    )
    for note in [report["hint"], *data["limits"]]:
        if note:
            out.append("- " + note)
    if report["truncated"] or report["omitted_symbols"] or report["skipped_files"]:
        out.append(
            "- Some search results or files were omitted. Check the JSON coverage."
        )
    return "\n".join(out)
