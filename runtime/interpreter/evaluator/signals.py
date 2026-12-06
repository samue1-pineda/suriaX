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
    """Un ``expect`` que no se cumplió: la prueba en curso termina.

    Ningún ``catch`` lo atrapa; los ``finally`` que atraviesa sí corren.
    ``texto`` es la condición como se escribió; ``valores``, los dos lados de
    una comparación (``None`` si no es una).
    """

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
    """Un ``throw`` del programa subiendo por la pila hasta un ``try``/``catch`` (o hasta ``run``)."""

    __slots__ = ("value", "ln", "col", "tipo", "unit")

    def __init__(self, value: Any, ln: int = 0, col: int = 0,
                 tipo=None, unit=None) -> None:
        self.value = value
        self.ln = ln
        self.col = col
        #: clave del tipo estático del valor lanzado, o None si el HIR no lo
        #: trae; es lo que filtra el 'catch'
        self.tipo = tipo
        #: unidad (``loader.Unit``) del 'throw', de cuyo archivo son ``ln``/``col``
        self.unit = unit
