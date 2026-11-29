"""Las señales de control de flujo (return, break, continue), un expect fallido y un valor lanzado."""

from __future__ import annotations

from typing import Any
from ..values import format_value


class _Return(Exception):
    __slots__ = ("value",)

    def __init__(self, value: Any) -> None:
        self.value = value


class _Break(Exception):
    pass


class _Continue(Exception):
    pass


class ExpectFallido(Exception):
    """Un ``expect`` que no se cumplio: la prueba en curso TERMINA.

    No es un :class:`Thrown`: ningun ``catch`` lo atrapa (una prueba no puede
    rescatarse de su propia comprobacion). Los ``finally`` que atraviesa si
    corren, como con un ``return``. Lo recibe ``interpreter.run_tests``.

    ``texto`` es la condicion como se escribio; ``valores``, los dos lados de
    una comparacion (``None`` si la condicion no es una)."""

    __slots__ = ("texto", "ln", "col", "valores")

    def __init__(self, texto: str, ln: int = 0, col: int = 0, valores=None) -> None:
        self.texto = texto
        self.ln = ln
        self.col = col
        self.valores = valores

    def mensaje(self) -> str:
        detalle = ""
        if self.valores is not None:
            izquierda, derecha = self.valores
            detalle = (f"  (izquierda: {format_value(izquierda)}, "
                       f"derecha: {format_value(derecha)})")
        return f"expect falló: {self.texto}{detalle}  [{self.ln}:{self.col}]"


class Thrown(Exception):
    """Propagación de un ``throw`` por la pila (modelo de excepciones).

    Distinta de :class:`SuriaXRuntimeError`: esto es control de flujo del
    PROGRAMA (lo captura un ``try``/``catch``), no un fallo del intérprete.
    Si escapa hasta la raíz, ``interpreter.run`` la reporta como error de
    runtime no capturado."""

    __slots__ = ("value", "ln", "col", "tipo", "unit")

    def __init__(self, value: Any, ln: int = 0, col: int = 0,
                 tipo=None, unit=None) -> None:
        self.value = value
        self.ln = ln
        self.col = col
        #: clave del tipo ESTATICO del valor lanzado (el que decidio la
        #: Semantica), o None si el HIR no lo trae. Es lo que filtra el
        #: 'catch' — ver '_catches'.
        self.tipo = tipo
        #: unidad (``loader.Unit``) del 'throw': ``ln``/``col`` son de SU
        #: archivo, que puede ser una libreria. La pone ``exec_stmt``.
        self.unit = unit
