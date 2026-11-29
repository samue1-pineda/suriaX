"""Excepciones que escapan: sin atrapar, desde un destructor, desde un finally."""

from __future__ import annotations

from .base import SuriaXRuntimeError


class UncaughtThrowError(SuriaXRuntimeError):
    """Un ``throw`` escapó de todo ``try``/``catch`` y terminó el programa.

    No es un fallo del intérprete: es el programa terminando mal, con el valor
    que lanzó. Era el único error de ejecución que salía SIN código estable
    ("error no capturado — throw x"), así que un editor o una prueba no podía
    distinguirlo sin leer el texto.
    """
    code = "RT020"


class DestructorThrewError(SuriaXRuntimeError):
    """Un ``__free__`` lanzó: un destructor NUNCA puede fallar.

    Es la regla de C++ (los destructores son ``noexcept`` desde C++11). La
    razón se ve en el desenrollado: si un ``throw`` ya está subiendo y, al
    destruir lo que deja atrás, un ``__free__`` lanza OTRO, habría dos
    excepciones en vuelo y el ``catch`` solo puede recibir una. Antes la
    segunda reemplazaba a la primera sin decir nada —un error oculto—. Es,
    de cierto modo, un "move después de move" de la excepción.

    Un ``throw`` escrito directamente en un ``__free__`` ya lo rechaza la
    Semántica (SEM034); este error cubre el caso que no se ve al compilar:
    el ``__free__`` llama a una función que lanza. Siempre termina el
    programa: no se puede atrapar.
    """
    code = "RT021"


class FinallyThrewError(SuriaXRuntimeError):
    """Un ``finally`` lanzó mientras ya viajaba otra excepción.

    El ``finally`` corría PORQUE una excepción estaba saliendo del ``try``. Si
    el ``finally`` lanza otra, habría dos en vuelo y el ``catch`` de afuera
    solo puede recibir una: la primera se perdería sin rastro. Es la misma
    regla que ``RT021`` (un destructor que lanza durante un desenrollado).
    Siempre termina el programa: no se puede atrapar.
    """
    code = "RT022"
