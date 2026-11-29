"""Las pruebas del lenguaje (test)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional
from .base import Declaration
from .stmt_bindings import Block


@dataclass(slots=True)
class TestDecl(Declaration):
    """``test STRING_LIT block [errfinally block] [finally block]`` -- una
    prueba con nombre (estilo Zig).

    Declaracion de primer nivel: el runner de pruebas ejecuta su cuerpo; la
    compilacion normal lo VALIDA (scope/tipos) pero no lo ejecuta. No es una
    funcion (no se invoca, no tiene firma): ``name`` es su etiqueta legible.

    El cuerpo comprueba con ``expect`` (:class:`ExpectStmt`): al menos uno, o
    la prueba no comprueba nada. ``errfinally`` corre SOLO si la prueba fallo
    (un ``expect`` que no se cumple, un ``throw`` sin atrapar, un error de
    ejecucion); ``finally``, SIEMPRE, y despues del ``errfinally``. Cada
    clausula es un bloque con su propio ambito: no ve los locales del cuerpo,
    que ya murieron (como el ``finally`` de un ``try``)."""
    name: str
    body: Block
    errfinally: Optional[Block] = None
    finally_block: Optional[Block] = None
