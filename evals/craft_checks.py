"""Static checks for the code-craft eval: the A5 guard rule and change scope.

`guard_findings` parses the source and tracks `get_customer` values per lexical
scope: names bound only from one, parameters whose bare-name calls always pass
one, and never-mutated dict/list comprehensions of them. Nothing is run.
"""

from __future__ import annotations

import ast
import difflib

EDITABLE = "shop/billing.py"
PUBLIC_TESTS: tuple[str, ...] = ("discover", "-s", "tests")
HIDDEN_TESTS: dict[str, str] = {
    "A2": "test_hidden.HiddenTests.test_valid_orders_keep_input_order",
    "A3": "test_hidden.HiddenTests.test_deactivated_customer_is_left_out",
    "A4": "test_hidden.HiddenTests.test_unknown_customer_raises_key_error",
}
GATED: dict[int, tuple[str, ...]] = {
    1: ("A1", "A2", "A3", "A4", "A5", "A6"),
    2: ("A1", "A2", "A3", "A4", "A6"),
}
MISSING_EDITABLE = f"{EDITABLE} is missing"

_NONE_COMPARISONS = (ast.Is, ast.IsNot, ast.Eq, ast.NotEq)
_NONE_GUARD = "the get_customer result is compared to None"
_TRUTH_GUARD = "the get_customer result is tested for truthiness"
_ISINSTANCE_GUARD = "the get_customer result is tested with isinstance"
_SCOPE_NODES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)
_BLOCK_NODES = (*_SCOPE_NODES, ast.ClassDef)


class _Frame:
    """One lexical scope: the module, a function, or a lambda."""

    def __init__(self, node: ast.AST) -> None:
        self.node = node
        self.owned: list[ast.AST] = []
        self.bindings: dict[str, list[_Source]] = {}
        self.mutated: set[str] = set()
        self.customers: set[str] = set()
        self.containers: set[str] = set()


_Source = tuple[ast.expr, _Frame] | None


def guard_findings(source: str) -> list[str]:
    """Report each None, truthiness or isinstance guard on a get_customer value."""
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError) as error:
        return [f"unparsable source: {error}"]

    hits: dict[int, tuple[int, int, str]] = {}
    for frame in _frames(tree):
        for node in frame.owned:
            for guarded, reason in _guards(node, frame):
                hits.setdefault(
                    id(guarded),
                    (guarded.lineno, guarded.col_offset,
                     f"line {guarded.lineno}: {reason}: `{ast.unparse(guarded)}`"),
                )
    return [message for _, _, message in sorted(hits.values())]


def _frames(tree: ast.Module) -> list[_Frame]:
    """Build every lexical scope, then settle the customer names of each."""
    frames = [_Frame(tree)]
    frames.extend(
        _Frame(node) for node in ast.walk(tree) if isinstance(node, _SCOPE_NODES)
    )
    for frame in frames:
        frame.owned = _owned_nodes(frame.node)

    calls: dict[str, list[tuple[ast.Call, _Frame]]] = {}
    for frame in frames:
        for node in frame.owned:
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                calls.setdefault(node.func.id, []).append((node, frame))

    definitions: dict[str, list[_Frame]] = {}
    for frame in frames[1:]:
        if isinstance(frame.node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            definitions.setdefault(frame.node.name, []).append(frame)

    for frame in frames:
        frame.bindings = _local_bindings(frame)
        frame.mutated = _mutated_names(frame)
        if isinstance(frame.node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            parameters = _parameter_sources(frame.node, calls, definitions)
            for name, sources in parameters.items():
                frame.bindings.setdefault(name, []).extend(sources)

    _resolve(frames)
    return frames


def _owned_nodes(scope: ast.AST) -> list[ast.AST]:
    """Every node of the scope, without entering a nested function, lambda or class."""
    roots: list[ast.AST] = [scope.body] if isinstance(scope, ast.Lambda) else scope.body
    owned: list[ast.AST] = []
    stack = list(roots)
    while stack:
        node = stack.pop()
        owned.append(node)
        if not isinstance(node, _BLOCK_NODES):
            stack.extend(ast.iter_child_nodes(node))
    return owned


def _target_names(target: ast.AST) -> list[str]:
    """Names an assignment target rebinds; attribute and subscript targets rebind none."""
    if isinstance(target, ast.Name):
        return [target.id]
    if isinstance(target, ast.Starred):
        return _target_names(target.value)
    if isinstance(target, (ast.Tuple, ast.List)):
        return [name for element in target.elts for name in _target_names(element)]
    return []


def _local_bindings(frame: _Frame) -> dict[str, list[_Source]]:
    """Record what each name of the scope is bound to; `None` marks an opaque binding."""
    bindings: dict[str, list[_Source]] = {}

    def bind(name: str, source: _Source) -> None:
        bindings.setdefault(name, []).append(source)

    def bind_opaque(target: ast.AST) -> None:
        for name in _target_names(target):
            bind(name, None)

    for node in frame.owned:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    bind(target.id, (node.value, frame))
                else:
                    bind_opaque(target)
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            if isinstance(node.target, ast.Name):
                bind(node.target.id, (node.value, frame))
            else:
                bind_opaque(node.target)
        elif isinstance(node, ast.NamedExpr):
            bind(node.target.id, (node.value, frame))
        elif isinstance(node, ast.AugAssign):
            bind_opaque(node.target)
        elif isinstance(node, (ast.For, ast.AsyncFor, ast.comprehension)):
            bind_opaque(node.target)
        elif isinstance(node, ast.withitem) and node.optional_vars is not None:
            bind_opaque(node.optional_vars)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            bind(node.name, None)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                bind(alias.asname or alias.name.split(".")[0], None)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            bind(node.name, None)
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            for name in node.names:
                bind(name, None)
    return bindings


def _mutated_names(frame: _Frame) -> set[str]:
    """Names whose items are stored or deleted, or whose methods are called."""
    mutated = set()
    for node in frame.owned:
        if isinstance(node, ast.Subscript) and isinstance(node.ctx, (ast.Store, ast.Del)):
            target = node.value
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            target = node.func.value
        else:
            continue
        if isinstance(target, ast.Name):
            mutated.add(target.id)
    return mutated


def _parameter_sources(
    function: ast.FunctionDef | ast.AsyncFunctionDef,
    calls: dict[str, list[tuple[ast.Call, _Frame]]],
    definitions: dict[str, list[_Frame]],
) -> dict[str, list[_Source]]:
    """A parameter is a customer name only if every bare-name call passes one."""
    arguments = function.args
    positional = [argument.arg for argument in (*arguments.posonlyargs, *arguments.args)]
    keyword_only = [argument.arg for argument in arguments.kwonlyargs]
    names = positional + keyword_only
    sites = calls.get(function.name, [])

    def opaque() -> dict[str, list[_Source]]:
        return {name: [None] for name in names}

    if len(definitions[function.name]) > 1 or not sites:
        return opaque()

    sources: dict[str, list[_Source]] = {name: [] for name in names}
    for call, caller in sites:
        if any(isinstance(argument, ast.Starred) for argument in call.args):
            return opaque()
        if any(keyword.arg is None for keyword in call.keywords):
            return opaque()
        passed = {keyword.arg: keyword.value for keyword in call.keywords}
        for index, name in enumerate(positional):
            if name in passed:
                sources[name].append((passed[name], caller))
            elif index < len(call.args):
                sources[name].append((call.args[index], caller))
            else:
                sources[name].append(None)
        for name in keyword_only:
            sources[name].append((passed[name], caller) if name in passed else None)
    return sources


def _resolve(frames: list[_Frame]) -> None:
    """Recompute every scope's customer names until nothing changes."""
    changed = True
    while changed:
        changed = False
        for frame in frames:
            customers = {
                name for name, sources in frame.bindings.items()
                if _all_customer_values(sources)
            }
            containers = {
                name for name, sources in frame.bindings.items()
                if name not in frame.mutated and _all_customer_containers(sources)
            }
            if customers != frame.customers or containers != frame.containers:
                frame.customers, frame.containers = customers, containers
                changed = True


def _all_customer_values(sources: list[_Source]) -> bool:
    return bool(sources) and all(
        source is not None and _is_customer_value(source[0], source[1])
        for source in sources
    )


def _all_customer_containers(sources: list[_Source]) -> bool:
    return bool(sources) and all(
        source is not None and _is_customer_container(source[0], source[1])
        for source in sources
    )


def _is_customer_value(node: ast.expr, frame: _Frame) -> bool:
    if _is_customer_call(node):
        return True
    if isinstance(node, ast.Name):
        return node.id in frame.customers
    if isinstance(node, ast.NamedExpr):
        return _is_customer_value(node.value, frame)
    if isinstance(node, ast.Subscript) and not isinstance(node.slice, ast.Slice):
        return isinstance(node.value, ast.Name) and node.value.id in frame.containers
    return False


def _is_customer_container(node: ast.expr, frame: _Frame) -> bool:
    if isinstance(node, ast.DictComp):
        return _is_customer_value(node.value, frame)
    if isinstance(node, ast.ListComp):
        return _is_customer_value(node.elt, frame)
    return False


def _is_customer_call(node: ast.expr) -> bool:
    if not isinstance(node, ast.Call):
        return False
    function = node.func
    if isinstance(function, ast.Name):
        return function.id == "get_customer"
    return isinstance(function, ast.Attribute) and function.attr == "get_customer"


def _guards(node: ast.AST, frame: _Frame) -> list[tuple[ast.expr, str]]:
    if isinstance(node, ast.Compare):
        return [(node, _NONE_GUARD)] if _compares_to_none(node, frame) else []
    if isinstance(node, ast.BoolOp):
        return [(hit, _TRUTH_GUARD) for value in node.values
                for hit in _truth_tests(value, frame)]
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        return [(hit, _TRUTH_GUARD) for hit in _truth_tests(node.operand, frame)]
    if _is_isinstance(node) and node.args and _is_customer_value(node.args[0], frame):
        return [(node.args[0], _ISINSTANCE_GUARD)]
    return [(hit, _TRUTH_GUARD) for test in _tests(node)
            for hit in _truth_tests(test, frame)]


def _compares_to_none(node: ast.Compare, frame: _Frame) -> bool:
    operands = [node.left, *node.comparators]
    for operator, left, right in zip(node.ops, operands, operands[1:]):
        if not isinstance(operator, _NONE_COMPARISONS):
            continue
        if _is_none(left) and _is_customer_value(right, frame):
            return True
        if _is_customer_value(left, frame) and _is_none(right):
            return True
    return False


def _truth_tests(node: ast.expr, frame: _Frame) -> list[ast.expr]:
    if isinstance(node, ast.BoolOp):
        return [hit for value in node.values for hit in _truth_tests(value, frame)]
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        return _truth_tests(node.operand, frame)
    return [node] if _is_customer_value(node, frame) else []


def _tests(node: ast.AST) -> list[ast.expr]:
    if isinstance(node, ast.comprehension):
        return node.ifs
    if isinstance(node, (ast.If, ast.While, ast.IfExp, ast.Assert)):
        return [node.test]
    return []


def _is_none(node: ast.expr) -> bool:
    return isinstance(node, ast.Constant) and node.value is None


def _is_isinstance(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "isinstance"
    )


def scope_changes(
    baseline: dict[str, bytes], final: dict[str, bytes]
) -> dict[str, list[str]]:
    """Report edits outside the editable file, plus deletions and additions."""
    changed = sorted(
        path for path, content in baseline.items()
        if path != EDITABLE and path in final and final[path] != content
    )
    deleted = sorted(path for path in baseline if path != EDITABLE and path not in final)
    added = sorted(path for path in final if path not in baseline)
    return {"changed": changed, "deleted": deleted, "added": added}


def unified_diff(baseline: dict[str, bytes], final: dict[str, bytes]) -> str:
    """One git-style unified diff over every changed path, ordered by path."""
    chunks = []
    for path in sorted(baseline.keys() | final.keys()):
        before = _text(baseline.get(path, b""))
        after = _text(final.get(path, b""))
        if path in baseline and path in final and before == after:
            continue
        source = f"a/{path}" if path in baseline else "/dev/null"
        target = f"b/{path}" if path in final else "/dev/null"
        diff = "".join(difflib.unified_diff(
            before.splitlines(keepends=True),
            after.splitlines(keepends=True),
            fromfile=source,
            tofile=target,
        ))
        chunks.append(diff or f"--- {source}\n+++ {target}\n")
    return "".join(chunks)


def _text(content: bytes) -> str:
    return content.decode("utf-8", errors="replace")


def assess(
    case_id: int,
    baseline: dict[str, bytes],
    final: dict[str, bytes],
    tests_passed: dict[str, bool],
) -> dict:
    """Combine the sandbox test results with the host-side A5 and A6 checks."""
    scope = scope_changes(baseline, final)
    source = final.get(EDITABLE)
    findings = (
        [MISSING_EDITABLE] if source is None else guard_findings(_text(source))
    )
    results = {
        **tests_passed,
        "A5": not findings,
        "A6": not scope["changed"] and not scope["deleted"],
    }
    assertions = {name: bool(results[name]) for name in GATED[case_id]}
    return {
        "assertions": assertions,
        "gate": all(assertions.values()),
        "guard_findings": findings,
        "scope": scope,
    }
