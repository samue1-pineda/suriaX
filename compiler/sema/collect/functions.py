"""Funciones y globales."""

from __future__ import annotations

from compiler.errors import SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import Type
from typing import Tuple
from ..context import SemanticContext
from ..symbol_table import Symbol, SymbolKind
from .registry import _declare_type_params


def _collect_function(fn: ast.FunctionDecl, ctx: SemanticContext) -> None:
    # lo decide el especificador, no la forma '__x__'
    if fn.specifier == "hook":
        _hooks._collect_hook(fn, ctx)
        return
    if fn.specifier == "dunder":
        _hooks._collect_dunder(fn, ctx)
        return

    # los parámetros de tipo antes que la firma, que los nombra
    _declare_type_params(fn, ctx)
    param_types: Tuple[Type, ...] = tuple(
        p.restype for p in fn.params if p.restype is not None
    )
    symbol = Symbol(
        name=fn.name, kind=SymbolKind.FUNCTION, ln=fn.ln, col=fn.col,
        type=fn.return_restype, param_types=param_types,
        visibility=fn.visibility, type_params=tuple(fn.type_params),
        prototype=fn.body is None,
    )
    if not ctx.scope.define_value(symbol):
        ctx.error(SemanticError.DuplicateSymbolError(
            f"la función '{fn.name}' ya está declarada en este scope",
            line=fn.ln, column=fn.col,
        ))
        return
    ctx.fn_symbols[id(fn)] = symbol


def _collect_global_var(node: ast.VarDecl, ctx: SemanticContext) -> None:
    """Registra una global; la resolución valida su inicializador sin redefinirla."""
    symbol = Symbol(
        name=node.name, kind=SymbolKind.VAR, ln=node.ln, col=node.col,
        type=node.restype, mutable=(node.qualifier != "const"),
        visibility=node.visibility,
    )
    if not ctx.scope.define_value(symbol):
        ctx.error(SemanticError.DuplicateSymbolError(
            f"'{node.name}' ya está declarado en este scope",
            line=node.ln, column=node.col,
        ))


from . import hooks as _hooks  # noqa: E402  (al final: el ciclo se cierra con el módulo ya completo)
