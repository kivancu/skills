"""Portable decision records. JSON metadata is valid YAML front matter."""

import hashlib
import json
import re
from datetime import date
from pathlib import Path

STORE = Path("docs/memory")
ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
SECRET = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----|\b(?:gh[pousr]_|github_pat_|sk-(?:live-|proj-)?)[\w-]{16,}"
    r"|\bAKIA[A-Z0-9]{16}\b|://[^/\s:]+:[^/@\s]+@|(?i:\bbearer\s+[a-z0-9._~-]{12,})"
    r"""|(?i:\b(?:password|passwd|api[_-]?key|access[_-]?token|secret|client[_-]?secret)["']?\s*[:=]\s*["']?[^\s"',}]{4,})"""
)
FIELDS = {
    "exclude_paths",
    "pattern_id",
    "rule",
    "id",
    "kind",
    "summary",
    "body",
    "source",
    "topics",
    "paths",
    "teams",
    "ratified_by",
    "priority",
    "decided_on",
    "review_by",
    "tier",
    "supersedes",
    "conflicts_with",
    "depends_on",
    "risk",
    "status",
}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def unique(pairs):
    obj = {}
    for k, v in pairs:
        check(k not in obj, "duplicate field")
        obj[k] = v
    return obj


def text_ok(value):
    return (
        isinstance(value, str)
        and value.strip()
        and "\n" not in value
        and "\r" not in value
    )


def normalize(raw):
    check(
        isinstance(raw, dict) and not set(raw) - FIELDS,
        "expected a decision object with known fields",
    )
    data = {
        "kind": "decision",
        "tier": 1,
        "priority": "normal",
        "teams": [],
        "paths": [],
        "status": "active",
        "decided_on": date.today().isoformat(),
        **raw,
    }
    check(
        not SECRET.search(json.dumps(data, ensure_ascii=False)),
        "possible credential in entry, omit it",
    )
    for k in ("id", "summary", "source", "decided_on"):
        check(text_ok(data.get(k)), f"missing or multiline {k}")
    check(isinstance(data.get("body"), str) and data["body"].strip(), "missing body")
    data["body"] = data["body"].strip()
    check(
        len(data["summary"]) <= 200,
        "summary must fit on one line of at most 200 characters",
    )
    check(
        data["kind"] in ("decision", "note", "guideline", "spike", "thread"),
        "unknown kind",
    )
    check(data["status"] in ("active", "archived"), "unknown status")
    check(data["priority"] in ("normal", "high"), "invalid priority")
    check(type(data["tier"]) is int and data["tier"] in (0, 1, 2), "invalid tier")
    for k in ("decided_on", "review_by"):
        if k in data:
            check(
                text_ok(data[k]) and re.fullmatch(r"\d{4}-\d\d-\d\d", data[k]),
                f"invalid {k}",
            )
            date.fromisoformat(data[k])
    if "risk" in data:
        check(text_ok(data["risk"]), "risk needs a short description")
    for k in (
        "topics",
        "teams",
        "ratified_by",
        "exclude_paths",
        "paths",
        "conflicts_with",
        "depends_on",
    ):
        values = data.get(k, [])
        check(
            isinstance(values, list) and all(text_ok(v) for v in values), f"invalid {k}"
        )
        check(len(values) == len(set(values)), f"duplicate {k} item")
        if k not in {"paths", "exclude_paths"}:
            check(all(ID.fullmatch(v) for v in values), f"invalid {k} slug")
    check(data.get("topics"), "specify at least one topic")
    for p in data.get("exclude_paths", []):
        check(
            Path(p).as_posix() == p and p != "." and not re.search(r"[*?\[\]]", p),
            "exclude_paths must name exact files",
        )
    for p in data["paths"] + data.get("exclude_paths", []):
        check(
            not p.startswith("/") and "\\" not in p and ".." not in p.split("/"),
            "use repo-relative paths",
        )
    check(set(data.get("ratified_by", [])) <= set(data["teams"]), "unknown ratifier")
    for k in ("id", "supersedes"):
        if k in data:
            check(
                text_ok(data[k]) and ID.fullmatch(data[k]) and len(data[k]) <= 100,
                f"invalid {k}",
            )
    check(data["tier"] != 0 or data["teams"], "core decisions require named teams")
    if "pattern_id" in data:
        check(
            isinstance(data["pattern_id"], str)
            and re.fullmatch(r"[a-z_]+/[a-f0-9]{16}", data["pattern_id"]),
            "invalid pattern id",
        )
    if "rule" in data:
        rule = data["rule"]
        check(data["paths"], "rules require a path scope")
        check(
            isinstance(rule, dict)
            and rule.get("kind") in ("require_keyword", "replace_call"),
            "unknown rule kind",
        )
        field = "keyword" if rule["kind"] == "require_keyword" else "replacement"
        check(set(rule) - {"binding"} == {"kind", "call", field}, "invalid rule fields")
        check(rule.get("binding", "import") == "import", "unknown binding")
        for k in ("call", field):
            name = rule[k]
            check(
                isinstance(name, str)
                and len(name) < 180
                and (
                    name.isidentifier()
                    if k == "keyword"
                    else re.fullmatch(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+", name)
                ),
                "invalid rule identifier",
            )
    return data


def pending(entry):
    return (
        sorted(set(entry["teams"]) - set(entry.get("ratified_by", [])))
        if (len(entry["teams"]) > 1 or entry["tier"] == 0)
        else []
    )


def location(data):
    teams = data["teams"]
    shard = teams[0] if len(teams) == 1 and data["tier"] != 0 else "shared"
    return Path("entries") / shard / f"{data['decided_on'][:7]}-{data['id']}.md"


def serialize(data):
    meta = {k: v for k, v in data.items() if k != "body"}
    return (
        "---\n"
        + json.dumps(meta, ensure_ascii=False, sort_keys=True, indent=2)
        + "\n---\n\n"
        + data["body"]
        + "\n"
    )


def read_entries(store):
    items = {}
    files = store / "entries"
    check(not files.is_symlink(), "refusing linked entries")
    if not files.exists():
        return items
    check(files.is_dir(), "entries must be a directory")
    for shard in sorted(files.iterdir()):
        check(not shard.is_symlink(), "refusing linked shard")
        if shard.is_file() and shard.suffix != ".md":
            continue
        check(shard.is_dir(), "unexpected entry layout")
        for path in sorted(shard.glob("*.md")):
            check(
                not path.is_symlink() and path.is_file(), "expected regular entry file"
            )
            raw = path.read_text(encoding="utf-8")
            front, sep, body = raw[4:].partition("\n---\n")
            check(raw.startswith("---\n") and sep, "expected JSON front matter")
            meta = json.loads(front, object_pairs_hook=unique)
            check(
                isinstance(meta, dict) and "body" not in meta and "decided_on" in meta,
                "invalid front matter",
            )
            data = normalize({**meta, "body": body})
            check(
                store / location(data) == path, "entry path disagrees with its metadata"
            )
            check(data["id"] not in items, "duplicate entry id")
            items[data["id"]] = data
    return items


def graph(items):
    replaced = {}
    conflicts = {i: set() for i in items}
    for key, entry in items.items():
        for other in [*entry.get("conflicts_with", []), *entry.get("depends_on", [])]:
            check(
                other != key and other in items,
                f"unresolved or self reference in {key}",
            )
        if "supersedes" in entry:
            old = entry["supersedes"]
            check(
                old in items and old not in replaced,
                f"missing or ambiguous predecessor for {key}",
            )
            check(
                not pending(entry),
                "ratify a replacement before retiring an earlier decision",
            )
            prior = items[old]
            if prior["tier"] == 0 or len(prior["teams"]) > 1:
                check(
                    set(prior["teams"]) <= set(entry.get("ratified_by", [])),
                    "the previous decision's teams must ratify its replacement",
                )
            replaced[old] = key
        for other in entry.get("conflicts_with", []):
            conflicts[key].add(other)
            conflicts[other].add(key)
    for start in replaced:
        seen = set()
        while start in replaced:
            check(start not in seen, "cycle in supersedes")
            seen.add(start)
            start = replaced[start]
    active = {
        key
        for key, e in items.items()
        if key not in replaced and e["status"] == "active"
    }
    return replaced, {k: conflicts[k] & active for k in active}


def flags(entry, conflicts, *, live=True):
    tags = []
    if entry.get("risk"):
        tags.append("risk")
    if pending(entry):
        tags.append("pending " + ", ".join(pending(entry)))
    if conflicts:
        tags.append("conflict " + ", ".join(sorted(conflicts)))
    if live and entry.get("review_by", "9999-12-31") <= date.today().isoformat():
        tags.append("review due")
    return tags


def views(items):
    _, active = graph(items)
    sheets = {"INDEX": [], "CORE": [], "RISKS": []}
    for key, e in sorted(items.items()):
        if key not in active:
            continue
        badges = flags(e, active[key], live=False)
        if e.get("review_by"):
            badges.append("review by " + e["review_by"])
        line = f"- [{key}]({location(e).as_posix()}) · {e['summary']}"
        if badges:
            line += " " + " ".join(f"[{tag}]" for tag in badges)
        sheets["INDEX"].append(line + " · " + ", ".join(e["topics"] + e["paths"]))
        if e["tier"] == 0 and not pending(e) and not active[key]:
            sheets["CORE"].append(line)
        if e.get("risk"):
            sheets["RISKS"].append(line + " — " + e["risk"])
    check(
        len(sheets["CORE"]) <= 36,
        "CORE would exceed 40 lines. Narrow a decision's scope.",
    )
    return {
        name + ".md": generated(f"# Team memory · {name}\n\n" + "\n".join(lines) + "\n")
        for name, lines in sheets.items()
    }


def generated(body):
    digest = hashlib.sha256(body.encode()).hexdigest()
    return f"<!-- team-memory generated {digest} -->\n" + body


def owned(path):
    if path.is_symlink() or not path.is_file():
        return False
    raw = path.read_text(encoding="utf-8")
    return generated(raw.partition("\n")[2]) == raw
