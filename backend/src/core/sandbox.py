"""Hardened sandbox for executing untrusted Python code.

Uses a combination of:
- AST-level static analysis to reject dangerous constructs
- Restricted __builtins__ (no type/isinstance)
- Resource limits (CPU 5s, memory 50MB)
"""

import ast
import json
import resource
from typing import Any

# Identifiers that must never appear in sandboxed code
_FORBIDDEN_NAMES = frozenset({
    "import", "__import__", "eval", "compile", "exec", "open",
    "__builtins__", "globals", "locals",
    "getattr", "setattr", "delattr",
    "__class__", "__bases__", "__subclasses__",
    "__globals__", "__code__", "__closure__",
    "type", "isinstance",  # key escape gadgets removed
})

SAFER_BUILTINS: dict[str, Any] = {
    "print": print,
    "len": len,
    "range": range,
    "str": str,
    "int": int,
    "float": float,
    "bool": bool,
    "list": list,
    "dict": dict,
    "set": set,
    "tuple": tuple,
    "sorted": sorted,
    "enumerate": enumerate,
    "zip": zip,
    "map": map,
    "filter": filter,
    "json": json,
    "json_loads": json.loads,
    "json_dumps": json.dumps,
    "abs": abs,
    "min": min,
    "max": max,
    "sum": sum,
    "round": round,
    "True": True,
    "False": False,
    "None": None,
}


class _ASTValidator(ast.NodeVisitor):
    """Walk the AST and reject any Name or Attribute node that matches
    a forbidden identifier."""

    def __init__(self) -> None:
        self.violations: list[str] = []

    def _check(self, name: str, node: ast.AST) -> None:
        if name in _FORBIDDEN_NAMES:
            self.violations.append(
                f"Forbidden identifier '{name}' at line {getattr(node, 'lineno', '?')}"
            )

    def visit_Name(self, node: ast.Name) -> None:  # noqa: N802
        self._check(node.id, node)
        self.generic_visit(node)

    def visit_Attribute(self, node: ast.Attribute) -> None:  # noqa: N802
        self._check(node.attr, node)
        self.generic_visit(node)

    def visit_Import(self, node: ast.Import) -> None:  # noqa: N802
        self.violations.append(f"import statement at line {node.lineno}")

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:  # noqa: N802
        self.violations.append(f"import-from statement at line {node.lineno}")


def _validate_ast(code: str) -> None:
    """Parse *code* and reject it if it contains forbidden constructs."""
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        raise ValueError(f"Syntax error in sandboxed code: {exc}") from exc

    validator = _ASTValidator()
    validator.visit(tree)
    if validator.violations:
        raise ValueError("Sandbox violation: " + "; ".join(validator.violations))


def _validate_co_names(code_obj: Any) -> None:
    """Recursively check every code object's co_names."""
    for name in code_obj.co_names:
        if name in _FORBIDDEN_NAMES:
            raise ValueError(f"Sandbox violation: forbidden name '{name}' in compiled code")
    for const in code_obj.co_consts:
        if hasattr(const, "co_names"):
            _validate_co_names(const)


def run_sandboxed_code(code: str, input_data: dict) -> dict:
    """Execute *code* in a hardened sandbox and return its ``result`` variable.

    Parameters
    ----------
    code : str
        Python source to execute.  Must assign a dict to a variable named
        ``result``.
    input_data : dict
        Injected as ``input_data`` in the execution namespace.

    Returns
    -------
    dict
        The value of ``result`` after execution (empty dict if unset).

    Raises
    ------
    ValueError
        If static analysis or runtime checks reject the code.
    """
    # --- static analysis ---
    _validate_ast(code)

    # --- compile & verify co_names ---
    code_obj = compile(code, "<sandbox>", "exec")
    _validate_co_names(code_obj)

    # --- resource limits ---
    cpu_limit = (5, 5)                                       # 5 seconds CPU
    resource.setrlimit(resource.RLIMIT_CPU, cpu_limit)
    try:
        mem_limit = (50 * 1024 * 1024, 50 * 1024 * 1024)     # 50 MB
        resource.setrlimit(resource.RLIMIT_AS, mem_limit)
    except (ValueError, OSError):
        pass  # macOS has limited RLIMIT_AS support

    local_vars: dict[str, Any] = {"input_data": input_data, "result": None}

    try:
        exec(code_obj, {"__builtins__": SAFER_BUILTINS}, local_vars)  # noqa: S102
    except Exception as exc:
        raise ValueError(f"Code execution error: {exc}") from exc

    return local_vars.get("result") or {}
