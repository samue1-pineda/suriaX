"""Flujo y sentencias: match, ramas repetidas, sin efecto, inalcanzable, anidamiento."""

from __future__ import annotations

from typing import Any
from ..error import Severity
from .base import SemanticError


class ExpressionTooDeepError(SemanticError):
    """Se detecta una expresión con un nivel de anidación excesivo.

    Las pasadas semánticas recorren el árbol de forma recursiva, así que un
    programa demasiado anidado puede agotar la pila de Python. Este error lo
    convierte en un diagnóstico controlado en lugar de dejar que el proceso
    se detenga con un traceback.
    """

    def __init__(self, message: Any = "construcción demasiado anidada para el análisis semántico", **kwargs: Any):
        super().__init__(message, code="SEM017", **kwargs)


class NonExhaustiveMatchError(SemanticError):
    """Un ``match`` sobre un ``enum`` que deja variantes sin cubrir.

    Es un aviso: un ``match`` parcial es válido (no hace nada) y el lenguaje
    no tiene comodín para decir "el resto me da igual". Solo se emite si el
    sujeto es un ``enum`` conocido y todas las ramas nombran variantes suyas.
    """

    severity = Severity.WARNING

    def __init__(self, message: Any = "match no exhaustivo", **kwargs: Any):
        super().__init__(message, code="SEM030", **kwargs)


class DuplicateCaseError(SemanticError):
    """Dos ramas de un ``match`` con el MISMO patrón.

    Gana la primera rama que encaja y el ``match`` no sigue: la segunda no se
    ejecuta nunca. Compilaba en silencio, y casi siempre es un patrón copiado
    al que le faltó cambiar algo. Se compara lo que se puede afirmar igual sin
    ejecutar: el mismo literal, la misma variante de un enum (escrita
    ``ROJO`` o ``Color.ROJO``, con o sin nombres que ligar) o el mismo nombre.
    """

    def __init__(self, message: str, **kwargs):
        super().__init__(message, code="SEM046", **kwargs)


class ExpressionWithoutEffectError(SemanticError):
    """Una sentencia que solo calcula un valor y lo tira.

    ``f;`` nombra la función sin llamarla, y ``a == b;`` compara y descarta
    el resultado (casi siempre se quería ``a = b;``): compilaban y no hacían
    nada. También un nombre, un campo o un literal sueltos (``x;``, ``5;``).
    No entra lo que puede hacer algo: una llamada, una asignación, un
    indexado o una división (pueden lanzar), ``and``/``or`` (el lado derecho
    puede ser una llamada).
    """

    def __init__(self, message: str, **kwargs):
        super().__init__(message, code="SEM047", **kwargs)


class UnreachableCodeWarning(SemanticError):
    """**Aviso**: sentencias detrás de un ``return``, ``throw``, ``break`` o
    ``continue`` del mismo bloque. Nunca se ejecutan.

    Solo se mira el mismo bloque (un ``if`` cuyas dos ramas devuelven no
    cuenta). Se avisa una vez por bloque, en la primera sentencia muerta.
    """

    severity = Severity.WARNING

    def __init__(self, message: str, **kwargs):
        super().__init__(message, code="SEM048", **kwargs)
