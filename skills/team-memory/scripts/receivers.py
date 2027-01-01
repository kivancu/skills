"""Resolve unambiguous Python import aliases without executing project code."""

import ast
from collections import defaultdict
from pathlib import Path


def dotted(node):
    suffix = []
    while isinstance(node, ast.Attribute):
        suffix.append(node.attr)
        node = node.value
    return ".".join([node.id, *reversed(suffix)]) if isinstance(node, ast.Name) else ""


def keyword_names(call):
    """Collect guaranteed keyword names. None marks additional unknown keys."""

    def unpack(expr):
        if not isinstance(expr, ast.Dict):
            yield None
            return
        for key, value in zip(expr.keys, expr.values):
            if key is None:
                yield from unpack(value)
            elif isinstance(key, ast.Constant) and isinstance(key.value, str):
                yield key.value
            else:
                yield None

    names = set()
    for kw in call.keywords:
        if kw.arg is None:
            names.update(unpack(kw.value))
        else:
            names.add(kw.arg)
    return names


def receivers(tree, path):
    """Map Call nodes to (full name, resolved). Shadowed bindings stay uncertain."""
    pkg = list(Path(path).parent.parts)
    if pkg[:1] == ["src"]:
        pkg.pop(0)
    scopes = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)
    comprehensions = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
    tables = defaultdict(lambda: defaultdict(set))
    sites = []

    def index(node, scope):
        if isinstance(node, comprehensions):
            # Only the first iterable is evaluated in the enclosing scope.
            inner = (*scope, node)
            for i, generator in enumerate(node.generators):
                index(generator.iter, inner if i else scope)
                index(generator.target, inner)
                for condition in generator.ifs:
                    index(condition, inner)
            if isinstance(node, ast.DictComp):
                index(node.key, inner)
                index(node.value, inner)
            else:
                index(node.elt, inner)
            return
        if isinstance(node, ast.NamedExpr):
            # A walrus in a comprehension binds in the containing function/module.
            index(node.value, scope)
            while scope and isinstance(scope[-1], comprehensions):
                scope = scope[:-1]
            index(node.target, scope)
            return
        names = tables[scope]
        if isinstance(node, (ast.ImportFrom, ast.Import)):
            prefix = []
            if isinstance(node, ast.ImportFrom):
                if node.level:
                    prefix = pkg[: max(0, len(pkg) + 1 - node.level)]
                if node.module:
                    prefix.append(node.module)
            for alias in node.names:
                local = alias.asname or alias.name.split(".")[0]
                origin = (
                    alias.name
                    if alias.asname or isinstance(node, ast.ImportFrom)
                    else local
                )
                names[local].add(".".join([*prefix, origin]))
        elif isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            names[node.id].add(None)
        elif isinstance(node, ast.arg):
            names[node.arg].add(None)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            names[node.name].add(None)
        elif isinstance(node, ast.Call):
            sites.append((node, scope))
        if isinstance(node, scopes):
            if hasattr(node, "name"):
                names[node.name].add(None)
            scope = (*scope, node)
        for child in ast.iter_child_nodes(node):
            index(child, scope)

    index(tree, ())
    result = {}
    for call, scope in sites:
        name = dotted(call.func)
        first, sep, tail = name.partition(".")
        for i in range(len(scope), -1, -1):
            bindings = tables[scope[:i]].get(first)
            if bindings:
                break
        target = next(iter(bindings)) if bindings and len(bindings) == 1 else None
        result[call] = (target + sep + tail, True) if target else (name, False)
    return result
