"""La lambda: función sin nombre escrita como argumento."""

from __future__ import annotations

from dataclasses import dataclass, field
from compiler.syntax.types_ast import Type
from typing import List, Optional, TYPE_CHECKING
from .base import Expression, TypeExpr

if TYPE_CHECKING:
    from .decl_functions import Parameter
    from .stmt_bindings import Block


@dataclass(slots=True)
class Lambda(Expression):
    """``lambda (int ptr x) -> bool: x[0] > 3`` o ``lambda (...) -> R { ... }``.

    Solo vale como argumento de una llamada y no escapa de ella; lee su
    entorno por captura implícita de solo lectura. La forma corta llega ya
    convertida en ``body`` (con ``short`` en ``True``).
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
