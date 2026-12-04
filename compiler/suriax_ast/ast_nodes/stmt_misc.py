"""expect (pruebas) y la sentencia de expresión."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional
from .base import Expression, Statement
from .stmt_bindings import Block


@dataclass(slots=True)
class ExpectStmt(Statement):
    """``expect (condicion) [bloque]`` -- la comprobacion de un ``test``.

    Solo vale dentro del cuerpo de un ``test``. Si la condicion se cumple
    corre ``body`` (si lo hay) y la prueba sigue; si no, la prueba TERMINA
    ahi como fallida. No es una excepcion: ningun ``catch`` la atrapa (los
    ``finally`` que atraviesa si corren), para que una prueba no pueda
    rescatarse de su propia comprobacion.

    ``text`` es la condicion tal como se escribio: el mensaje del fallo la
    cita (``expect fallo: a + b == 4``) sin que el motor tenga que volver al
    fuente."""
    condition: Expression
    body: Optional[Block] = None
    text: str = ""


@dataclass(slots=True)
class ExprStmt(Statement):
    expr: Expression
