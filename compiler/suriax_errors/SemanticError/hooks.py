"""Hooks, dunders y traits."""

from __future__ import annotations

from typing import Any
from .base import SemanticError


class InvalidHookSignatureError(SemanticError):
    """Una función con nombre "dunder" reconocido como hook
    (``__free__``/``__make__``/``__sizeof__``, ver ``semantic/hooks/``) no
    cumple la convención de firma que le corresponde: ``__free__``/
    ``__sizeof__`` deben tomar ``ptr T`` como primer parámetro; ``__make__``
    debe devolver ``ptr T``.
    """

    def __init__(self, message: Any = "firma de hook inválida", **kwargs: Any):
        super().__init__(message, code="SEM006", **kwargs)


class DuplicateHookError(SemanticError):
    """Ya existe un hook del mismo tipo (``__free__``/``__make__``/
    ``__sizeof__``/``__print__``/``__len__``) registrado para el mismo tipo
    nominal."""

    def __init__(self, message: Any = "hook duplicado para el mismo tipo", **kwargs: Any):
        super().__init__(message, code="SEM007", **kwargs)


class UnknownHookError(SemanticError):
    """``hook fn __x__(...)`` cuyo nombre NO pertenece al set fijo de hooks
    del compilador (``__free__``/``__make__``/``__sizeof__``/``__print__``/
    ``__len__``/``__cast__``, ver ``semantic/hooks/``). El especificador
    ``hook`` promete un hook reconocido; para un metodo especial libre use
    ``dunder``."""

    def __init__(self, message: Any = "nombre de hook no reconocido", **kwargs: Any):
        super().__init__(message, code="SEM018", **kwargs)


class TraitNotSatisfiedError(SemanticError):
    """Un ``@impl(trait)`` no cumple el contrato: al tipo le falta un método
    dunder que el trait requiere, o la firma no coincide (con ``self``
    sustituido por el tipo que implementa). También cubre ``@impl`` de un
    trait no declarado."""

    def __init__(self, message: Any = "el tipo no satisface el trait", **kwargs: Any):
        super().__init__(message, code="SEM021", **kwargs)


class InvalidDunderSignatureError(SemanticError):
    """Un ``dunder fn`` (método especial libre del usuario) no toma un tipo
    dueño como receptor: su primer parámetro debe ser ``T`` o ``T ptr`` (T
    nominal), para poder indexarlo por tipo igual que un hook."""

    def __init__(self, message: Any = "firma de 'dunder fn' inválida", **kwargs: Any):
        super().__init__(message, code="SEM022", **kwargs)
