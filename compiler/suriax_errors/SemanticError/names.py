"""Nombres y ámbitos: no declarado, duplicado, const, visibilidad, orden de globales."""

from __future__ import annotations

from typing import Any
from .base import SemanticError


class UndefinedSymbolError(SemanticError):
    """Se referencia un nombre que no existe en ningún scope visible."""

    def __init__(self, message: Any = "símbolo no definido", **kwargs: Any):
        super().__init__(message, code="SEM001", **kwargs)


class DuplicateSymbolError(SemanticError):
    """Un nombre ya está declarado en el mismo scope y espacio de nombres
    (tipos o valores, ver ``symbol_table.py``)."""

    def __init__(self, message: Any = "símbolo duplicado", **kwargs: Any):
        super().__init__(message, code="SEM002", **kwargs)


class ImmutableAssignmentError(SemanticError):
    """Se reasigna un binding declarado ``const``."""

    def __init__(self, message: Any = "asignación a un binding 'const'", **kwargs: Any):
        super().__init__(message, code="SEM003", **kwargs)


class VisibilityViolationError(SemanticError):
    """Se usa un símbolo cuya reserva de visibilidad lo prohíbe en este punto:
    un ``internal`` fuera de su archivo, o un ``private`` fuera de su paquete."""

    def __init__(self, message: Any = "símbolo no visible en este punto", **kwargs: Any):
        super().__init__(message, code="SEM019", **kwargs)


class GlobalUsedTooEarlyError(SemanticError):
    """Una sentencia de nivel superior (el valor inicial de una global) usa
    una global que se declara MÁS ABAJO.

    El nivel superior se ejecuta en el orden en que se escribe. Al iniciar
    ``var int a = b + 1;``, una ``b`` declarada después todavía no tiene
    valor: compilaba y era ``RT006`` al ejecutar ("'b' no está ligado"), lejos
    de la causa y en cada programa que la usara. Es la misma regla que en C y
    en Python (en C, ni siquiera se puede nombrar algo antes de declararlo).
    Una función sí puede usar una global declarada después: cuando se la
    llama, el nivel superior ya terminó.

    Se ve el uso DIRECTO. Una función llamada desde el valor inicial que lee
    una global posterior sigue siendo ``RT006``: decidirlo exigiría saber qué
    camino toma la función al ejecutar.
    """

    def __init__(self, message: str, **kwargs):
        super().__init__(message, code="SEM045", **kwargs)
