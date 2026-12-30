"""Optional local inputs and paste-ready review outputs."""

import json
import re


def artifact(path, schema, key):
    data = json.loads(path.read_text(encoding="utf-8"))
    if (
        not isinstance(data, dict)
        or data.get("schema") != schema
        or not isinstance(data.get(key), list)
        or not all(isinstance(x, dict) for x in data[key])
    ):
        raise ValueError(f"expected {schema} with {key}")
    return data


def context(result, patterns, memory):
    paths = set(result["changed"]) | {e["file"] for e in result["impact"]["edges"]}
    if not paths:
        paths.update(h["locator"].rsplit(":", 1)[0] for h in result["leads"])
    linked = {"patterns": [], "decisions": [], "checks": []}
    if patterns:
        for item in artifact(patterns, "pattern-miner/v1", "candidates")["candidates"]:
            hits = [r for r in item.get("remaining", []) if r["file"] in paths]
            if hits:
                linked["patterns"].append(
                    dict(id=item["id"], title=item["title"], remaining=hits)
                )
    if memory:
        source = artifact(memory, "team-memory/v1", "entries")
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
            c for c in source.get("checks", []) if c.get("file") in paths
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
    for r in data["risks"]:
        out.append(
            f"- **Check** `{clean(r['file'])}:{r['line']}`. Verify the mapping has a key for `{', '.join(r['missing'])}`."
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
            f"- Review `{clean(c['id'])}` at `{clean(c['file'])}:{int(c['line'])}` · {clean(c['reason'])}"
        )
    for item in links["patterns"]:
        out.append(
            f"- Pattern · {clean(item['title'])} · "
            + ", ".join(
                f"`{clean(site['file'])}:{int(site['line'])}`"
                for site in item["remaining"][:5]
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
