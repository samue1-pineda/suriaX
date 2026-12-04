"""De qué tipo es dueño un hook."""

from __future__ import annotations

from compiler.syntax import ast_nodes as ast
from typing import Optional
from .vocabulary import HookKind


def hook_owner_type_name(fn: ast.FunctionDecl, kind: HookKind) -> Optional[str]:
    """Nombre del tipo nominal dueño del hook, o ``None``.

    Solo mira el primer parámetro; para registrar un hook, :func:`validate_hook`.
    """
    if not fn.params:
        return None
    return _nominal_ptr_target(fn.params[0].type)


def _nominal_ptr_target(type_expr: ast.TypeExpr) -> Optional[str]:
    """``T ptr`` (T nominal) -> ``"T"``; cualquier otra forma -> ``None``."""
    if isinstance(type_expr, ast.PointerTypeExpr) and isinstance(type_expr.inner, ast.NominalTypeExpr):
        return type_expr.inner.name
    return None


def _nominal_target(type_expr: ast.TypeExpr) -> Optional[str]:
    """``T`` o ``T ptr`` (T nominal) -> ``"T"``; otra forma -> ``None``.

    ``__cast__`` produce y consume valores, no solo referencias."""
    if isinstance(type_expr, ast.NominalTypeExpr):
        return type_expr.name
    return _nominal_ptr_target(type_expr)
