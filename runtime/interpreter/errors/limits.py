"""Los límites de la máquina: pasos, memoria y pila."""

from __future__ import annotations

from .base import SuriaXRuntimeError


class StepLimitError(SuriaXRuntimeError):
    """Se alcanzó ``interpreter.max_steps`` (guarda contra bucles infinitos)."""
    code = "RT010"


class MemoryLimitError(SuriaXRuntimeError):
    """Una reserva no cabe en la memoria de la máquina.

    El intérprete no cuenta bytes como ``suriax-hir --memoria-max``: el tamaño
    de sus objetos de Python no dice nada del programa.
    """
    code = "RT023"


class StackOverflowError(SuriaXRuntimeError):
    """Desbordamiento de pila: demasiadas llamadas anidadas (casi siempre, recursión sin caso base).

    El límite lo pone la pila de Python y depende de cuánto anida cada cuerpo;
    el mensaje dice la profundidad alcanzada.
    """
    code = "RT019"
