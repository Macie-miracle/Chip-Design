"""A small, safe arithmetic evaluator for calculation worksheets (no attribute access, no calls
except a fixed list of math functions)."""
from __future__ import annotations

import ast
import math
import operator
from typing import Any, Mapping

_BIN = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.Pow: operator.pow, ast.Mod: operator.mod, ast.FloorDiv: operator.floordiv}
_CMP = {ast.Lt: operator.lt, ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge,
        ast.Eq: operator.eq, ast.NotEq: operator.ne}
_FUN = {"min": min, "max": max, "abs": abs, "sqrt": math.sqrt, "ceil": math.ceil, "floor": math.floor,
        "round": round, "log10": math.log10}


class ExprError(ValueError):
    pass


class Missing(Exception):
    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.name = name


def evaluate(expr: str, env: Mapping[str, Any]) -> Any:
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError as e:
        raise ExprError(f"Syntax error in {expr!r}: {e.msg}") from None
    return _ev(tree.body, env)


def names(expr: str) -> set[str]:
    return {n.id for n in ast.walk(ast.parse(expr, mode="eval")) if isinstance(n, ast.Name) and n.id not in _FUN}


def _ev(n: ast.AST, env: Mapping[str, Any]) -> Any:
    if isinstance(n, ast.Constant) and isinstance(n.value, (int, float, bool)):
        return n.value
    if isinstance(n, ast.Name):
        if n.id not in env:
            raise ExprError(f"Unknown name {n.id!r}")
        v = env[n.id]
        if v is None:
            raise Missing(n.id)
        return v
    if isinstance(n, ast.BinOp) and type(n.op) in _BIN:
        a, b = _ev(n.left, env), _ev(n.right, env)
        if isinstance(n.op, ast.Div) and b == 0:
            raise ExprError("Division by zero")
        return _BIN[type(n.op)](a, b)
    if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd, ast.Not)):
        v = _ev(n.operand, env)
        return -v if isinstance(n.op, ast.USub) else (not v) if isinstance(n.op, ast.Not) else v
    if isinstance(n, ast.BoolOp):
        vals = [_ev(v, env) for v in n.values]
        return all(vals) if isinstance(n.op, ast.And) else any(vals)
    if isinstance(n, ast.Compare) and all(type(o) in _CMP for o in n.ops):
        left = _ev(n.left, env)
        for op, right_n in zip(n.ops, n.comparators):
            right = _ev(right_n, env)
            if not _CMP[type(op)](left, right):
                return False
            left = right
        return True
    if isinstance(n, ast.IfExp):
        return _ev(n.body, env) if _ev(n.test, env) else _ev(n.orelse, env)
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in _FUN and not n.keywords:
        return _FUN[n.func.id](*[_ev(a, env) for a in n.args])
    raise ExprError(f"Expression element {type(n).__name__} is not allowed")
