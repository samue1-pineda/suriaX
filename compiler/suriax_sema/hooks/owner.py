"""De qué tipo es dueño un hook."""

from __future__ import annotations

from suriax_ast import ast_nodes as ast
from typing import Optional
from .vocabulary import HookKind


def hook_owner_type_name(fn: ast.FunctionDecl, kind: HookKind) -> Optional[str]:
    """Nombre del tipo nominal dueño del hook, según su convención de firma.

    Vista permisiva (solo el lado que define al dueño, sin validar el resto
    de la firma); para el registro real usar :func:`validate_hook`, que
    valida la firma completa.
    """
    if not fn.params:
        return None
    return _nominal_ptr_target(fn.params[0].type)


def _nominal_ptr_target(type_expr: ast.TypeExpr) -> Optional[str]:
    """``T ptr`` (T nominal) -> ``"T"``; cualquier otra forma -> ``None``.

    Mira la FORMA del AST (``PointerTypeExpr`` con ``inner`` nominal), que es
    idéntica se escriba ``T ptr`` (hoy) o ``ptr T`` (sintaxis retirada)."""
    if isinstance(type_expr, ast.PointerTypeExpr) and isinstance(type_expr.inner, ast.NominalTypeExpr):
        return type_expr.inner.name
    return None


def _nominal_target(type_expr: ast.TypeExpr) -> Optional[str]:
    """``T`` o ``T ptr`` (T nominal) -> ``"T"``; otra forma -> ``None``.

    Variante de :func:`_nominal_ptr_target` que también acepta el nominal
    PLANO: ``__cast__`` produce/consume VALORES (``-> int8``), no solo
    referencias como el resto de hooks."""
    if isinstance(type_expr, ast.NominalTypeExpr):
        return type_expr.name
    return _nominal_ptr_target(type_expr)
