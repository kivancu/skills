"""Read-only Python call graph and conservative contract clues for changed lines."""

import ast
import re
from collections import defaultdict, deque
from pathlib import Path

from consumers import accesses, risk_paths
from receivers import receivers

JS = {".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx"}
SOURCE = JS | {".py", ".sql", ".proto", ".graphql"}
JS_NAME = re.compile(
    r"^\s*(?:(?:export|async|default|const|let|var)\s+)*(?:function\s+)?(?:[\w$]+\.)*([\w$]+)\s*(?:=\s*(?:async\s*)?(?:function\b|[^=]*=>)|\([^)]*\)\s*\{)"
)
HUNK = re.compile(rb"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", re.M)
SAFE = re.compile(r"[A-Za-z_][\w.-]{0,39}")


def test_path(path):
    p = Path(path)
    return (
        bool(set(p.parts) & {"tests", "test", "__tests__", "spec"})
        or p.stem.startswith("test_")
        or p.stem.endswith(("_test", ".test", ".spec"))
    )


def test_support(path):
    """Python files like conftest.py can be evidence without being runnable tests."""
    file = Path(path)
    return (
        file.suffix == ".py"
        and test_path(path)
        and not file.stem.startswith("test_")
        and not file.stem.endswith("_test")
    )


def ranked_callers(source, hits):
    """Give each test file a turn before repeats consume the edge limit."""
    symbol = source[1].split(".")[-1].lstrip("_")

    def rank(hit):
        path = hit[0][0]
        stem = (
            Path(path)
            .stem.removesuffix(".spec")
            .removesuffix(".test")
            .removeprefix("test_")
        )
        match = test_path(path) and stem.split(".")[-1].lstrip("_") == symbol
        return (test_support(path), not match, hit)

    seen_tests = set()
    repeats = []
    for hit in sorted(hits, key=rank):
        path = hit[0][0]
        if test_path(path):
            if path in seen_tests:
                repeats.append(hit)
                continue
            seen_tests.add(path)
        yield hit
    yield from repeats


def module(path):
    return (
        ".".join(Path(path).with_suffix("").parts)
        .removeprefix("src.")
        .removesuffix(".__init__")
    )


def dotted(node):
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    return ".".join([node.id, *reversed(parts)]) if isinstance(node, ast.Name) else ""


class Index(ast.NodeVisitor):
    def __init__(self, path, text):
        self.path = path
        self.mod = module(path)
        self.definitions = {}
        self.calls = []
        self.aliases = {}
        self.stack = []
        self.return_fields = defaultdict(set)
        self.unresolved_returns = set()
        self.return_labels = {}
        self.outputs = defaultdict(set)
        self.maps = {}
        self.enums = []
        tree = ast.parse(text)
        self.visit(tree)
        self.reads = accesses(tree)
        self.bindings = {
            (n.lineno, n.col_offset): name if bound else None
            for n, (name, bound) in receivers(tree, path).items()
        }

    def visit_FunctionDef(self, node):
        self.stack.append(node.name)
        self.definitions[".".join(self.stack)] = (
            min([node.lineno] + [d.lineno for d in node.decorator_list]),
            node.end_lineno,
        )
        self.generic_visit(node)
        self.stack.pop()

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node):
        if any(
            dotted(b).split(".")[-1] in {"Enum", "IntEnum", "StrEnum", "Flag"}
            for b in node.bases
        ):
            self.enums.append((node.lineno, node.end_lineno))
        self.visit_FunctionDef(node)

    def visit_Import(self, node):
        for a in node.names:
            first = a.name.split(".")[0]
            self.aliases[a.asname or first] = a.name if a.asname else first

    def visit_ImportFrom(self, node):
        base = node.module or ""
        if node.level:
            pkg = self.mod.split(".")
            drop = node.level - int(self.path.endswith("/__init__.py"))
            base = ".".join(filter(None, [*pkg[: len(pkg) - drop], base]))
        for a in node.names:
            self.aliases[a.asname or a.name] = (base + "." + a.name).lstrip(".")

    def visit_Call(self, node):
        name = dotted(node.func)
        if name:
            self.calls.append(
                (".".join(self.stack) or "<module>", name, node.lineno, node.col_offset)
            )
        self.generic_visit(node)

    def visit_Attribute(self, node):
        if node.attr.isupper() and isinstance(node.value, (ast.Name, ast.Attribute)):
            name = dotted(node.value)
            if name:
                self.calls.append(
                    (
                        ".".join(self.stack) or "<module>",
                        name,
                        node.lineno,
                        node.col_offset,
                    )
                )
        self.generic_visit(node)

    def visit_Return(self, node):
        # Predicates select a branch. Their string literals aren't returned values.
        def possible(expr):
            if isinstance(expr, ast.IfExp):
                return possible(expr.body) | possible(expr.orelse)
            if isinstance(expr, ast.Constant) and isinstance(expr.value, str):
                return {expr.value}
            if isinstance(expr, ast.Dict):
                return {
                    k.value
                    for k in expr.keys
                    if isinstance(k, ast.Constant) and isinstance(k.value, str)
                }
            return set()

        owner = ".".join(self.stack)
        self.outputs[owner].update(possible(node.value))
        if isinstance(node.value, ast.Dict) and all(
            isinstance(k, ast.Constant) for k in node.value.keys
        ):
            self.return_fields[owner].update(possible(node.value))
        else:
            self.unresolved_returns.add(owner)
        if isinstance(node.value, (ast.IfExp, ast.Dict, ast.Constant)):
            for no in range(node.lineno, node.end_lineno + 1):
                self.return_labels[no] = possible(node.value)
        self.generic_visit(node)

    def visit_Assign(self, node):
        if isinstance(node.value, ast.Dict) and all(
            isinstance(k, ast.Constant) and isinstance(k.value, str)
            for k in node.value.keys
        ):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    self.maps[(".".join(self.stack), target.id)] = {
                        k.value for k in node.value.keys
                    }
        self.generic_visit(node)

    def enclosing(self, line):
        names = [
            n for n, (start, end) in self.definitions.items() if start <= line <= end
        ]
        return max(names, key=len, default="")


def line_changes(patch):
    for match in HUNK.finditer(patch):
        left, old, right, new = match.groups()
        yield (
            range(int(left), int(left) + int(old or 1)),
            range(int(right), int(right) + int(new or 1)),
        )


def js_owner(lines, pos):
    for line in reversed(lines[max(0, pos - 300) : pos]):
        match = JS_NAME.match(line)
        if match and match[1] not in {
            "if",
            "for",
            "while",
            "switch",
            "catch",
            "function",
        }:
            return match[1]
    return ""


def contracts(line, enum=False):
    """Allow only identifier-like contract hints. Never copy arbitrary literal values."""
    types = set()
    if re.search(
        r"\b(?:return|jsonify|response|res\.(?:json|send|status)|Response)\b", line
    ):
        types.add("response")
    if enum or re.search(r"\benum\s+\w+", line):
        types.add("enum")
    if re.search(
        r"\b(?:ALTER\s+TABLE|CREATE\s+TABLE|DROP\s+(?:TABLE|COLUMN)|ADD\s+COLUMN|Column|mapped_column|ForeignKey|(?:Add|Remove|Alter)Field|add_column|drop_column|alter_column|\w+Field)\b",
        line,
        re.I,
    ):
        types.add("database")
    if re.search(
        r"\b(?:emit|send_event|publish|dispatch|enqueue|produce|send_task)\s*\(", line
    ):
        types.add("event")
    return types


def label_values(line):
    # Keep short schema keys, event names and status values. Omit free text.
    if re.search(
        r"password|secret|token|api.?key|auth|://|bearer|sk-|gh[pous]_", line, re.I
    ):
        return set()
    return {
        x
        for x in re.findall(r"""['"]([^'"]+)['"]""", line)
        if SAFE.fullmatch(x) and len(x) <= 32 and not re.search(r"\d{6}", x)
    }


def delta(path, before, after, patch, old, new):
    """Recover the enclosing producer on both sides, even for a body-only edit."""
    names = set()
    facts = defaultdict(lambda: [set(), set(), set()])
    js = Path(path).suffix in JS
    versions = [(before.splitlines(), old), (after.splitlines(), new)]
    for ranges in line_changes(patch):
        for side, (lines, info) in enumerate(versions):
            for n in ranges[side]:
                if not 0 < n <= len(lines):
                    continue
                line = lines[n - 1].strip()
                if not line or line.startswith(("#", "//", "/*", "*", "--")):
                    continue
                owner = info.enclosing(n) if info else js_owner(lines, n) if js else ""
                if owner:
                    names.add(owner)
                enum = info and any(a <= n <= b for a, b in info.enums)
                kinds = contracts(line, enum)
                if info and n in info.return_labels:
                    kinds.add("response")
                if info and not kinds and (":" in line or line.startswith(("'", '"'))):
                    for prev in reversed(lines[max(0, n - 12) : n - 1]):
                        if not prev.strip():
                            break
                        kinds = contracts(prev)
                        if kinds or prev.strip().endswith(("}", ")")):
                            break
                for kind in kinds:
                    values = facts[(owner, kind)]
                    labels = label_values(line)
                    if info and kind == "response" and n in info.return_labels:
                        labels = labels & info.return_labels[n]
                    values[side].update(labels)
                    values[2].add((side, n))
    result = []
    for (owner, kind), (removed, added, locations) in sorted(facts.items()):
        side, line = min(locations, key=lambda p: (-p[0], p[1]))
        result.append(
            dict(
                file=path,
                line=line,
                side="current" if side else "base",
                symbol=owner,
                kind=kind,
                added=sorted(
                    added
                    - removed
                    - (old.outputs[owner] if old and kind == "response" else set())
                ),
                removed=sorted(removed - added),
            )
        )
        if (
            old
            and new
            and kind == "response"
            and owner in new.return_fields
            and owner not in new.unresolved_returns
        ):
            dropped = (
                removed & old.return_fields.get(owner, set())
            ) - new.return_fields[owner]
            if dropped:
                result[-1]["removed_fields"] = sorted(dropped)
    return names, result


class Graph:
    def __init__(self, explicit, depth, limit):
        self.depth = depth
        self.limit = limit
        self.index = {}
        self.seeds = set()
        self.facts = []
        self.explicit = set(explicit)
        self.notices = set()
        self.js_calls = []
        self.receivers = {}
        self.total = 0

    def add(self, path, text):
        suffix = Path(path).suffix
        if suffix not in SOURCE:
            return
        if self.total + len(text) > 25_000_000:
            self.notices.add("Source graph limited to 25 million characters")
            return
        self.total += len(text)
        if suffix == ".py":
            try:
                info = Index(path, text)
            except (SyntaxError, ValueError, RecursionError):
                self.notices.add("Some Python could not be parsed")
                return
            self.index[path] = info
            for name in info.definitions:
                if name in self.explicit or name.split(".")[-1] in self.explicit:
                    self.seeds.add((path, name))
        elif suffix in JS:
            for no, line in enumerate(text.splitlines(), 1):
                if line.strip().startswith(("//", "/*", "*")):
                    continue
                prefix = re.match(
                    r"\s*([\w$]+)\.([\w$]+)\s*=\s*(?:async\s*)?function\b", line
                )
                if prefix:
                    self.receivers[(path, prefix[2])] = prefix[1]
                for receiver, name in re.findall(
                    r"\b(?:([\w$]+)\.)?([\w$]+)\s*\(", line
                ):
                    self.js_calls.append((path, no, name, receiver))

    def change(self, path, old_text, new_text, patch):
        if test_path(path):
            return set()
        old = None
        if path.endswith(".py"):
            try:
                old = Index(path, old_text)
            except (SyntaxError, ValueError, RecursionError):
                self.notices.add("Some base Python could not be parsed")
        owners, changes = delta(
            path, old_text, new_text, patch, old, self.index.get(path)
        )
        self.seeds.update((path, n) for n in owners)
        self.facts.extend(changes)
        return {n.split(".")[-1] for n in owners}

    def build(self):
        qualified = defaultdict(set)
        simple = defaultdict(set)
        for path, info in self.index.items():
            for name in info.definitions:
                qualified[info.mod + "." + name].add((path, name))
                simple[name.split(".")[-1]].add((path, name))
        for path, name in self.seeds:
            qualified[module(path) + "." + name].add((path, name))
            simple[name.split(".")[-1]].add((path, name))
        modules = {i.mod: i for i in self.index.values()}
        reverse = defaultdict(list)
        for path, info in self.index.items():
            for owner, call, no, column in info.calls:
                first, _, rest = call.partition(".")
                kind = "local"
                if first in info.aliases:
                    target = info.bindings.get(
                        (no, column), (info.aliases[first] + "." + rest).rstrip(".")
                    )
                    if not target:
                        continue
                    kind = "import"
                    pkg, _, member = target.rpartition(".")
                    # Follow package re-exports without importing project code.
                    for _ in range(4):
                        if target in qualified:
                            break
                        index = modules.get(pkg)
                        if not index or member not in index.aliases:
                            break
                        target = index.aliases[member]
                        pkg, _, member = target.rpartition(".")
                elif first in {"self", "cls"}:
                    target = ".".join([info.mod, owner.split(".")[0], rest])
                else:
                    target = info.mod + "." + call
                choices = qualified.get(target, set())
                if not choices and first not in info.aliases:
                    leaf = call.split(".")[-1]
                    choices = simple.get(leaf, set())
                    kind = "unique name"
                if len(choices) == 1:
                    producer = next(iter(choices))
                    reverse[producer].append(((path, owner), no, kind, column))
        js_seen = set()
        for path, no, name, receiver in self.js_calls:
            choices = simple.get(name, set())
            if len(choices) == 1 and (path, name) not in js_seen:
                source = next(iter(choices))
                if source in self.receivers and receiver != self.receivers[source]:
                    continue
                if source[0] != path and Path(source[0]).suffix in JS:
                    js_seen.add((path, name))
                    reverse[source].append(((path, "<reference>"), no, "text", 0))
        queue = deque((s, 0) for s in sorted(self.seeds))
        visited = set(self.seeds)
        edges = []
        tests = {}
        while queue:
            source, depth = queue.popleft()
            if depth >= self.depth:
                if reverse[source]:
                    self.notices.add("Caller depth limit reached")
                continue

            for dest, no, kind, column in ranked_callers(source, reverse[source]):
                if len(edges) >= self.limit:
                    self.notices.add("Caller edge limit reached")
                    queue.clear()
                    break
                if dest == source:
                    continue
                edge = dict(
                    producer=":".join(source),
                    consumer=":".join(dest),
                    file=dest[0],
                    line=no,
                    column=column + 1,
                    depth=depth + 1,
                    resolution=kind,
                )
                edges.append(edge)
                if test_path(dest[0]):
                    tests.setdefault(
                        dest[0],
                        dict(
                            file=dest[0],
                            line=no,
                            depth=depth + 1,
                            via=edge["producer"],
                            resolution=kind,
                        ),
                    )
                elif dest not in visited:
                    visited.add(dest)
                    queue.append((dest, depth + 1))
        return dict(
            producers=sorted(":".join(s) for s in self.seeds),
            contracts=self.facts,
            edges=edges,
            **risk_paths(self.facts, edges, self.index, tests),
            limits=sorted(self.notices),
        )
