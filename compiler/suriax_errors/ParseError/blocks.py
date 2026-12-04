"""Reglas de bloques: salir de un finally, el receptor de with, test sin expect."""

from __future__ import annotations

from typing import Any
from .base import ParseError


class ExitFromFinallyError(ParseError):
    """``return``, ``break`` o ``continue`` que SALE de un bloque ``finally``.

    Un ``finally`` corre porque el ``try`` ya esta saliendo —con un valor, por
    un salto o con una excepcion en vuelo—. Salir del ``finally`` con otro
    salto reemplazaria esa salida en silencio: un ``return`` dentro de un
    ``finally`` se tragaria la excepcion que viajaba. Es la regla de PEP 765
    en Python y de C# (CS0157). Un ``break`` de un bucle que esta DENTRO del
    ``finally`` si vale: no sale de el.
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

    Una prueba sin comprobaciones pasa siempre: solo dice que su cuerpo no
    lanzo. Casi nunca es lo que se queria escribir, y una suite llena de
    pruebas asi da una confianza que no tiene con que respaldar. Se cuenta
    un ``expect`` en cualquier bloque del cuerpo (un ``if``, un ``while``).
    """

    def __init__(self, message: Any = "prueba sin 'expect'", **kwargs: Any):
        super().__init__(message, code="PAR029", **kwargs)
