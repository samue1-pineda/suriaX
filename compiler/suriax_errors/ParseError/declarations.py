"""Declaraciones mal formadas: modificadores, tipos, firmas, match, decoradores."""

from __future__ import annotations

from typing import Any
from .base import ParseError


class DuplicatedModifierError(ParseError):
    """Se repitió un modificador que no debe aparecer dos veces."""

    def __init__(self, message: Any = "modificador duplicado", **kwargs: Any):
        super().__init__(message, code="PAR015", **kwargs)


class InvalidTypeDeclarationError(ParseError):
    """La declaración de un tipo (``struct``, ``enum`` o ``type``) es inválida.

    Cubre los tokens ``STRUCT`` / ``ENUM`` / ``TYPE``: nombre ausente, cuerpo
    mal formado o campos sin tipo.
    """

    def __init__(self, message: Any = "declaración de tipo inválida", **kwargs: Any):
        super().__init__(message, code="PAR016", **kwargs)


class InvalidFunctionSignatureError(ParseError):
    """La firma de una función (``fn``) no es válida.

    Cubre el token ``FUNCTION``: parámetros mal formados, falta de ``->`` o de
    tipo de retorno.
    """

    def __init__(self, message: Any = "firma de función inválida", **kwargs: Any):
        super().__init__(message, code="PAR017", **kwargs)


class InvalidMatchArmError(ParseError):
    """Una rama de ``match`` (``case``) no está bien formada.

    Cubre los tokens ``MATCH`` / ``CASE``: patrón ausente, falta de ``:`` o
    cuerpo de rama inválido.
    """

    def __init__(self, message: Any = "rama de 'match' inválida", **kwargs: Any):
        super().__init__(message, code="PAR018", **kwargs)


class InvalidDecoratorTargetError(ParseError):
    """Un decorador (``@``) no se aplica sobre una construcción válida.

    Cubre el token ``DECORATOR``: un ``@nombre`` que no precede a una función u
    otra declaración decorable.
    """

    def __init__(self, message: Any = "decorador sin objetivo válido", **kwargs: Any):
        super().__init__(message, code="PAR019", **kwargs)


class InvalidMemoryQualifierError(ParseError):
    """Un cualificador de memoria se usó en una posición sintáctica inválida.

    Cubre los tokens del modelo *ownership + move-semantics*: ``MOVE``,
    ``FREE``, ``POINTER`` (``ptr``) y ``ADDRESS`` (``&``) cuando aparecen donde
    la gramática no los admite. La validación semántica (propiedad, uso tras
    move) NO ocurre aquí, sino en la fase de semántica / lowering a MIR.
    """

    def __init__(self, message: Any = "cualificador de memoria mal ubicado", **kwargs: Any):
        super().__init__(message, code="PAR021", **kwargs)


class MissingTypeAnnotationError(ParseError):
    """Falta la anotación de tipo donde el lenguaje la exige.

    suriaX es de tipado estático fuerte y nominal: un binding o parámetro sin
    su tipo correspondiente es un error sintáctico.
    """

    def __init__(self, message: Any = "se esperaba una anotación de tipo", **kwargs: Any):
        super().__init__(message, code="PAR023", **kwargs)
