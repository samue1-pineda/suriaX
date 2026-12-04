"""Tipos declarados: struct y enum."""

from __future__ import annotations

from dataclasses import dataclass, field
from compiler.syntax.types_ast import Type
from typing import Dict, List, Optional
from .base import ASTNode, Declaration, Expression, TypeExpr


@dataclass(slots=True)
class Field(ASTNode):
    type: TypeExpr
    name: str
    restype: Optional[Type] = None


@dataclass(slots=True)
class StructDecl(Declaration):
    fields: List[Field]
    name: str
    visibility: Optional[str] = None
    """Reserva de visibilidad (ver ``FunctionDecl.visibility``)."""
    type_params: List[str] = field(default_factory=list)
    """PARAMETROS DE TIPO del generico: ``... Vector<T>;`` -> ``["T"]``. Van
    con el NOMBRE, al final, que es donde el lenguaje pone siempre lo que
    identifica una declaracion. Vacio en un tipo corriente."""
    type_bounds: Dict[str, List["TypeBound"]] = field(default_factory=dict)
    """COTAS de sus parametros de tipo (``<T: Ord + Hash>`` ->
    ``{"T": [Ord, Hash]}``). Solo aparecen los parametros que llevan alguna;
    vacio en un generico sin cotas y en una declaracion corriente."""


@dataclass(slots=True)
class EnumItem(ASTNode):
    """Una variante de un ``enum``.

    Dos formas, excluyentes entre si:

    * ``ROJO`` / ``ROJO = 5`` -- variante UNIDAD, un entero (estilo C).
    * ``Literal(int)`` -- variante con PAYLOAD: lleva valores propios, y
      entonces el enum es un tipo SUMA ("es una de estas formas") en vez de
      un conjunto de enteros con nombre.
    """
    name: str
    value: Optional[Expression] = None
    payload: List["TypeExpr"] = field(default_factory=list)
    """Tipos que lleva la variante, en el orden escrito. Vacio en una variante
    unidad."""
    payload_restypes: List[Type] = field(default_factory=list)
    """``payload`` ya resuelto (anotado por ``parser/typed_ast.py``)."""


@dataclass(slots=True)
class EnumDecl(Declaration):
    name: str
    items: List[EnumItem] = field(default_factory=list)
    visibility: Optional[str] = None
    """Reserva de visibilidad (ver ``FunctionDecl.visibility``)."""
    type_params: List[str] = field(default_factory=list)
    """PARAMETROS de un enum GENERICO (``enum Res<T, E> { Ok(T), Err(E) }``),
    en orden. Sus variantes se escriben siempre con los argumentos
    (``Res<int, str>.Ok(5)``): sin ellos no se sabria de que ``Res`` se
    trata."""
    type_bounds: Dict[str, List["TypeBound"]] = field(default_factory=dict)
    """COTAS de sus parametros de tipo (``<T: Ord + Hash>`` ->
    ``{"T": [Ord, Hash]}``). Solo aparecen los parametros que llevan alguna;
    vacio en un generico sin cotas y en una declaracion corriente."""

    @property
    def es_suma(self) -> bool:
        """¿Alguna variante lleva payload?

        Es lo que separa las dos clases de enum, y la separacion es TOTAL: un
        enum de solo variantes unidad son enteros con nombre (estilo C, se
        asignan a ``int`` y se comparan con ``==``); en cuanto UNA variante
        lleva payload el enum pasa a ser un tipo suma y sus valores dejan de
        ser enteros — incluidas las variantes unidad, que valen solo su
        discriminante. Mezclar las dos lecturas dentro del mismo tipo seria lo
        confuso; elegir por enum no lo es.
        """
        return any(item.payload for item in self.items)
