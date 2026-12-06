"""Las pruebas del lenguaje (test)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional
from .base import Declaration
from .stmt_bindings import Block


@dataclass(slots=True)
class TestDecl(Declaration):
    """``test STRING_LIT block [errfinally block] [finally block]``: una prueba con nombre.

    La compilación normal la valida pero no la ejecuta. ``errfinally`` corre
    solo si la prueba falló; ``finally``, siempre y después. Cada cláusula
    tiene su propio ámbito.
    """
    name: str
    body: Block
    errfinally: Optional[Block] = None
    finally_block: Optional[Block] = None
