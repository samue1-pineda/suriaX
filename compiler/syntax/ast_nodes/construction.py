"""Construir y convertir valores: literal de struct, cast, sizeof, move."""

from __future__ import annotations

from dataclasses import dataclass, field
from compiler.syntax.types_ast import Type
from typing import Any, List, Optional
from .base import Expression, TypeExpr


@dataclass(slots=True)
class StructLiteral(Expression):
    """``T{ campo: expr, ... }``: el valor de un struct nominal ``T``.

    ``field_names`` y ``values`` son listas paralelas en el orden escrito
    (no pares, que ``ast_walk`` trataría como hojas).
    """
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
    """``cast<T>(expr)``: la conversión explícita de tipo.

    Entre primitivos numéricos es nativa; hacia un nominal despacha al
    ``__cast__`` del tipo destino.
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
    """``sizeof(X)``: el tamaño de un tipo o del tipo de un valor.

    ``X`` siempre se analiza como ``TypeExpr``; si nombra un valor lo decide
    la semántica.
    """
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
    """``move x`` como expresión: transfiere el valor y lo devuelve (``consumir(move b)``).

    La forma de sentencia ``move x;`` es ``MoveStmt``.
    """
    operand: Expression
    restype: Optional[Type] = None
    azucar: str = ""
    """De qué AZÚCAR salió este nodo (``"'+=': ..."``, ``"with: ..."``), o
    ``""`` si se escribió tal cual. No viaja al HIR: lo lee la vista
    ``--emit-stage desugar``."""
