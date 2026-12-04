"""La lambda: función sin nombre escrita como argumento."""

from __future__ import annotations

from dataclasses import dataclass, field
from compiler.syntax.types_ast import Type
from typing import List, Optional
from .base import Expression, TypeExpr


@dataclass(slots=True)
class Lambda(Expression):
    """``lambda (int ptr x) -> bool: x[0] > 3`` o ``lambda (...) -> R { ... }``.

    Una funcion SIN nombre, escrita donde se usa, con TODOS sus tipos
    escritos (no hay inferencia). Solo vale como ARGUMENTO de una llamada,
    en un parametro cuyo tipo esta escrito como ``fn(...) -> R``: no se
    guarda, no se devuelve y no se compara, asi que NO ESCAPA de la llamada
    que la recibe. Eso es lo que permite que lea los locales y parametros de
    su entorno sin copiarlos ni moverlos (captura implicita de SOLO
    LECTURA): la lambda muere antes de que termine la llamada, y lo que lee
    sigue vivo mientras tanto.

    La forma CORTA (``: expresion``) es azucar: el parser la convierte en un
    ``body`` de una sola sentencia (``return expresion;``, o la expresion
    sola si el retorno es ``void``) y lo anota en ``short``. Asi el resto
    del pipeline solo conoce una forma.
    """
    params: List["Parameter"] = field(default_factory=list)
    return_type: Optional[TypeExpr] = None
    body: Optional["Block"] = None
    short: bool = False
    """Se escribio en la forma corta (``: expresion``)."""
    restype: Optional[Type] = None
    return_restype: Optional[Type] = None
    captures: List[str] = field(default_factory=list)
    """Los locales y parametros del ENTORNO que lee el cuerpo, en orden de
    primer uso. Los anota la Semantica y viajan al HIR (``Lambda.captures``):
    una captura es implicita, y lo implicito tiene que verse."""


    azucar: str = ""
    """De qué AZÚCAR salió este nodo (``"'+=': ..."``, ``"with: ..."``), o
    ``""`` si se escribió tal cual. No viaja al HIR: lo lee la vista
    ``--emit-stage desugar``."""
