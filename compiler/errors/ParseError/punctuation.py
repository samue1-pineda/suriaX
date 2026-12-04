"""Puntuación que falta o sobra (; , : y paréntesis sin cerrar)."""

from __future__ import annotations

from typing import Any
from .base import ParseError


class MissingSemicolonError(ParseError):
    """Falta un punto y coma para cerrar una sentencia."""

    def __init__(self, message: Any = "se esperaba ';'", **kwargs: Any):
        super().__init__(message, code="PAR004", **kwargs)


class MissingCommaError(ParseError):
    """Falta una coma en una lista o lista de argumentos."""

    def __init__(self, message: Any = "se esperaba una coma", **kwargs: Any):
        super().__init__(message, code="PAR005", **kwargs)


class UnexpectedCommaError(ParseError):
    """La coma aparece en una posición donde no corresponde."""

    def __init__(self, message: Any = "coma inesperada", **kwargs: Any):
        super().__init__(message, code="PAR006", **kwargs)


class MissingColonError(ParseError):
    """Falta ':' en una construcción como un tipo, diccionario o bloque."""

    def __init__(self, message: Any = "se esperaba ':'", **kwargs: Any):
        super().__init__(message, code="PAR007", **kwargs)


class UnexpectedColonError(ParseError):
    """Se encontró ':' en un lugar no esperado."""

    def __init__(self, message: Any = "':' inesperado", **kwargs: Any):
        super().__init__(message, code="PAR008", **kwargs)


class UnclosedParenthesisError(ParseError):
    """No se cerró un paréntesis."""

    def __init__(self, message: Any = "paréntesis no cerrado", **kwargs: Any):
        super().__init__(message, code="PAR009", **kwargs)


class UnclosedBracketError(ParseError):
    """No se cerró un corchete."""

    def __init__(self, message: Any = "corchete no cerrado", **kwargs: Any):
        super().__init__(message, code="PAR010", **kwargs)


class UnclosedBraceError(ParseError):
    """No se cerró una llave."""

    def __init__(self, message: Any = "llave no cerrada", **kwargs: Any):
        super().__init__(message, code="PAR011", **kwargs)
