"""Small, deterministic code-pattern collectors. Retain locations, never line contents."""

import ast
import hashlib
import itertools
import re
import sys
from collections import defaultdict
from pathlib import Path

STATIC = (
    "repeated_call_chain",
    "silent_exception",
    "try_around_call",
    "duplicate_block",
    "missing_test_for_path",
    "naming_drift",
    "import_clique",
)
OPTIONAL = ("forgotten_branch", "module_dependency")
HISTORY = "fix_commit_pattern"
IGNORE = {"console.log", "console.error", "str.format"}
CALL = re.compile(r"\b([A-Za-z_$][\w$]*(?:\.[A-Za-z_$][\w$]*){1,6})\s*\(")
IMPORT = re.compile(r"""(?:\bfrom\s+|\brequire\(\s*|\bimport\s*)['"]([^'"]+)['"]""")
LITERAL = re.compile(r"""'(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*"|`(?:\\.|[^`\\])*`""")
IDENT = re.compile(r"\b[A-Za-z_]\w*?(_id|_name|_count|_at|_by|_url|_ref|_key|_uuid)\b")


def calls_in_line(line):
    masked = LITERAL.sub("''", line).split("//", 1)[0].split("#", 1)[0]
    return [name for name in CALL.findall(masked) if useful(name)]


def useful(name):
    return (
        "." in name
        and name not in IGNORE
        and not name.startswith(("logging.", "logger.", "console."))
    )


def dotted(node):
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        return ".".join([node.id, *reversed(parts)])
    return ""


def candidate(miner, key, title, evidence, *, hint, count=None):
    identifier = hashlib.sha256(f"{miner}\0{key}".encode()).hexdigest()[:16]
    total = len(evidence) if count is None else count
    files = len({e["file"] for e in evidence})
    fixes = len({e["commit"] for e in evidence if e.get("commit")})
    # Rank by frequency, breadth and recurrence. This is not a probability.
    score = min(total, 20) + 2 * min(files, 10) + 5 * min(fixes, 10)
    return {
        "id": f"{miner}/{identifier}",
        "miner": miner,
        "title": title,
        "occurrences": total,
        "files": files,
        "fix_commits": fixes,
        "score": score,
        "evidence": evidence[:30],
        "omitted_evidence": max(0, len(evidence) - 30),
        "review": hint,
    }


def protected(node, parents):
    while node in parents:
        parent = parents[node]
        if isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            break
        if isinstance(parent, ast.Try) and parent.handlers and node in parent.body:
            return True
        node = parent
    return False


def is_empty(handler):
    return all(
        isinstance(n, ast.Pass)
        or (
            isinstance(n, ast.Expr)
            and isinstance(n.value, ast.Constant)
            and n.value.value is Ellipsis
        )
        for n in handler.body
    )


class Patterns:
    def __init__(self, enabled, rules):
        self.enabled = enabled
        self.rules = rules
        self.calls = defaultdict(list)
        self.silent = []
        self.blocks = defaultdict(list)
        self.names = defaultdict(lambda: defaultdict(list))
        self.imports = defaultdict(list)
        self.layers = defaultdict(list)
        self.branches = defaultdict(list)
        self.gaps = []
        self.limits = set()

    def observe(self, rel, text, tests):
        def at(line, **info):
            return {"file": rel, "line": line, **info}

        path = Path(rel)
        lines = text.splitlines()
        imports = {}
        if (
            "missing_test_for_path" in self.enabled
            and path.stem != "__init__"
            and path.stem not in tests
        ):
            self.gaps.append({"file": rel})
        if path.suffix == ".py":
            tree = ast.parse(text)
            parents = {
                child: n for n in ast.walk(tree) for child in ast.iter_child_nodes(n)
            }
            for n in ast.walk(tree):
                if isinstance(n, ast.Call):
                    name = dotted(n.func)
                    if useful(name):
                        self.calls[name].append(
                            at(n.lineno, guarded=protected(n, parents))
                        )
                elif isinstance(n, ast.ExceptHandler) and is_empty(n):
                    self.silent.append(at(n.lineno))
                elif isinstance(n, ast.Import):
                    for alias in n.names:
                        imports[alias.name.split(".")[0]] = n.lineno
                elif isinstance(n, ast.ImportFrom) and n.module:
                    imports[n.module.split(".")[0]] = n.lineno
                elif isinstance(n, ast.If) and "forgotten_branch" in self.enabled:
                    key = ast.dump(n.test)
                    names = {
                        dotted(c.func)
                        for s in n.body
                        for c in ast.walk(s)
                        if isinstance(c, ast.Call)
                    }
                    self.branches[key].append((at(n.lineno), names))
        else:
            for num, line in enumerate(lines, 1):
                for name in calls_in_line(line):
                    self.calls[name].append(at(num))
                for module in IMPORT.findall(line):
                    imports[module.removeprefix("./").split("/")[0]] = num
        if "module_dependency" in self.enabled:
            for src, dst in self.rules:
                if rel.startswith(src + "/") and dst in imports:
                    self.layers[(src, dst)].append(at(imports[dst]))
        if "import_clique" in self.enabled:
            roots = sorted(
                x
                for x in imports
                if x.isidentifier() and x not in sys.stdlib_module_names
            )
            if len(roots) > 20:
                self.limits.add("co-imports limited to 20 modules per file")
            for group in itertools.combinations(roots[:20], 3):
                self.imports[group].append(at(min(imports[x] for x in group)))
        if "naming_drift" in self.enabled:
            for num, line in enumerate(lines, 1):
                for match in IDENT.finditer(LITERAL.sub("", line)):
                    self.names[match[1]][match[0]].append(at(num))
        if "duplicate_block" in self.enabled:
            if len(lines) > 3004:
                self.limits.add("duplicate windows limited to 3000 per file")
            normalized = []
            for line in lines[:3004]:
                code = LITERAL.sub("''", line).split("#", 1)[0].split("//", 1)[0]
                normalized.append(" ".join(re.sub(r"\b\d+\b", "0", code).split()))
            for i in range(len(normalized) - 4):
                block = normalized[i : i + 5]
                if sum(bool(s) for s in block) >= 4 and sum(map(len, block)) >= 35:
                    key = hashlib.sha256("\n".join(block).encode()).hexdigest()
                    self.blocks[key].append(at(i + 1))

    def collect(self):
        if "silent_exception" in self.enabled and len(self.silent) >= 3:
            yield candidate(
                "silent_exception",
                "empty",
                "Empty Python exception handlers",
                self.silent,
                hint="Inspect expected exceptions and decide which failures need a signal.",
            )
        for name, hits in self.calls.items():
            if (
                "repeated_call_chain" in self.enabled
                and len(hits) >= 4
                and len({h["file"] for h in hits}) >= 3
            ):
                yield candidate(
                    "repeated_call_chain",
                    name,
                    f"Repeated call to {name}",
                    hits,
                    hint="Compare argument defaults and retry behavior before sharing a helper.",
                )
            inside = [h for h in hits if h.get("guarded")]
            outside = [h for h in hits if h.get("guarded") is False]
            if (
                "try_around_call" in self.enabled
                and len(inside) >= 3
                and len(outside) >= 2
            ):
                yield candidate(
                    "try_around_call",
                    name,
                    f"Inconsistent exception handling around {name}",
                    [inside[0], *outside, *inside[1:]],
                    hint="Check whether unguarded callers handle errors further up the stack.",
                )
        if self.gaps:
            yield candidate(
                "missing_test_for_path",
                "stem",
                "Source files without a matching test filename",
                self.gaps,
                hint="Search integration tests and indirect coverage before adding tests.",
            )
        for key, hits in self.blocks.items():
            if len(hits) >= 3 and len({h["file"] for h in hits}) >= 2:
                yield candidate(
                    "duplicate_block",
                    key,
                    f"Repeated five-line block {key[:8]}",
                    hits,
                    hint="Compare actual literals and check whether these paths should diverge.",
                )
        for suffix, bucket in self.names.items():
            names = sorted(key for key in bucket if len(bucket[key]) >= 3)
            if len(names) >= 3:
                yield candidate(
                    "naming_drift",
                    suffix,
                    "Possible naming drift: " + ", ".join(names[:5]),
                    [h for key in names for h in bucket[key]],
                    hint="Check whether these identifiers actually refer to the same concept.",
                )
        for group, hits in self.imports.items():
            if len(hits) >= 5:
                yield candidate(
                    "import_clique",
                    ",".join(group),
                    "Frequently imported together: " + ", ".join(group),
                    hits,
                    hint="Check for shared initialization before introducing a module.",
                )
        for (src, dst), hits in self.layers.items():
            yield candidate(
                "module_dependency",
                f"{src}:{dst}",
                f"{src} imports {dst}",
                hits,
                hint="Verify import resolution and the declared dependency boundary.",
            )
        for condition, branches in self.branches.items():
            for call in sorted(set.union(*(names for _, names in branches))):
                present = [loc for loc, names in branches if call in names]
                absent = [loc for loc, names in branches if call not in names]
                if call and len(present) >= 4 and 0 < len(absent) < len(present):
                    yield candidate(
                        "forgotten_branch",
                        condition + ":" + call,
                        f"Similar branch omits {call}",
                        [dict(loc, missing=True) for loc in absent]
                        + [dict(loc, missing=False) for loc in present],
                        hint="Check whether the omitted action is intentional for this condition.",
                    )
