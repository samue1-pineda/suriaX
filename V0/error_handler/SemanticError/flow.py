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

    Un ``match`` que no encaja con ninguna rama no hace nada, en silencio: el
    fallo aparece como un comportamiento que falta, no como un error, y lejos
    de la causa. Anadir una variante a un ``enum`` deja asi TODOS los ``match``
    del proyecto incompletos sin que nada lo diga — que es justo cuando mas
    falta hace saberlo.

    Es un **aviso**, no un rechazo, por dos razones: un ``match`` parcial es
    hoy un programa valido y con significado definido (no hacer nada), y el
    lenguaje no tiene comodin (``_``/``default``) con el que decir "el resto
    me da igual" — convertirlo en error obligaria a escribir ramas vacias.

    Solo se emite donde se SABE: el sujeto tiene que ser un ``enum`` conocido y
    todas las ramas tienen que nombrar variantes suyas. Si una rama es una
    expresion cualquiera, el analisis no puede decir que cubre y calla — el
    contrato de cero falsos positivos de la Semantica manda sobre la ganas de
    avisar.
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
    Decisión del mantenedor: las construcciones dudosas son ERROR.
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
    puede ser una llamada). Decisión del mantenedor: las construcciones
    dudosas son ERROR.
    """

    def __init__(self, message: str, **kwargs):
        super().__init__(message, code="SEM047", **kwargs)


class UnreachableCodeWarning(SemanticError):
    """**Aviso**: sentencias detrás de un ``return``, ``throw``, ``break`` o
    ``continue`` del mismo bloque. Nunca se ejecutan.

    Es un AVISO (decisión del mantenedor), no un error: el programa es válido
    y hace lo que dice. Solo se mira el mismo bloque, que es lo que se ve sin
    analizar el flujo; un ``if`` cuyas dos ramas devuelven no cuenta. Se
    avisa una vez por bloque, en la primera sentencia muerta.
    """

    severity = Severity.WARNING

    def __init__(self, message: str, **kwargs):
        super().__init__(message, code="SEM048", **kwargs)
