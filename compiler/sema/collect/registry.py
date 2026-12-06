"""Registrar un tipo y sus parámetros en el ámbito global; resolver cotas."""

from __future__ import annotations

from compiler.errors import SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import nominal
from .. import bounds as _bounds
from ..context import SemanticContext
from ..symbol_table import Symbol, SymbolKind


def _resolve_bounds(program: ast.Program, ctx: SemanticContext) -> None:
    """Resuelve las cotas de cada declaración genérica en ``Symbol.type_bounds``."""
    reported: set = set()
    for item in program.items:
        decl = ast.undecorated(item)
        if isinstance(decl, ast.FunctionDecl):
            if not decl.type_bounds and not decl.impl_type_bounds:
                continue
            symbol = ctx.fn_symbols.get(id(decl))
            resolved = _bounds.resolve(decl.impl_type_bounds,
                                       list(decl.impl_type_params), ctx,
                                       decl.name, reported)
            resolved.update(_bounds.resolve(decl.type_bounds,
                                            list(decl.type_params), ctx,
                                            decl.name, reported))
            if symbol is not None:
                symbol.type_bounds = tuple(resolved.items())
        elif isinstance(decl, (ast.StructDecl, ast.EnumDecl, ast.TypeDecl)):
            if not decl.type_bounds:
                continue
            resolved = _bounds.resolve(decl.type_bounds, list(decl.type_params),
                                       ctx, decl.name, reported)
            symbol = ctx.scope.resolve_type(decl.name)
            if symbol is not None and symbol.type_params:
                symbol.type_bounds = tuple(resolved.items())


def _canonical(t, ctx: SemanticContext):
    """El tipo con su núcleo nominal en nombre canónico ('a.Node').

    Las anotaciones salen del parser sin scope; esto les da su identidad
    antes de usarlas como clave de un índice.
    """
    from .. import type_service
    return type_service.canonical(t, ctx.scope)


def _register_type(symbol, ctx: SemanticContext) -> bool:
    """Registra un tipo bajo el nombre escrito y bajo el canónico.

    Es el mismo Symbol bajo dos claves, no una copia.
    """
    if not ctx.scope.define_type(symbol):
        return False
    canonico = symbol.type_name
    if canonico and canonico != symbol.name:
        ctx.scope.define_type(symbol, alias=canonico)
    return True


def _declare_type_params(node, ctx: SemanticContext) -> None:
    """Registra los parámetros de un genérico como tipos opacos del scope
    de la declaración (``SymbolKind.TYPE``)."""
    vistos = set()
    for nombre in getattr(node, "type_params", ()):
        if nombre in vistos:
            # 'Par<T, T>' ligaría 'T' al último argumento en silencio
            ctx.error(SemanticError.DuplicateSymbolError(
                f"el parametro de tipo '{nombre}' aparece dos veces en "
                f"'{node.name}<{', '.join(node.type_params)}>': cada parametro "
                "nombra un argumento distinto. Usa otro nombre",
                line=node.ln, column=node.col,
            ))
            continue
        vistos.add(nombre)
        param = Symbol(name=nombre, kind=SymbolKind.TYPE, ln=node.ln,
                       col=node.col, type=nominal(nombre), visibility="internal")
        if not ctx.scope.define_type(param):
            # compartirlo con otro genérico del archivo es correcto; chocar
            # con un tipo real, no
            existente = ctx.scope.resolve_type(nombre)
            if existente is not None and existente.kind is not SymbolKind.TYPE:
                ctx.error(SemanticError.DuplicateSymbolError(
                    f"el parametro de tipo '{nombre}' choca con un tipo ya "
                    f"declarado en este archivo",
                    line=node.ln, column=node.col,
                ))


def _declare_type(symbol: Symbol, node, ctx: SemanticContext) -> bool:
    """Registra el tipo de un ``struct``, ``enum`` o ``const type``; si el
    nombre ya existe reporta ``SEM002`` y devuelve ``False``."""
    if _register_type(symbol, ctx):
        return True
    ctx.error(SemanticError.DuplicateSymbolError(
        f"el tipo '{node.name}' ya está declarado",
        line=node.ln, column=node.col,
    ))
    return False
