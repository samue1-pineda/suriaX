"""Funciones y globales."""

from __future__ import annotations

from compiler.errors import SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import Type
from typing import Tuple
from ..context import SemanticContext
from ..symbol_table import Symbol, SymbolKind
from .registry import _declare_type_params


# ------------------------------------------------------------------ #
# declaraciones
# ------------------------------------------------------------------ #

def _collect_function(fn: ast.FunctionDecl, ctx: SemanticContext) -> None:
    # el compilador YA NO adivina por la forma '__x__': un hook se declara
    # explicitamente con 'hook fn' (set fijo, validado y despachado). 'dunder
    # fn' es un metodo especial LIBRE sin significado especial (se registra
    # como funcion normal); 'fn __x__' a secas tambien es funcion normal.
    if fn.specifier == "hook":
        _collect_hook(fn, ctx)
        return
    if fn.specifier == "dunder":
        _collect_dunder(fn, ctx)
        return

    # 'fn make<T>(...)': sus parametros de tipo se declaran ANTES de mirar la
    # firma, porque la firma los NOMBRA. Es la misma llamada que hace un
    # struct generico y por el mismo motivo.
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
    """Variable global: registrada aquí para que un cuerpo de función pueda
    usarla aunque se declare más abajo en el archivo (misma razón que las
    funciones). La pasada 3 valida su inicializador SIN redefinirla."""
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
