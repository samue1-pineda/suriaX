"""Construir y convertir valores: literal de struct, cast, sizeof, move."""

from __future__ import annotations

from dataclasses import dataclass, field
from compiler.syntax.types_ast import Type
from typing import Any, List, Optional
from .base import Expression, TypeExpr


@dataclass(slots=True)
class StructLiteral(Expression):
    """``T{ campo: expr, ... }`` -- instancia un struct nominal ``T``.

    Unica forma NATIVA de construir un valor de struct (sin ``alloc``):
    produce el valor; ``&literal_en_una_var`` da el puntero.
    ``field_names`` y ``values`` son listas PARALELAS (mismo indice = mismo
    campo), en el orden escrito. Listas paralelas y no ``[(str, Expr)]``
    para que ``include/ast_walk`` recorra las expresiones (las tuplas serian
    hojas y sus valores no se anotarian/validarian)."""
    type_name: str
    field_names: List[str] = field(default_factory=list)
    values: List[Expression] = field(default_factory=list)
    type_args: List["TypeExpr"] = field(default_factory=list)
    """Argumentos de tipo de un generico (``Caja<int>{ ... }``). Vacio para
    un struct corriente. Van aqui y no en ``type_name`` porque son TIPOS que
    hay que resolver, no texto: participan de la identidad del resultado."""
    restype: Optional[Type] = None
    temp_drop: Optional[Any] = None
    temp_by_type: bool = False
    """``Symbol`` del ``__free__`` que destruye el resultado de esta expresion
    al terminar la sentencia, cuando el valor producido NO queda en manos de
    nadie (un temporal). ``None`` si lo recibe un binding, un ``return`` o una
    asignacion — en ese caso su nuevo dueno se encarga."""


@dataclass(slots=True)
class CastExpr(Expression):
    """``cast<T>(expr)`` -- conversion EXPLICITA de tipo.

    Es la unica forma nativa que usa la posicion de argumentos de tipo
    ``<...>`` (``grammar/types.parse_type_args``); las librerias podran usar
    la misma posicion para genericos (``vec<int>``) a futuro.

    Nativamente convierte entre primitivos numericos; hacia un tipo NOMINAL
    despacha al hook ``__cast__`` del tipo destino (``semantic/hooks/``).
    Sin coerciones implicitas en el lenguaje: todo cambio de tipo pasa por
    aqui (``int8 b = cast<int8>(10);``).
    """
    type: TypeExpr
    value: Expression
    restype: Optional[Type] = None
    hook: Optional[Any] = None
    """``Symbol`` del ``__cast__`` del tipo nominal destino, si existe
    (anotado por la Semantica -- ``type_resolver``)."""


    azucar: str = ""
    """De qué AZÚCAR salió este nodo (``"'+=': ..."``, ``"with: ..."``), o
    ``""`` si se escribió tal cual. No viaja al HIR: lo lee la vista
    ``--emit-stage desugar``."""


@dataclass(slots=True)
class SizeofExpr(Expression):
    """``sizeof(X)`` -- el tamano de un TIPO, o el del tipo de un VALOR.

    ``X`` se escribe en posicion de tipo, asi que sintacticamente siempre es
    un ``TypeExpr``; que ``sizeof(a)`` mida "el tipo de la variable a" lo
    decide la Semantica, que es la unica que sabe si ese nombre esta en el
    namespace de tipos o en el de valores."""
    type: TypeExpr
    restype: Optional[Type] = None
    medido: Optional[Type] = None
    """El tipo que realmente se mide, ya resuelto y CANONICALIZADO. Distinto
    de ``restype`` (que es el ``int`` que produce la expresion) y de ``type``
    (que es lo ESCRITO: 'a' cuando se midio el tipo de la variable 'a')."""
    hook: Optional[Any] = None
    """``Symbol`` del ``__sizeof__`` de T si existe (anotado por la Semantica)."""


@dataclass(slots=True)
class MoveExpr(Expression):
    """``move x`` en posicion de EXPRESION: transfiere y DEVUELVE el valor.

    Es la forma con la que el modelo de memoria se escribe de verdad
    (``var Buffer b = move origen;``, ``consumir(move b)``): sin ella no habia
    manera de ligar un valor que POSEE recursos a otro nombre, porque ligarlo
    a secas deja dos duenos del mismo recurso y su destructor corre dos veces.
    La documentacion la usaba desde el principio; el parser no la tenia.

    ``MoveStmt`` sigue existiendo para la forma de sentencia (``move x;``),
    que invalida sin llevarse el valor a ningun sitio.
    """
    operand: Expression
    restype: Optional[Type] = None
    azucar: str = ""
    """De qué AZÚCAR salió este nodo (``"'+=': ..."``, ``"with: ..."``), o
    ``""`` si se escribió tal cual. No viaja al HIR: lo lee la vista
    ``--emit-stage desugar``."""
