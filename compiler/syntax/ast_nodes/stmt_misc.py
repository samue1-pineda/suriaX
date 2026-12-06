"""expect (pruebas) y la sentencia de expresión."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional
from .base import Expression, Statement
from .stmt_bindings import Block


@dataclass(slots=True)
class ExpectStmt(Statement):
    """``expect (condicion) [bloque]``: la comprobación de un ``test``.

    Si no se cumple, la prueba termina como fallida; ningún ``catch`` la
    atrapa. ``text`` es la condición como se escribió, para el mensaje.
    """
    condition: Expression
    body: Optional[Block] = None
    text: str = ""


@dataclass(slots=True)
class ExprStmt(Statement):
    expr: Expression
