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
    """``const type int8;`` -> tipo nominal OPACO, en AMBOS namespaces.

    Sin ``members``: no tiene campos que recorrer (su representación la
    aportan el backend o sus hooks). Es lo que permite a una librería
    publicar tipos NO nativos (``int8``, ``float16``...) y que el consumidor
    los use igual que un ``struct``.

    Se registra dos veces, y las dos hacen falta porque ``type`` es un tipo
    de PRIMERA CLASE (mismo patrón que los items de enum, que viven pelados
    en el namespace de valores además de en su enum):

     - en **tipos**, con el nominal que declara -> ``const int8 x;``
     - en **valores**, con tipo ``type`` -> ``return int8;`` dentro de una
       ``fn ... -> type``. Sin esto el metatipo no sería usable: una función
       que devuelve tipos no podría nombrar ninguno.
    """
    # 'const type T;' liga el nombre a ESE tipo para siempre; 'type T;' (o
    # 'var type T;') lo deja redefinible — mismo modelo que las variables.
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

    # El mismo nombre canonico que su gemelo del namespace de TIPOS: es el
    # que ve un consumidor, porque 'w.mini' se resuelve atravesando el
    # namespace de VALORES ('w' es un modulo, o sea un valor) y aterriza
    # aqui. Sin el, el hook del tipo no se encontraba desde fuera.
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
    """El entero de un item de enum: el ESCRITO, o el ordinal que le toca.

    La regla es la de C —el siguiente al anterior, empezando en cero— y se
    calcula aqui para que viva en el SIMBOLO: sin eso, 'cast<int>(TType.PLUS)'
    tendria que volver al AST a buscarlo, y el backend web ya se vio obligado
    a recalcularla por su cuenta.

    Un item con PAYLOAD no tiene entero: el enum deja de ser un entero con
    nombre y pasa a ser un tipo suma.
    """
    if item.payload_restypes:
        return None
    escrito = getattr(item, "value", None)
    if isinstance(escrito, ast.Literal) and isinstance(escrito.value, int) \
            and not isinstance(escrito.value, bool):
        return escrito.value
    return siguiente


def _collect_enum(node: ast.EnumDecl, ctx: SemanticContext) -> None:
    enum_type = nominal(ctx.qualify(node.name))
    # 'enum Res<T, E>': 'T' y 'E' son tipos opacos del archivo, como los de
    # un struct generico, para que el payload ('Ok(T)') resuelva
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
        # una variante con PAYLOAD es un CONSTRUCTOR: sus tipos son los
        # parametros que hay que pasarle ('Literal(5)'), y el tipo que produce
        # sigue siendo el enum. Es la misma forma que una funcion, asi que la
        # verificacion de aridad y de tipos de los argumentos es la de
        # cualquier llamada — no hace falta ninguna regla nueva.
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
        # los items tambien viven PELADOS en el namespace de valores (mismo
        # modelo que C: 'return Origen;' sin 'Cuadrante.' — es la forma de
        # TODOS los ejemplos reales, ver structs_and_control.md). Dos enums
        # con un item homonimo SI colisionan, y se reporta.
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
