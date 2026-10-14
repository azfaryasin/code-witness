import ast
from collections import Counter

from app.models.domain import Analysis, Call, Symbol, key


def analyze(repository_id: str, revision: str, path: str, source: bytes) -> Analysis:
    result = Analysis(repository_id=repository_id, revision=revision, path=path)
    try:
        tree = ast.parse(source, filename=path)
    except (SyntaxError, ValueError, UnicodeError, RecursionError) as exc:
        result.warnings.append(f"{path}: {type(exc).__name__}: {exc}")
        return result
    definitions: list[tuple[ast.AST, Symbol]] = []

    def visit(node: ast.AST, scope: str = "") -> None:
        for child in ast.iter_child_nodes(node):
            nested = scope
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                nested = f"{scope}.{child.name}" if scope else child.name
                start = min([child.lineno] + [d.lineno for d in child.decorator_list])
                symbol = Symbol(
                    key=key(repository_id, revision, path, nested, str(start)),
                    qualified_name=nested,
                    kind="class" if isinstance(child, ast.ClassDef) else "function",
                    start=start,
                    end=child.end_lineno or child.lineno,
                )
                result.symbols.append(symbol)
                definitions.append((child, symbol))
            visit(child, nested)

    visit(tree)
    # Only unambiguous module-level function bindings are resolved. Attribute and imported
    # calls remain unknown; this intentionally under-approximates Python's dynamic semantics.
    bindings = Counter()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            bindings[node.name] += 1
        else:
            for item in ast.walk(node):
                if isinstance(item, ast.Name) and isinstance(item.ctx, ast.Store):
                    bindings[item.id] += 1
                if isinstance(item, (ast.Import, ast.ImportFrom)):
                    for alias in item.names:
                        bindings[alias.asname or alias.name.split(".")[0]] += 1
    top = {
        node.name: symbol.key
        for node, symbol in definitions
        if node in tree.body and symbol.kind == "function" and bindings[node.name] == 1
    }
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            result.imports.append(ast.unparse(node))

    def body_nodes(node):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
                continue
            yield child
            yield from body_nodes(child)

    for node, symbol in definitions:
        if symbol.kind != "function":
            continue
        nodes = list(body_nodes(node))
        shadowed = {n.arg for n in nodes if isinstance(n, ast.arg)}
        shadowed |= {
            n.id
            for n in nodes
            if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del))
        }
        for item in nodes:
            if isinstance(item, (ast.Import, ast.ImportFrom)):
                shadowed.update(a.asname or a.name.split(".")[0] for a in item.names)
        # Nested definitions bind names in the enclosing function as well.
        shadowed.update(
            n.name
            for n in ast.walk(node)
            if n is not node
            and isinstance(n, (ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef))
        )
        for item in nodes:
            if isinstance(item, ast.Call):
                name = item.func.id if isinstance(item.func, ast.Name) else None
                if name in top and name not in shadowed and "." not in symbol.qualified_name:
                    result.calls.append(Call(source=symbol.key, target=top[name], line=item.lineno))
                elif name in top and name not in shadowed and isinstance(node, ast.FunctionDef):
                    # Methods can refer to globals, but nested functions need lexical resolution.
                    parent = symbol.qualified_name.rsplit(".", 1)[0]
                    if any(
                        s.qualified_name == parent and s.kind == "class" for s in result.symbols
                    ):
                        result.calls.append(
                            Call(source=symbol.key, target=top[name], line=item.lineno)
                        )
                    else:
                        result.unknown_calls.append(
                            f"{symbol.qualified_name}:{item.lineno}:{ast.unparse(item.func)}"
                        )
                else:
                    result.unknown_calls.append(
                        f"{symbol.qualified_name}:{item.lineno}:{ast.unparse(item.func)}"
                    )
    return result


def affected(analysis: Analysis, ranges: list[tuple[int, int]]) -> list[Symbol]:
    hits = [
        s
        for s in analysis.symbols
        if any(s.start <= end and start <= s.end for start, end in ranges)
    ]
    # Classes are fallback candidates when a change hits no contained function.
    return [
        s
        for s in hits
        if s.kind == "function"
        or not any(f.kind == "function" and s.start <= f.start <= f.end <= s.end for f in hits)
    ]
