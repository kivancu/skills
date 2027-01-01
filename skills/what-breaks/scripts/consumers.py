"""Match small, statically visible response reads to changes and downstream tests."""

import ast
from collections import Counter, defaultdict, deque


def local_lookups(tree):
    """Recognize the small helper form: def label(x): table = {...}; return table[x]."""
    names = Counter()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names[node.name] += 1
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            names[node.id] += 1
        elif isinstance(node, ast.arg):
            names[node.arg] += 1
        elif isinstance(node, ast.alias):
            names[node.asname or node.name.split(".")[0]] += 1
    helpers = {}
    for fn in tree.body:
        if (
            not isinstance(fn, ast.FunctionDef)
            or names[fn.name] != 1
            or fn.decorator_list
            or len(fn.body) != 2
            or len(fn.args.args) != 1
            or fn.args.posonlyargs
        ):
            continue
        assign, ret = fn.body
        if (
            not isinstance(assign, ast.Assign)
            or len(assign.targets) != 1
            or not isinstance(assign.targets[0], ast.Name)
            or not isinstance(assign.value, ast.Dict)
            or not isinstance(ret, ast.Return)
            or not isinstance(ret.value, ast.Subscript)
        ):
            continue
        read = ret.value
        if (
            isinstance(read.value, ast.Name)
            and read.value.id == assign.targets[0].id
            and isinstance(read.slice, ast.Name)
            and read.slice.id == fn.args.args[0].arg
            and read.value.id != read.slice.id
        ):
            helpers[fn.name] = (read.value.id, read.lineno)
    return helpers


def accesses(tree):
    """Track a call result within straight-line code. Don't guess across branches."""
    reads = defaultdict(list)
    helpers = local_lookups(tree)

    def result(expr):
        # Match the call's coordinates, not the start of the await expression.
        return expr.value if isinstance(expr, ast.Await) else expr

    def inspect(node, values):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in helpers
            and len(node.args) == 1
        ):
            arg = result(node.args[0])
            source = values.get(arg.id) if isinstance(arg, ast.Name) else arg
            if isinstance(source, ast.Call):
                name, line = helpers[node.func.id]
                reads[source.lineno, source.col_offset].append(
                    ("mapping", name, line, False, node.func.id)
                )
            return
        if isinstance(node, ast.Subscript) and isinstance(node.ctx, ast.Load):
            target, key, optional = node.value, node.slice, False
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "get"
            and node.args
        ):
            target, key, optional = node.func.value, node.args[0], True
        else:
            return
        target, key = result(target), result(key)
        if isinstance(key, ast.Constant) and isinstance(key.value, str):
            source = values.get(target.id) if isinstance(target, ast.Name) else target
            access = ("field", key.value)
        elif isinstance(target, ast.Name):
            source = values.get(key.id) if isinstance(key, ast.Name) else key
            access = ("mapping", target.id)
        else:
            return
        if isinstance(source, ast.Call):
            reads[(source.lineno, source.col_offset)].append(
                (*access, node.lineno, optional, None)
            )

    def direct(node):
        # Conditional reads, comprehensions and delayed evaluation need flow analysis.
        if isinstance(
            node,
            (
                ast.IfExp,
                ast.BoolOp,
                ast.Lambda,
                ast.ListComp,
                ast.SetComp,
                ast.GeneratorExp,
                ast.DictComp,
                ast.NamedExpr,
            ),
        ):
            return
        yield node
        for child in ast.iter_child_nodes(node):
            yield from direct(child)

    for container in ast.walk(tree):
        for _, block in ast.iter_fields(container):
            if (
                not isinstance(block, list)
                or not block
                or not isinstance(block[0], ast.stmt)
            ):
                continue
            values = {}
            for stmt in block:
                if not isinstance(
                    stmt, (ast.Assign, ast.AnnAssign, ast.Expr, ast.Return, ast.Assert)
                ):
                    values.clear()
                    continue
                safe_reads = set()
                for node in direct(stmt):
                    inspect(node, values)
                    if isinstance(node, ast.Subscript) and isinstance(
                        node.ctx, ast.Load
                    ):
                        safe_reads.add(node.value)
                    elif (
                        isinstance(node, ast.Call)
                        and isinstance(node.func, ast.Attribute)
                        and node.func.attr == "get"
                    ):
                        safe_reads.add(node.func.value)
                # A mutation, reassignment or passing a value elsewhere ends the inference.
                for node in ast.walk(stmt):
                    if isinstance(node, ast.Name) and node not in safe_reads:
                        values.pop(node.id, None)
                if isinstance(stmt, (ast.Assign, ast.AnnAssign)):
                    value = result(stmt.value)
                    if not isinstance(value, ast.Call):
                        continue
                    targets = (
                        stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]
                    )
                    if len(targets) == 1 and isinstance(targets[0], ast.Name):
                        values[targets[0].id] = value
    return reads


def risk_paths(facts, edges, index, tests):
    outgoing = defaultdict(list)
    for edge in edges:
        outgoing[edge["producer"]].append(edge)

    def route(start):
        queue = deque([(start, [start])])
        seen = {start}
        while queue:
            node, chain = queue.popleft()
            for edge in outgoing[node]:
                dest = edge["consumer"]
                if dest in seen or edge["resolution"] in {"text", "unique name"}:
                    continue
                if edge["file"] in tests:
                    return chain + [dest], edge
                seen.add(dest)
                queue.append((dest, chain + [dest]))
        return [start], None

    risks = []
    fallbacks = []
    chains = []
    prioritized = {}
    for fact in facts:
        if fact["kind"] not in {"response", "enum"}:
            continue
        producer = fact["file"] + ":" + fact["symbol"]
        for edge in outgoing[producer]:
            info = index.get(edge["file"])
            if not info or edge["resolution"] in {"text", "unique name"}:
                continue
            for kind, name, line, optional, helper in info.reads.get(
                (edge["line"], edge["column"] - 1), ()
            ):
                if kind == "field":
                    if name not in fact.get("removed_fields", []):
                        continue
                    missing = [name]
                else:
                    owner = helper or edge["consumer"].rsplit(":", 1)[1]
                    keys = info.maps.get((owner, name), info.maps.get(("", name)))
                    if keys is None:
                        continue
                    missing = sorted(set(fact["added"]) - keys)
                    if not missing:
                        continue
                row = dict(file=edge["file"], line=line, missing=missing)
                if optional:
                    fallbacks.append(row)
                    continue
                risks.append(row)
                chain, test = route(edge["consumer"])
                if helper:
                    chain.insert(0, edge["file"] + ":" + helper)
                if edge["file"] in tests:
                    test = edge
                if test:
                    prioritized.setdefault(
                        test["file"],
                        dict(
                            file=test["file"],
                            line=test["line"],
                            via=test["producer"],
                            depth=test["depth"],
                            resolution=test["resolution"],
                        ),
                    )
                chains.append(
                    dict(
                        **row,
                        producer=producer,
                        producer_line=fact["line"],
                        consumers=chain,
                        first_test=test["file"] if test else None,
                        kind=kind,
                        origin="introduced",
                    )
                )
    chains.sort(
        key=lambda c: (not c["first_test"], c["kind"] != "field", c["file"], c["line"])
    )
    ordered = {
        c["first_test"]: prioritized[c["first_test"]] for c in chains if c["first_test"]
    }
    ordered.update({k: v for k, v in tests.items() if k not in ordered})
    return dict(
        risks=risks,
        fallbacks=fallbacks,
        risk_paths=chains,
        tests=list(ordered.values()),
    )
