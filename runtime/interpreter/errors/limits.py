"""Los límites de la máquina: pasos, memoria y pila."""

from __future__ import annotations

from .base import SuriaXRuntimeError


class StepLimitError(SuriaXRuntimeError):
    """Se alcanzó ``interpreter.max_steps`` (guarda contra bucles infinitos)."""
    code = "RT010"


class MemoryLimitError(SuriaXRuntimeError):
    """El programa pasó la memoria máxima. En la VM, la de ``suriax-hir
    --memoria-max``, que contabiliza en bytes lo que el programa crea. El
    intérprete no lleva esa cuenta (sus valores son objetos de Python, cuyo
    tamaño no dice nada del programa): lo emite solo cuando una reserva no
    cabe en la memoria de la máquina."""
    code = "RT023"


class StackOverflowError(SuriaXRuntimeError):
    """Desbordamiento de pila: demasiadas llamadas anidadas.

    Casi siempre es una recursión sin caso base. Antes el intérprete dejaba
    escapar el ``RecursionError`` de Python y salía como error INTERNO del
    compilador (ICE000), diciendo "no es un fallo de tu programa" cuando la
    causa estaba justo en el programa.

    El límite NO es un número fijo: lo pone la pila de Python, y cada llamada
    de suriaX gasta más o menos marcos según cuánto anida su cuerpo (medido:
    entre ~600 y ~1400 llamadas). La VM de C++ tiene su propio límite
    (``kMaxDepth`` = 4096 marcos). El error dice la profundidad alcanzada
    para que se vea que no es un número mágico.
    """
    code = "RT019"
