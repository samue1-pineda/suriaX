"""Reglas de bloques: salir de un finally, el receptor de with, test sin expect."""

from __future__ import annotations

from typing import Any
from .base import ParseError


class ExitFromFinallyError(ParseError):
    """``return``, ``break`` o ``continue`` que SALE de un bloque ``finally``.

    Reemplazaría en silencio la salida en curso (un ``return`` se tragaría
    la excepción que viajaba): PEP 765, C# CS0157. Un ``break`` de un bucle
    que está dentro del ``finally`` sí vale.
    """

    def __init__(self, message: Any = "salto que sale de un 'finally'", **kwargs: Any):
        super().__init__(message, code="PAR027", **kwargs)


class WithReceiverError(ParseError):
    """``.campo`` sin un ``with`` de UN valor alrededor.

    Dentro de ``with (ventana) { .ancho = 900; }`` el punto dice "del valor
    del with". Fuera de un ``with`` no hay a quien referirse, y con varios
    valores (``with (a, b)``) no se sabria de cual.
    """

    def __init__(self, message: Any = "'.campo' fuera de un 'with'", **kwargs: Any):
        super().__init__(message, code="PAR028", **kwargs)


class TestWithoutExpectError(ParseError):
    """Un ``test`` cuyo cuerpo no tiene ningun ``expect``.

    Una prueba sin comprobaciones pasa siempre. Cuenta un ``expect`` en
    cualquier bloque del cuerpo (un ``if``, un ``while``).
    """

    def __init__(self, message: Any = "prueba sin 'expect'", **kwargs: Any):
        super().__init__(message, code="PAR029", **kwargs)
