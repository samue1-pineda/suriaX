"""Nombres, llamadas y nodos: lo que el intérprete no encuentra o no sabe ejecutar."""

from __future__ import annotations

from .base import SuriaXRuntimeError


class UndefinedNameError(SuriaXRuntimeError):
    """Nombre no ligado en el environment: una brecha del análisis estático."""
    code = "RT006"


class NotCallableError(SuriaXRuntimeError):
    """Llamada sobre algo que no es función/hook/intrínseco."""
    code = "RT007"


class MissingIntrinsicError(SuriaXRuntimeError):
    """Un prototipo (``fn`` sin cuerpo) sin intrínseco registrado en el host."""
    code = "RT008"


class MissingEntryError(SuriaXRuntimeError):
    """La función de entrada configurada no existe en el módulo principal."""
    code = "RT009"


class UnsupportedNodeError(SuriaXRuntimeError):
    """Nodo HIR que el intérprete no sabe ejecutar."""
    code = "RT011"


class NotIndexableError(SuriaXRuntimeError):
    """``x[i]`` sobre algo que no es un bloque de ``__reserve__`` ni un puntero a uno."""
    code = "RT014"


class MissingReturnError(SuriaXRuntimeError):
    """Una función con tipo de retorno terminó sin devolver nada."""
    code = "RT017"


class ExternBoundaryError(SuriaXRuntimeError):
    """Un valor no puede cruzar la frontera de ``#extern`` (p. ej. un bloque de ``str``).

    Es de ejecución porque lo que falla es el contenido del bloque, no el tipo del prototipo.
    """
    code = "RT018"
