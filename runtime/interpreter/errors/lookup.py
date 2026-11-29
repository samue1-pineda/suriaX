"""Nombres, llamadas y nodos: lo que el intérprete no encuentra o no sabe ejecutar."""

from __future__ import annotations

from .base import SuriaXRuntimeError


class UndefinedNameError(SuriaXRuntimeError):
    """Nombre no ligado en el environment (defensivo: la Semántica ya lo
    valida; si salta aquí hay una brecha del análisis estático)."""
    code = "RT006"


class NotCallableError(SuriaXRuntimeError):
    """Llamada sobre algo que no es función/hook/intrínseco."""
    code = "RT007"


class MissingIntrinsicError(SuriaXRuntimeError):
    """Un PROTOTIPO (fn sin cuerpo) no tiene intrínseco registrado en el
    host: el HIR es ejecutable solo si el host provee esa primitiva."""
    code = "RT008"


class MissingEntryError(SuriaXRuntimeError):
    """La función de entrada configurada no existe en el módulo principal."""
    code = "RT009"


class UnsupportedNodeError(SuriaXRuntimeError):
    """Nodo HIR sin soporte de ejecución todavía (parte del plan por fases)."""
    code = "RT011"


class NotIndexableError(SuriaXRuntimeError):
    """``x[i]`` sobre un valor que no es un bloque reservable ni un puntero
    a uno (la indexación solo opera sobre memoria de ``__reserve__``)."""
    code = "RT014"


class MissingReturnError(SuriaXRuntimeError):
    """Una función con tipo de retorno terminó SIN devolver nada.

    Antes devolvía ``null`` en silencio: un ``fn f() -> int`` entregaba un
    valor que no es un ``int`` a un lenguaje que no tiene coerciones
    implícitas ni inferencia, y el error aparecía como un ``null`` impreso a
    tres funciones de distancia.

    Es de EJECUCIÓN y no de compilación a propósito: decidir estáticamente si
    todos los caminos devuelven exige tratar los bucles que no terminan como
    divergentes, y sin eso un ``while`` infinito legítimo se rechazaría. El
    contrato de cero falsos positivos manda; aquí el fallo se reporta donde
    ocurre, con su posición.
    """
    code = "RT017"


class ExternBoundaryError(SuriaXRuntimeError):
    """Un valor no puede cruzar la frontera de ``#extern``.

    No todo lo que existe en suriaX tiene una representación de máquina que
    C++ pueda leer: un bloque de ``str`` es una lista de objetos, no un
    buffer contiguo. Decirlo con el porqué es la diferencia entre un
    diagnóstico y un volcado de pila de Python.

    Es de EJECUCIÓN porque el tipo del prototipo sí es válido —``str ptr``
    existe— y lo que falla es el CONTENIDO del bloque, que solo se conoce al
    llamar.
    """
    code = "RT018"
