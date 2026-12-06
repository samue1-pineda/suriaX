"""Structs, enums y tipos opacos."""

from __future__ import annotations

from compiler.errors import SemanticError
from compiler.syntax import ast_nodes as ast
from compiler.syntax.types_ast import META_TYPE, nominal
from typing import Dict, Optional
from ..context import SemanticContext
from ..symbol_table import Symbol, SymbolKind
from .registry import _canonical, _declare_type, _declare_type_params


def _collect_struct(node: ast.StructDecl, ctx: SemanticContext) -> None:
    """Registra un struct con sus campos en ``Symbol.members``."""
    members: Dict[str, Symbol] = {}
    for f in node.fields:
        if f.name in members:
            ctx.error(SemanticError.DuplicateSymbolError(
                f"campo duplicado '{f.name}' en struct '{node.name}'",
                line=f.ln, column=f.col,
            ))
            continue
        members[f.name] = Symbol(
            name=f.name, kind=SymbolKind.FIELD, ln=f.ln, col=f.col,
            type=_canonical(f.restype, ctx), mutable=True,
        )
    _declare_type_params(node, ctx)
    symbol = Symbol(
        name=node.name, kind=SymbolKind.STRUCT, ln=node.ln, col=node.col,
        type=nominal(ctx.qualify(node.name)), members=members,
        visibility=node.visibility, type_name=ctx.qualify(node.name),
        type_params=tuple(node.type_params),
    )
    _declare_type(symbol, node, ctx)


def _collect_type_decl(node: ast.TypeDecl, ctx: SemanticContext) -> None:
    """``const type int8;`` -> tipo nominal opaco, en los dos namespaces.

    En tipos (``const int8 x;``) y en valores con tipo ``type``
    (``return int8;`` en una ``fn ... -> type``). ``type T;`` sin ``const``
    es redefinible, como una variable.
    """
    mutable = node.qualifier != "const"
    _declare_type_params(node, ctx)
    symbol = Symbol(
        name=node.name, kind=SymbolKind.TYPE, ln=node.ln, col=node.col,
        type=nominal(ctx.qualify(node.name)), mutable=mutable,
        visibility=node.visibility, type_name=ctx.qualify(node.name),
        type_params=tuple(node.type_params),
    )
    if not _declare_type(symbol, node, ctx):
        return

    # mismo nombre canónico que en tipos: 'w.mini' llega por el namespace de valores
    as_value = Symbol(
        name=node.name, kind=SymbolKind.TYPE, ln=node.ln, col=node.col,
        type=META_TYPE, mutable=mutable, visibility=node.visibility,
        type_name=ctx.qualify(node.name),
    )
    if not ctx.scope.define_value(as_value):
        ctx.error(SemanticError.DuplicateSymbolError(
            f"el tipo '{node.name}' colisiona con otro símbolo del mismo scope",
            line=node.ln, column=node.col,
        ))


def _item_value(item, siguiente: int) -> Optional[int]:
    """El entero de un item de enum: el escrito, o el siguiente al anterior
    (regla de C, desde cero). ``None`` si tiene payload."""
    if item.payload_restypes:
        return None
    escrito = getattr(item, "value", None)
    if isinstance(escrito, ast.Literal) and isinstance(escrito.value, int) \
            and not isinstance(escrito.value, bool):
        return escrito.value
    return siguiente


def _collect_enum(node: ast.EnumDecl, ctx: SemanticContext) -> None:
    """Registra un enum y sus items (en el enum y sin prefijo en el scope)."""
    enum_type = nominal(ctx.qualify(node.name))
    _declare_type_params(node, ctx)
    members: Dict[str, Symbol] = {}
    siguiente = 0
    for item in node.items:
        if item.name in members:
            ctx.error(SemanticError.DuplicateSymbolError(
                f"item duplicado '{item.name}' en enum '{node.name}'",
                line=item.ln, column=item.col,
            ))
            continue
        # una variante con payload es un constructor: se comprueba como una llamada
        valor = _item_value(item, siguiente)
        if valor is not None:
            siguiente = valor + 1
        item_sym = Symbol(
            name=item.name, kind=SymbolKind.ENUM_ITEM, ln=item.ln,
            col=item.col, type=enum_type, const_value=valor,
            param_types=(tuple(item.payload_restypes)
                         if item.payload_restypes else None),
        )
        members[item.name] = item_sym
        # también sin prefijo en el namespace de valores, como en C
        if not ctx.scope.define_value(item_sym):
            ctx.error(SemanticError.DuplicateSymbolError(
                f"el item '{item.name}' de enum '{node.name}' colisiona con "
                "otro símbolo del mismo scope",
                line=item.ln, column=item.col,
            ))
    symbol = Symbol(
        name=node.name, kind=SymbolKind.ENUM, ln=node.ln, col=node.col,
        type=enum_type, members=members, visibility=node.visibility,
        type_name=enum_type.name, type_params=tuple(node.type_params),
    )
    _declare_type(symbol, node, ctx)
